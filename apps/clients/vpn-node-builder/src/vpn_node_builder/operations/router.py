"""Set up the router, and connect its LAN to the nodes.

The router keeps the truth: which nodes are configured and which one is active.
The project keeps only the address, the keys and the work to do later.
"""

from __future__ import annotations

import hashlib
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime

from vpn_node_builder.cloud.nodes import NodeRecord
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit
from vpn_node_builder.core.workspace import WorkspaceContext, deployment_folder
from vpn_node_builder.operations.context import load_soft_environ, prepare_command_context
from vpn_node_builder.operations.deployment import Deployment, open_deployment
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.operations.vpn_config import read_ipsec_profile
from vpn_node_builder.router.config import RouterFiles, RouterSettings
from vpn_node_builder.router.profile import read_profile
from vpn_node_builder.router.ssh import (
    HostKey,
    RouterFunctionFailed,
    RouterNotReachable,
    RouterShell,
    RouterSignInFailed,
    make_key,
    read_host_keys,
    router_script,
    save_host_keys,
    saved_host_keys,
)

NO_ROUTER = "the project has no router"

# The states of a router.
READY = "ready"
CONNECTED = "connected"
TUNNEL_DOWN = "tunnel down"
NOT_SET_UP = "setup not complete"
RESTART = "restart necessary"
NOT_SUPPORTED = "not supported"
NOT_REACHABLE = "not reachable"
SIGN_IN_FAILED = "sign-in failed"

RESTART_SECONDS = 300
INTERNET_SECONDS = 30
ADMIN_PAGE_SECONDS = 30
# After this time, the router does not accept new connections.
RESTART_PAUSE_SECONDS = 15


@dataclass(frozen=True)
class RouterNode:
    """The VPN of one node on the router."""

    label: str
    project: str
    address: str
    user: str


@dataclass(frozen=True)
class RouterStatus:
    address: str
    state: str
    system: str = ""
    problem: str = ""
    # The project that reads the status. Other projects can use the same router.
    project: str = ""
    nodes: Mapping[str, RouterNode] = field(default_factory=dict)
    active: RouterNode | None = None

    @property
    def is_ready(self) -> bool:
        return self.state in {READY, CONNECTED, TUNNEL_DOWN}

    def node(self, target: NodeTarget) -> RouterNode | None:
        """Return the configuration of the node ``target`` of this project."""
        return self.nodes.get(node_name(self.project, target))

    def is_active(self, target: NodeTarget) -> bool:
        return self.active is not None and self.active == self.node(target)

    @property
    def active_label(self) -> str:
        if self.active is None:
            return ""
        if self.active.project == self.project:
            return self.active.label
        return f"{self.active.label} of the project {self.active.project}"

    @property
    def summary(self) -> str:
        if self.state == CONNECTED:
            return f"connected to {self.active_label}"
        if self.state == TUNNEL_DOWN:
            return f"no tunnel to {self.active_label}"
        return self.state


def node_name(project: str, target: NodeTarget) -> str:
    """Return the name of a node on the router. Different nodes never have the same name."""
    text = f"{project}/{target.label}"
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].rstrip("-")
    return f"vpnb-{slug}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"


def _files(workspace: WorkspaceContext) -> RouterFiles:
    return RouterFiles(workspace.workspace_root.parent / "router")


def _project(workspace: WorkspaceContext, environ: dict[str, str] | None = None) -> str:
    return deployment_folder(workspace, environ or load_soft_environ(workspace.working_dir))


def _workspace() -> WorkspaceContext:
    return prepare_command_context(require_tools=False).workspace


def load_settings(workspace: WorkspaceContext) -> RouterSettings | None:
    return _files(workspace).load()


def _open(workspace: WorkspaceContext) -> RouterShell:
    files = _files(workspace)
    settings = files.load()
    if settings is None:
        raise VpnNodeBuilderError("This project has no router. Set up a router first.")
    return RouterShell(files, settings)


# --- Status ---


def read_status(workspace: WorkspaceContext) -> RouterStatus | None:
    """Return the status, or None if there is no router. A router problem is also a status."""
    settings = load_settings(workspace)
    if settings is None:
        return None
    project = _project(workspace)
    shell = RouterShell(_files(workspace), settings)
    try:
        with suppress(RouterFunctionFailed):  # Try again the next time.
            _remove_pending(shell)
        return _query(shell, project)
    except RouterNotReachable as exc:
        return RouterStatus(settings.address, NOT_REACHABLE, problem=str(exc), project=project)
    except RouterSignInFailed as exc:
        return RouterStatus(settings.address, SIGN_IN_FAILED, problem=str(exc), project=project)


def _query(shell: RouterShell, project: str) -> RouterStatus:
    values: dict[str, str] = {}
    nodes: dict[str, RouterNode] = {}
    for line in shell.run(["cmd_status"]).splitlines():
        name, _, value = line.partition("=")
        if name == "node":
            node, _, description = value.partition(" ")
            nodes[node] = _read_node(node, description)
        else:
            values[name] = value
    system = " ".join(
        filter(None, (values.get("model"), values.get("system"), values.get("version")))
    )
    state, problem = _state(values)
    active = values.get("active", "")
    return RouterStatus(
        address=shell.settings.address,
        state=state,
        system=system,
        problem=problem,
        project=project,
        nodes=nodes,
        active=nodes.get(active, _read_node(active, "")) if active else None,
    )


def _read_node(name: str, description: str) -> RouterNode:
    try:
        return RouterNode(**json.loads(description))
    except (ValueError, TypeError):
        return RouterNode(label=name, project="", address="", user="")


def _state(values: Mapping[str, str]) -> tuple[str, str]:
    """Return the state, and what the user can do about it."""
    if values.get("system") != "OpenWrt":
        return NOT_SUPPORTED, "vpnb can set up only routers with OpenWrt."
    if "root" not in values:
        return NOT_SUPPORTED, "The SSH user must be root."
    if values.get("missing"):
        return NOT_SET_UP, f"These packages are missing: {values['missing']}"
    if "protocol" not in values:
        return RESTART, "Restart the router to complete the installation of the packages."
    if "set_up" not in values or "device" not in values:
        return NOT_SET_UP, "Set up the router again."
    if not values.get("active"):
        return READY, ""
    if "up" in values:
        return CONNECTED, ""
    return TUNNEL_DOWN, (
        "The LAN has no internet connection until the node answers. To use the normal "
        "connection, disconnect the router."
    )


def show_status() -> None:
    """Print the status of the router."""
    workspace = _workspace()
    status = read_status(workspace)
    if status is None:
        emit("This project has no router.")
        return
    _print_status(status)
    if status.active:
        emit("\nChecking the connection...")
        _open(workspace).run(["cmd_check"], show=True)


def _print_status(status: RouterStatus) -> None:
    style = "green" if status.state in {READY, CONNECTED} else "yellow"
    emit(f"\nRouter:  {status.address}", markup=False)
    if status.system:
        emit(f"System:  {status.system}", markup=False)
    emit(f"Status:  [{style}]{status.summary}[/{style}]")
    if status.problem:
        emit(f"         {status.problem}", markup=False)
    for node in status.nodes.values():
        other = "" if node.project == status.project else f" (project {node.project or '?'})"
        emit(f"VPN:     {node.label}{other}, user {node.user}", markup=False)


# --- Setup ---


def check_host_key(settings: RouterSettings) -> tuple[HostKey, bool]:
    """Return the key of the router, and True if the user must approve it."""
    files = _files(_workspace())
    emit(f"Reading the host key of {settings.address}...", markup=False)
    found = read_host_keys(settings)
    approved = {key.key for key in saved_host_keys(files)}
    old_settings = files.load()
    if not approved or old_settings is None:
        return found[0], True
    for key in found:
        if key.key in approved:
            return key, False
    if old_settings.address == settings.address:
        raise VpnNodeBuilderError(
            f"The host key of {settings.address} is not the key that you approved. Possibly this "
            "is a different router, or the router was reset. If you know why the key changed, "
            "remove the router from vpnb and set it up again."
        )
    raise VpnNodeBuilderError(
        f"This project already uses the router {old_settings.address}. Remove it before you "
        "set up a different router."
    )


def setup(settings: RouterSettings, host_key: HostKey, password: str) -> RouterStatus:
    """Sign in, install the VPN packages and change the network settings of the router.

    The user must approve ``host_key`` first. vpnb does not keep ``password``. It can
    be empty if the router already has the key of the project. The result can be
    ``RESTART``. Then call :func:`restart`.
    """
    workspace = _workspace()
    project = _project(workspace)
    files = _files(workspace)
    old = files.load()
    settings = RouterSettings(
        settings.address, settings.port, settings.lan, old.pending_removal if old else ()
    )
    settings.check()
    make_key(files, f"vpnb-{project}")
    old_host_keys = saved_host_keys(files)
    save_host_keys(files, host_key)
    shell = RouterShell(files, settings)
    try:
        _sign_in(shell, password)
    except VpnNodeBuilderError:
        if old is None:
            files.delete()  # The user can correct the address and try again.
        else:
            save_host_keys(files, *old_host_keys)
        raise
    files.save(settings)
    emit("[green]Signed in to the router.[/green]")

    status = _query(shell, project)
    if status.state == NOT_SUPPORTED:
        # There is nothing to keep. Also remove the key from the router.
        shell.run(["cmd_remove", _public_key(files)])
        files.delete()
        raise VpnNodeBuilderError(f"{status.system or 'This router'}: {status.problem}")
    emit(f"The router is supported: {status.system}", markup=False)
    return _complete_setup(shell, project, status)


def _sign_in(shell: RouterShell, password: str) -> None:
    """Install the key of the project on the router."""
    add_key = ["cmd_add_key", _public_key(shell.files)]
    try:
        # A router without a root password accepts all keys. Thus, also install the key then,
        # because the user can set a password later.
        shell.run(add_key)
        return
    except RouterSignInFailed:
        if not password:
            raise
    emit("Installing the SSH key of this project...")
    shell.run_with_password(add_key, password)
    shell.run(["true"])


def _public_key(files: RouterFiles) -> str:
    return files.public_key.read_text(encoding="utf-8").strip()


def _complete_setup(
    shell: RouterShell, project: str, status: RouterStatus, *, back_up: bool = True
) -> RouterStatus:
    if status.is_ready and status.state != READY:
        raise VpnNodeBuilderError(
            f"The router is connected to {status.active_label}. Disconnect it before the setup."
        )
    if back_up and not status.is_ready:
        _back_up(shell)
    had_page = _has_admin_page(shell.settings.address)
    shell.run(["cmd_packages"], show=True)
    status = _query(shell, project)
    if status.state == RESTART:
        _check_admin_page(shell, had_page)
        return status
    shell.run(
        ["cmd_setup", shell.settings.lan], ["cmd_install_script", router_script()], show=True
    )
    _check_admin_page(shell, had_page)
    _remove_pending(shell)
    status = _query(shell, project)
    _print_status(status)
    return status


def _back_up(shell: RouterShell) -> None:
    """Save the configuration of the router before the first change."""
    content = shell.read_file(["cmd_backup"])
    if not content.startswith(b"\x1f\x8b"):
        raise VpnNodeBuilderError("The router could not make a backup of its configuration.")
    name = f"backup-{shell.settings.address}-{datetime.now():%Y%m%d-%H%M%S}.tar.gz"
    path = shell.files.directory / name
    path.touch(mode=0o600)
    path.write_bytes(content)
    emit(f"Backup of the router configuration: .workspace/router/{name}", markup=False)


def _has_admin_page(address: str, *, wait: float = 0) -> bool:
    """True if the router has an administration page that works."""
    # The page has a self-signed certificate. vpnb sends no data to it.
    context = ssl._create_unverified_context()
    deadline = time.monotonic() + wait
    while True:
        for scheme in ("http", "https"):
            try:
                with urllib.request.urlopen(f"{scheme}://{address}/", timeout=5, context=context):
                    return True
            except urllib.error.HTTPError as exc:
                if exc.code < 500:
                    return True
            except (OSError, ValueError):
                pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(1)


def _check_admin_page(shell: RouterShell, had_page: bool) -> None:
    if had_page and not _has_admin_page(shell.settings.address, wait=ADMIN_PAGE_SECONDS):
        shell.run(["cmd_remove", ""])
        raise VpnNodeBuilderError(
            "The administration page of the router does not answer after the change. vpnb removed "
            "its settings. If the page does not come back, restart the router. There is a backup "
            "of the router configuration in .workspace/router."
        )


def restart() -> RouterStatus:
    """Restart the router, wait for it, and complete the setup."""
    workspace = _workspace()
    project = _project(workspace)
    shell = _open(workspace)
    emit("Restarting the router. This can take some minutes...")
    # The router must close the SSH session before it stops.
    shell.run(["cmd_restart"])
    time.sleep(RESTART_PAUSE_SECONDS)
    deadline = time.monotonic() + RESTART_SECONDS
    while True:
        try:
            status = _query(shell, project)
            break
        except RouterNotReachable:
            if time.monotonic() > deadline:
                raise VpnNodeBuilderError(
                    "The router does not answer after its restart. Make sure that this computer "
                    "is on the network of the router, and then set up the router again."
                ) from None
            time.sleep(3)
    if status.state == RESTART:
        raise VpnNodeBuilderError(
            "The router does not support tunnel interfaces, also after a restart."
        )
    return _complete_setup(shell, project, status, back_up=False)


def remove(*, force: bool = False) -> None:
    """Remove all that vpnb added to the router, and forget the router.

    With ``force``, also forget a router that does not answer.
    """
    shell = _open(_workspace())
    try:
        shell.run(["cmd_remove", _public_key(shell.files)], show=True)
    except (RouterNotReachable, RouterSignInFailed, OSError) as exc:
        if not force:
            raise VpnNodeBuilderError(
                f"{exc} vpnb could not remove its settings from the router. To forget the router "
                "without this, use the option --force."
            ) from exc
        emit(
            "[yellow]The settings of vpnb and its SSH key are still on the router.[/yellow]"
        )
    shell.files.delete()
    emit("[green]This project has no router now.[/green]")


# --- Nodes ---


def vpn_users(environ: Mapping[str, str]) -> dict[str, str]:
    """Return the VPN users in the deployment settings and their passwords."""
    users = environ.get("TF_VAR_vpn_users", "").split(",")
    pairs = (user.strip().partition("|") for user in users)
    return {name: password for name, _, password in pairs if name and password}


def _require_ready(shell: RouterShell, project: str) -> RouterStatus:
    status = _query(shell, project)
    if not status.is_ready:
        raise VpnNodeBuilderError(f"The router is not ready: {status.state}. {status.problem}")
    return status


def _open_node(target: NodeTarget, command: str) -> tuple[Deployment, NodeRecord, RouterShell]:
    """Open an IPsec node that is on, and the router."""
    deployment = open_deployment(target, command)
    node = deployment.read_node()
    if node.vpn_type != "ipsec":
        raise VpnNodeBuilderError("The router can use only IPsec nodes.")
    shell = _open(deployment.recipe.workspace)
    return deployment, node, shell


def _require_running(deployment: Deployment, node: NodeRecord) -> None:
    state = deployment.vm_state(node)
    if state != "running":
        raise VpnNodeBuilderError(f'The node is not on. Its state is "{state}".')


def configure(target: NodeTarget, *, user: str, password: str) -> None:
    """Install the VPN of one user of the node on the router.

    The router connects again if it uses this node now.
    """
    deployment, node, shell = _open_node(target, "configure_router")
    if not password:
        password = vpn_users(deployment.environ).get(user, "")
    if not user or not password:
        raise VpnNodeBuilderError("The user name and password of the VPN user cannot be empty.")
    project = deployment.workspace_name
    _require_ready(shell, project)
    _require_running(deployment, node)
    emit(f"Reading the VPN profile of {user}...", markup=False)
    profile = read_profile(read_ipsec_profile(deployment, user=user, password=password))
    name = node_name(project, target)
    description = {
        "label": target.label, "project": project, "address": node.address, "user": user
    }
    shell.run(
        [
            "cmd_configure",
            name,
            json.dumps(description),
            profile.connection(name),
            profile.certificate,
            profile.ca,
            profile.key,
        ],
        show=True,
    )
    # An older node with the same name can be on the list.
    shell.files.remove_pending(name)


def connect(target: NodeTarget) -> None:
    """Send the LAN traffic of the router to the node. Disconnect from the previous node."""
    deployment, node, shell = _open_node(target, "connect_router")
    project = deployment.workspace_name
    status = _require_ready(shell, project)
    configured = status.node(target)
    if configured is None:
        raise VpnNodeBuilderError("The VPN of this node is not configured on the router.")
    if configured.address != node.address:
        raise VpnNodeBuilderError(
            "The address of the node changed. Configure the router VPN of this node again."
        )
    _require_running(deployment, node)
    if status.active:
        emit(f"The router uses {status.active_label} now.", markup=False)
    shell.run(
        ["cmd_install_script", router_script()],
        ["cmd_connect", node_name(project, target)],
        show=True,
    )
    emit(
        f"[green]The router is connected to {target.label}.[/green]\n"
        "A node with a connected router does not stop when it is idle."
    )


def disconnect() -> None:
    """Send the LAN traffic to the normal connection."""
    _open(_workspace()).run(["cmd_disconnect"], show=True)


# --- Other operations that change a node ---


def _remove_pending(shell: RouterShell) -> None:
    """Remove the nodes that vpnb destroyed while the router did not answer."""
    settings = shell.files.load()
    if settings and settings.pending_removal:
        shell.run(["cmd_forget", *settings.pending_removal])
        shell.files.remove_pending(*settings.pending_removal)


@contextmanager
def _warn_about_router(action: str) -> Iterator[None]:
    """A router problem must not stop an operation on a node."""
    try:
        yield
    except (VpnNodeBuilderError, OSError) as exc:
        emit(f"\nCaution: vpnb could not {action}. {exc}\n", markup=False)


def release(deployment: Deployment, *, only_without_tunnel: bool = False) -> None:
    """Disconnect the router from the node, before an operation that can stop the node.

    With ``only_without_tunnel``, keep a connection that operates.

    This computer can be in the LAN of the router. Then the operation would lose
    its own internet connection together with the node.
    """
    workspace = deployment.recipe.workspace
    with _warn_about_router("disconnect the router from the node"):
        if load_settings(workspace) is None:
            return
        shell = _open(workspace)
        status = _query(shell, deployment.workspace_name)
        if not status.is_active(deployment.target):
            return
        if only_without_tunnel and status.state == CONNECTED:
            return
        emit("\nDisconnecting the router from the node...")
        shell.run(["cmd_disconnect"], show=True)
        _wait_for_internet()


def _wait_for_internet() -> None:
    """Wait for the normal connection of the router. Continue after the time in all cases."""
    deadline = time.monotonic() + INTERNET_SECONDS
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("1.1.1.1", 443), timeout=3).close()
            return
        except OSError:
            time.sleep(1)


def forget(deployment: Deployment) -> None:
    """Remove the VPN of a destroyed node from the router, now or when the router answers."""
    workspace = deployment.recipe.workspace
    with _warn_about_router("remove the VPN of the node from the router"):
        if load_settings(workspace) is None:
            return
        shell = _open(workspace)
        name = node_name(deployment.workspace_name, deployment.target)
        shell.files.add_pending(name)
        try:
            _remove_pending(shell)
        except RouterNotReachable as exc:
            raise VpnNodeBuilderError(
                f"{exc} vpnb will do this when the router answers again."
            ) from exc
        emit("The VPN of the node is not on the router.")
