"""The main screen of the dashboard."""

from __future__ import annotations

import os
import signal
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Footer, Label, OptionList, Static

from vpn_node_builder.cloud.nodes import NodeRecord
from vpn_node_builder.core.apply_log import APPLY_LOG_FILENAME
from vpn_node_builder.core.credentials import REQUIRED_CREDENTIALS, configured_clouds
from vpn_node_builder.core.debug import set_debug
from vpn_node_builder.core.environment import CONTROL_FILENAMES
from vpn_node_builder.core.errors import VpnNodeBuilderError, error_text
from vpn_node_builder.core.eula import (
    EULA_URL,
    eula_accepted_path,
    is_eula_accepted,
    should_skip_eula,
)
from vpn_node_builder.core.output import capture_output
from vpn_node_builder.core.paths import running_in_docker
from vpn_node_builder.core.process import run_interactive
from vpn_node_builder.core.version import resolve_version
from vpn_node_builder.core.vpn_type import TUNNEL_TYPES
from vpn_node_builder.core.workspace import (
    WORKSPACE_NAME_ENV,
    WorkspaceContext,
    clouds_enabled,
    clouds_with_regions,
    deployment_folder,
    find_working_dir,
    list_child_dirs,
    set_working_dir,
)
from vpn_node_builder.dashboard.action_list import ActionList
from vpn_node_builder.dashboard.actions import (
    ACTIONS,
    NODE_ACTIONS,
    Action,
    new_node_problem,
    router_node_problem,
    router_problem,
    unavailable_reason,
)
from vpn_node_builder.dashboard.dialogs import (
    ChoiceDialog,
    ConfirmDialog,
    DeployChoices,
    DeployDialog,
    MessageDialog,
    VpnUserDialog,
)
from vpn_node_builder.dashboard.node_table import NodeTable
from vpn_node_builder.dashboard.output_pane import OutputPane
from vpn_node_builder.dashboard.router_dialog import RouterDialog
from vpn_node_builder.dashboard.settings_dialogs import CredentialsDialog, SettingsDialog
from vpn_node_builder.operations import (
    destroy,
    doctor,
    init,
    nodes,
    regions,
    router,
    settings,
    tunnel,
    vpn_config,
)
from vpn_node_builder.operations.context import load_soft_environ
from vpn_node_builder.operations.deploy import DeployRequest, deploy
from vpn_node_builder.operations.node_address import address_problem
from vpn_node_builder.operations.target import NodeTarget, command_line
from vpn_node_builder.router.config import RouterSettings
from vpn_node_builder.router.ssh import HostKey
from vpn_node_builder.terraform.backend import state_bucket_name, state_suffix


@contextmanager
def _ignore_interrupt() -> Iterator[None]:
    """Ctrl-C must stop only the command that uses the terminal, not vpnb."""
    previous = signal.signal(signal.SIGINT, lambda *_: None)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


def _has_control_files(directory: Path) -> bool:
    return all((directory / name).is_file() for name in CONTROL_FILENAMES)


def _shown_directory(directory: Path) -> str:
    """Return the directory as the user knows it.

    In Docker the path is always ``/work``. The launcher gives only the name of
    the directory on the computer of the user.
    """
    name = os.environ.get(WORKSPACE_NAME_ENV, "").strip()
    return name if name and running_in_docker() else str(directory)


class Dashboard(App[None]):
    """Deployed nodes at the top, actions on the left, output on the right.

    Each operation runs in a worker thread, and only one can run at a time. A
    thread must use :meth:`_from_thread` to change the screen.
    """

    TITLE = "vpnb"
    CSS_PATH = "dashboard.tcss"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("n", "start('new')", "New"),
        Binding("p", "start('plan')", "Plan"),
        Binding("d", "start('deploy')", "Deploy"),
        Binding("s", "start('ssh')", "SSH"),
        Binding("c", "start('credentials')", "Credentials"),
        Binding("v", "start('settings')", "Settings"),
        Binding("r", "start('refresh')", "Refresh"),
        Binding("f", "auto_scroll", "Auto-scroll"),
        Binding("z", "wide", "Wide"),
        Binding("t", "trace", "Trace"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.cwd = Path.cwd()
        self.workspace: WorkspaceContext | None = None
        self.environ: dict[str, str] = {}
        self.router: router.RouterStatus | None = None
        self._router_reads = 0
        self.busy = False
        self.trace_output = False
        self.last_result = ""
        self._refreshing = False
        self._refresh_again = False
        self._credentials_offered = False
        self._planned: DeployRequest | None = None  # The plan that waits for an approval.

    def compose(self) -> ComposeResult:
        yield Static(id="title", markup=False)
        yield NodeTable(id="nodes")
        with Horizontal(id="body"):
            yield ActionList(id="actions")
            with Vertical(id="right"):
                yield OutputPane(id="output")
                with Vertical(id="approval"):
                    yield Label(id="approval-text", markup=False)
                    with Horizontal():
                        yield Button("Deploy", id="approve", variant="warning", compact=True)
                        yield Button("Cancel", id="reject", compact=True)
        yield Footer()

    def on_mount(self) -> None:
        self.table = self.query_one(NodeTable)
        self.actions = self.query_one(ActionList)
        self.output = self.query_one(OutputPane)
        self.approval = self.query_one("#approval")
        self.approval.display = False
        self._show_title()
        self._show_actions()
        self.table.focus()
        self._open_project()

    # --- Project ---

    def _open_project(self) -> None:
        """Ask before the first change to a directory that is not a project."""
        has_files = any((self.cwd / name).is_file() for name in CONTROL_FILENAMES)
        if find_working_dir(self.cwd) is None and not has_files:
            self.push_screen(
                ConfirmDialog(
                    f"This directory is not a vpnb project:\n\n  {_shown_directory(self.cwd)}\n\n"
                    "Do you want to make the configuration files here?",
                    yes="Create the files",
                    no="Quit",
                ),
                lambda yes: self._check_eula(create_files=True) if yes else self.exit(),
            )
        else:
            self._check_eula()

    def _check_eula(self, *, create_files: bool = False) -> None:
        """Open the workspace after the user accepts the license."""
        self.workspace = set_working_dir(cwd=self.cwd)
        root = self.workspace.workspace_root

        def proceed() -> None:
            if create_files:
                self._do_init()
            elif not _has_control_files(self.workspace.working_dir):
                self._offer_init()
            else:
                self.refresh_nodes()

        def answer(yes: bool | None) -> None:
            if yes:
                eula_accepted_path(root).touch()
                proceed()
            else:
                self.last_result = "EULA was not accepted."
                self.exit()

        if should_skip_eula() or is_eula_accepted(root):
            proceed()
        else:
            self.push_screen(
                ConfirmDialog(
                    "Before you can deploy Cloud nodes you need to review and accept the "
                    "NovAssist Software End User Agreement. The terms are at:\n\n"
                    f"  {EULA_URL}\n\nDo you agree to the terms?",
                    yes="I agree",
                    no="Quit",
                ),
                answer,
            )

    def _offer_init(self) -> None:
        self._confirm(
            "This project does not have all its configuration files. Do you want to make them?",
            "Create the files",
            self._do_init,
            no="Not now",
        )

    def _offer_credentials(self) -> None:
        """Ask one time for the credentials of a new project."""
        assert self.workspace is not None
        is_new = not configured_clouds(self.environ) and not self.table.records
        # Do not open the dialog over a different dialog or during an operation.
        is_idle = not self.busy and len(self.screen_stack) == 1
        has_files = _has_control_files(self.workspace.working_dir)
        if is_new and is_idle and has_files and not self._credentials_offered:
            self._credentials_offered = True
            self.action_start("credentials")

    def _do_credentials(self) -> None:
        workspace = self.workspace
        assert workspace is not None
        environ = settings.load_values(workspace)
        dialog = CredentialsDialog(
            settings.CREDENTIALS,
            environ,
            lambda changes, unique_bucket: settings.save_credentials(
                workspace, environ, changes, unique_bucket=unique_bucket
            ),
            bucket=state_bucket_name(deployment_folder(workspace, environ), "<region>", environ),
            unique=bool(state_suffix(environ)),
            can_change=settings.can_change_bucket(workspace),
        )
        self.push_screen(dialog, self._settings_closed)

    def _do_settings(self) -> None:
        workspace = self.workspace
        assert workspace is not None
        environ = settings.load_values(workspace)
        dialog = SettingsDialog(
            "Deployment settings",
            "vpnb writes the values to build-vars.sh. A node that exists changes only when you "
            "deploy it. Show its plan first, because some changes replace the VM.",
            settings.deployment_settings(workspace, environ),
            environ,
            lambda changes: settings.save_deployment_settings(workspace, changes),
        )
        self.push_screen(dialog, self._settings_closed)

    def _settings_closed(self, saved: bool | None) -> None:
        if saved:
            self.notify("The settings are saved.")
            self.refresh_nodes()

    def _show_title(self) -> None:
        name = deployment_folder(self.workspace, self.environ) if self.workspace else "-"
        clouds = ", ".join(configured_clouds(self.environ)) or "no credentials"
        trace = "   trace output: on" if self.trace_output else ""
        self.query_one("#title", Static).update(
            f"vpnb {resolve_version()}   workspace: {name}   clouds: {clouds}{trace}"
        )

    # --- Nodes ---

    def refresh_nodes(self) -> None:
        """Read the nodes and their status in a thread."""
        if self.workspace is None:
            return
        # Without an internet connection, the clouds need minutes to fail. The router can be
        # the cause. Thus, always read the router immediately, and not after the clouds.
        router_thread = self._start_router_read(self.workspace)
        if self._refreshing:
            # An operation can change a node after the thread reads its status.
            self._refresh_again = True
            return
        self._refreshing = True
        self.table.border_subtitle = "reading the status..."
        self._read_nodes(self.workspace, router_thread)

    @work(thread=True)
    def _read_nodes(self, workspace: WorkspaceContext, router_thread: threading.Thread) -> None:
        problem = ""
        with capture_output(lambda _: None):
            environ = load_soft_environ(workspace.working_dir)
            try:
                found = nodes.nodes_without_status(workspace.workspace_root, environ)
                self._from_thread(self._show_nodes, found, environ)
                if found:
                    self._from_thread(self._show_nodes, nodes.nodes_with_status(), environ)
                else:
                    problem = "No nodes have been deployed"
            except Exception as exc:  # noqa: BLE001 - the dashboard must stay open
                problem = error_text(exc).splitlines()[0]
                self._from_thread(self._status_is_unknown)
        router_thread.join()
        self._from_thread(self._refresh_ended, problem)

    def _start_router_read(self, workspace: WorkspaceContext) -> threading.Thread:
        self._router_reads += 1
        thread = threading.Thread(
            target=self._read_router, args=(workspace, self._router_reads), daemon=True
        )
        thread.start()
        return thread

    def _read_router(self, workspace: WorkspaceContext, number: int) -> None:
        with capture_output(lambda _: None):
            status = self._router_status(workspace)
        # A slow read must not replace the result of a newer one.
        if number == self._router_reads:
            self._from_thread(self._show_router, status)

    def _router_status(self, workspace: WorkspaceContext) -> router.RouterStatus | None:
        """Read the status of the router. A problem must not stop the dashboard."""
        try:
            return router.read_status(workspace)
        except Exception as exc:  # noqa: BLE001 - the dashboard must stay open
            settings = self.router.address if self.router else "?"
            return router.RouterStatus(settings, "unknown", problem=error_text(exc))

    def _show_router(self, status: router.RouterStatus | None) -> None:
        self.router = status
        self._show_table(list(self.table.records.values()))
        self._show_actions()

    def _show_table(self, found: list[NodeRecord]) -> None:
        """Show the nodes, and mark the node that the router uses."""
        targets = (nodes.target_of(node) for node in found)
        self.table.router_node = next(
            (target for target in targets if self.router and self.router.is_active(target)), None
        )
        self.table.show(found)

    def _from_thread(self, callback: Callable[..., Any], *args: Any) -> None:
        if self.is_running:
            self.call_from_thread(callback, *args)

    def _show_nodes(self, found: list[NodeRecord], environ: dict[str, str]) -> None:
        self.environ = environ
        self._show_table(found)
        self._show_title()
        self._show_actions()

    def _status_is_unknown(self) -> None:
        """Keep the last known nodes, but do not show an old status."""
        self._show_table(
            [
                replace(node, state="unknown") if node.deployed else node
                for node in self.table.records.values()
            ]
        )
        self._show_actions()

    def _refresh_ended(self, subtitle: str) -> None:
        self._refreshing = False
        self.table.border_subtitle = subtitle
        if self._refresh_again:
            self._refresh_again = False
            self.refresh_nodes()
        else:
            self._offer_credentials()

    def _selected_node(self) -> NodeRecord | None:
        target = self.table.selected
        return self.table.records[target] if target else None

    @on(DataTable.RowHighlighted, "#nodes")
    def _show_actions(self) -> None:
        status = f"{self.router.address}: {self.router.summary}" if self.router else ""
        self.actions.show(self._selected_node(), self._unavailable_reason, status)

    def _unavailable_reason(self, action: Action) -> str | None:
        """Tell why ``action`` is not possible for the selected node or the workspace."""
        node = self._selected_node()
        if action.id in {"router_vpn", "router_connect"}:
            return router_node_problem(action, node, self.router) if node else None
        if action.id.startswith("router"):
            return router_problem(
                action, self.router, list(self.table.records.values()), self.environ
            )
        if action in NODE_ACTIONS:
            return unavailable_reason(action, node, self.environ) if node else None
        # Without the configuration files, the action offers to make them.
        if action.id == "new" and self.workspace and _has_control_files(self.workspace.working_dir):
            enabled = clouds_enabled(self.environ)
            clouds = [cloud for cloud in configured_clouds(self.environ) if cloud in enabled]
            return new_node_problem(clouds, self.environ)
        return None

    def _usable_clouds(self) -> list[str]:
        """Return the enabled clouds that have credentials, or that need none."""
        configured = configured_clouds(self.environ)
        return [
            cloud
            for cloud in sorted(clouds_enabled(self.environ))
            if cloud in configured or cloud not in REQUIRED_CREDENTIALS
        ]

    @on(DataTable.RowSelected, "#nodes")
    def _node_selected(self) -> None:
        self.actions.focus()

    # --- Actions ---

    @on(OptionList.OptionSelected, "#actions")
    def _action_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_id:
            self.action_start(event.option_id)

    def action_start(self, action_id: str) -> None:
        """Start the action, if the workspace and the node permit it."""
        if self.workspace is None:
            return
        action = ACTIONS[action_id]
        arguments: list[NodeTarget] = []
        if action in NODE_ACTIONS:
            node = self._selected_node()
            if node is None:
                self.notify("Select a node first.", severity="warning")
                return
            arguments = [nodes.target_of(node)]
        reason = self._unavailable_reason(action)
        if reason:
            self.notify(f"Not possible: {reason}.", severity="warning")
            return
        if action.exclusive and self.busy:
            self.notify("Wait until the operation is complete.", severity="warning")
        elif action.needs_files and not _has_control_files(self.workspace.working_dir):
            self._offer_init()
        else:
            try:
                getattr(self, f"_do_{action_id}")(*arguments)
            except (VpnNodeBuilderError, OSError, UnicodeError) as exc:
                # For example, a configuration file with an error. The dashboard must stay open.
                self.push_screen(MessageDialog(f"{action.label} is not possible", error_text(exc)))

    def _command(
        self, action_id: str, target: NodeTarget | None = None, options: Sequence[str] = ()
    ) -> str:
        """Return the direct command for an action, to show it in the output."""
        command = ACTIONS[action_id].command
        return command_line(command, target, options, debug=self.trace_output)

    def _do_refresh(self) -> None:
        self.refresh_nodes()

    def _do_password(self, target: NodeTarget) -> None:
        node = self.table.records[target]
        self.push_screen(
            MessageDialog(
                f"Administrator of {target.label}",
                f"User:     {node.root_user}\nPassword: {node.root_passwd}",
                secret=node.root_passwd,
            )
        )

    def _do_error(self, target: NodeTarget) -> None:
        log = self._log_path(target, APPLY_LOG_FILENAME)
        error = f"{self.table.records[target].error}\n\nFull log: {self._relative(log)}"
        self.push_screen(MessageDialog(f"Last error of {target.label}", error))

    def _do_plan(self, target: NodeTarget) -> None:
        self._deploy(DeployRequest(target, show=True))

    def _do_deploy(self, target: NodeTarget) -> None:
        self._open_deploy_form("Deploy", DeployRequest(target))

    def _do_upgrade(self, target: NodeTarget) -> None:
        self._open_deploy_form(
            "Replace the VM, keep the data", DeployRequest(target, upgrade=True)
        )

    def _do_rebuild(self, target: NodeTarget) -> None:
        self._open_deploy_form(
            "Rebuild the VM, delete the data", DeployRequest(target, rebuild=True)
        )

    def _open_deploy_form(self, title: str, base: DeployRequest) -> None:
        dialog = DeployDialog(
            f"{title}: {base.target.label}",
            base=base,
            # A node that is not deployed has no settings to keep.
            keep_idle=self.table.records[base.target].deployed,
            debug=self.trace_output,
        )
        self.push_screen(dialog, self._deploy_form_closed)

    def _do_new(self) -> None:
        assert self.workspace is not None
        configured = configured_clouds(self.environ)
        usable = self._usable_clouds()
        root = self.workspace.template_dir
        recipes = {
            name: [cloud for cloud in list_child_dirs(root / name) if cloud in usable]
            for name in list_child_dirs(root)
        }
        choices = DeployChoices(
            # Show a node type that the user can deploy first.
            recipes=dict(sorted(recipes.items(), key=lambda item: item[0] != "sandbox")),
            clouds=usable,
            clouds_with_regions=clouds_with_regions(self.environ),
            clouds_without_credentials=[c for c in REQUIRED_CREDENTIALS if c not in configured],
            clouds_without_address=frozenset(c for c in usable if address_problem(c, self.environ)),
            existing=frozenset(self.table.records),
            regions_of=regions.regions_of,
        )
        self.push_screen(
            DeployDialog("Deploy a new node", choices=choices, debug=self.trace_output),
            self._deploy_form_closed,
        )

    def _deploy_form_closed(self, request: DeployRequest | None) -> None:
        if request is not None:
            self._confirm_deploy(request)

    def _confirm_deploy(self, request: DeployRequest) -> None:
        """Deploy. A rebuild deletes data, so ask the user to type the region."""
        if request.rebuild and not request.show:
            self._confirm_typed(
                f"This replaces the VM of {request.target.label} and DELETES its data volume.",
                request.target,
                "Rebuild",
                lambda: self._deploy(request),
            )
        else:
            self._deploy(request)

    def _confirm_typed(
        self, text: str, target: NodeTarget, yes: str, proceed: Callable[[], None]
    ) -> None:
        self._confirm(text, yes, proceed, expected=target.region or target.cloud)

    def _confirm(
        self,
        text: str,
        yes: str,
        proceed: Callable[[], None],
        *,
        no: str = "Cancel",
        expected: str = "",
    ) -> None:
        """Call ``proceed`` if the user accepts."""
        self.push_screen(
            ConfirmDialog(text, yes=yes, no=no, expected=expected),
            lambda accepted: proceed() if accepted else None,
        )

    def _deploy(self, request: DeployRequest) -> None:
        def planned(_: object) -> None:
            # The plan already did -c and -i. The deploy must not do them again.
            self._planned = replace(request, show=False, clean=False, init=False)
            self.query_one("#approval-text", Label).update(
                f"Deploy these changes to {request.target.label}?"
            )
            self.approval.display = True

        self._run(
            f"{'plan' if request.show else 'deploy'} {request.target.label}",
            request.command(debug=self.trace_output),
            lambda: deploy(request),
            log=self._log_path(request.target, "plan.log" if request.show else APPLY_LOG_FILENAME),
            done=planned if request.show else None,
        )

    @on(Button.Pressed, "#approve")
    def _approve_plan(self) -> None:
        """Deploy the plan. The approval stays open until the deploy starts."""
        request = self._planned
        if request and not self.busy:
            self._confirm_deploy(request)

    @on(Button.Pressed, "#reject")
    def _close_approval(self) -> None:
        self._planned = None
        self.approval.display = False
        self.output.focus()

    def _do_download(self, target: NodeTarget) -> None:
        def closed(values: tuple[str, str] | None) -> None:
            if values is None:
                return
            user, password = values
            self._run(
                f"download {target.label}",
                self._command("download", target, ["-u", user, "-p", "<password>"]),
                lambda: vpn_config.download_vpn_config(target, user=user, password=password),
            )

        self.push_screen(VpnUserDialog(), closed)

    def _do_ssh(self, target: NodeTarget) -> None:
        self._run_in_terminal(
            f"SSH {target.label}",
            self._command("ssh", target),
            lambda: nodes.ssh_command(target),
            "Use 'exit' to go back to the dashboard.",
        )

    def _do_tunnel(self, target: NodeTarget) -> None:
        def closed(tunnel_type: str | None) -> None:
            if tunnel_type is None:
                return
            self._run_in_terminal(
                f"tunnel {target.label}",
                self._command("tunnel", target, ["-t", tunnel_type]),
                lambda: tunnel.prepare_tunnel(target, tunnel_type),
                "Press Ctrl-C to stop the tunnel and go back to the dashboard.",
            )

        self.push_screen(ChoiceDialog("Tunnel type", TUNNEL_TYPES, yes="Start"), closed)

    # --- Router ---

    def _do_router(self) -> None:
        assert self.workspace is not None
        saved = router.load_settings(self.workspace)

        def closed(result: tuple[RouterSettings, str] | None) -> None:
            if result is None:
                return
            settings, password = result
            self._run(
                f"examine the router {settings.address}",
                self._command("router", options=[settings.address]),
                lambda: router.check_host_key(settings),
                done=lambda found: self._approve_host_key(settings, password, *found),
            )

        self.push_screen(RouterDialog(saved, self.router), closed)

    def _approve_host_key(
        self, settings: RouterSettings, password: str, key: HostKey, is_new: bool
    ) -> None:
        def set_up() -> None:
            self._run(
                f"set up the router {settings.address}",
                self._command("router", options=[settings.address]),
                lambda: router.setup(settings, key, password),
                done=self._router_set_up,
            )

        if not is_new:
            set_up()
            return
        self._confirm(
            f"The router at {settings.address} has this host key:\n\n  {key.fingerprint}\n\n"
            "Continue only if this is your router. vpnb sends it the root password.",
            "This is my router",
            set_up,
        )

    def _router_set_up(self, status: router.RouterStatus) -> None:
        if status.state != router.RESTART:
            self.notify(f"The router is {status.state}.")
            return
        self._confirm(
            "The packages are installed. The router must restart before it can make a tunnel. "
            "All devices lose their connection for some minutes.",
            "Restart the router",
            lambda: self._run(
                "restart the router",
                self._command("router", options=[status.address, "--restart"]),
                router.restart,
                done=self._router_set_up,
            ),
            no="Not now",
        )

    def _do_router_status(self) -> None:
        self._run("router status", self._command("router_status"), router.show_status)

    def _do_router_disconnect(self) -> None:
        self._run(
            "disconnect the router", self._command("router_disconnect"), router.disconnect
        )

    def _do_router_remove(self) -> None:
        assert self.router is not None
        force = self.router.state in {router.NOT_REACHABLE, router.SIGN_IN_FAILED}
        text = (
            f"vpnb cannot sign in to the router {self.router.address} ({self.router.state}). "
            "vpnb can forget it, but its settings and the VPN keys of your nodes stay on the "
            "router."
            if force
            else f"This removes the VPN of all nodes, the settings and the SSH key of vpnb from "
            f"the router {self.router.address}. The LAN uses the normal connection. The installed "
            "packages stay."
        )
        self._confirm(
            text,
            "Forget the router" if force else "Remove",
            lambda: self._run(
                "remove the router",
                self._command("router_remove", options=["--force"] if force else []),
                lambda: router.remove(force=force),
            ),
        )

    def _do_router_vpn(self, target: NodeTarget) -> None:
        def closed(result: tuple[str, str] | None) -> None:
            if result is None:
                return
            user, password = result
            self._run(
                f"configure the router for {target.label}",
                self._command("router_vpn", target, ["-u", user]),
                lambda: router.configure(target, user=user, password=password),
            )

        self.push_screen(
            VpnUserDialog(
                f"Router VPN: {target.label}",
                "Use a VPN user that only the router has. Then you can delete this user if you "
                "lose the router.",
                yes="Configure",
                users=router.vpn_users(self.environ),
            ),
            closed,
        )

    def _do_router_connect(self, target: NodeTarget) -> None:
        assert self.router is not None
        previous = (
            f"The router disconnects from {self.router.active_label}.\n\n"
            if self.router.active
            else ""
        )
        self._confirm(
            f"All devices in the LAN of the router will use {target.label}.\n\n{previous}"
            "- While the router is connected, the node does not stop when it is idle. This "
            "can cost money.\n"
            "- If the tunnel stops, the LAN has no internet connection until the tunnel "
            "starts again or you disconnect the router.",
            "Connect",
            lambda: self._run(
                f"connect the router to {target.label}",
                self._command("router_connect", target),
                lambda: router.connect(target),
            ),
        )

    def _do_stop(self, target: NodeTarget) -> None:
        self._run_simple("stop", target, nodes.stop)

    def _do_start(self, target: NodeTarget) -> None:
        self._run_simple("start", target, nodes.start)

    def _do_reinit(self, target: NodeTarget) -> None:
        self._run_simple("reinit", target, destroy.reinit)

    def _do_destroy(self, target: NodeTarget) -> None:
        self._confirm_typed(
            f"This destroys {target.label} and its data.",
            target,
            "Destroy",
            lambda: self._run_simple("destroy", target, destroy.destroy),
        )

    def _do_regions(self) -> None:
        clouds = configured_clouds(self.environ)
        if not clouds:
            self.notify("Press c to set the credentials of a cloud.", severity="warning")
            return

        def closed(cloud: str | None) -> None:
            if cloud:
                self._run(
                    f"regions of {cloud}",
                    command_line("show-regions", options=[cloud]),
                    lambda: regions.show_regions(cloud),
                )

        self.push_screen(ChoiceDialog("Show the regions of a cloud", clouds, yes="Show"), closed)

    def _do_doctor(self) -> None:
        self._run("check", command_line("doctor"), doctor.doctor)

    def _do_init(self) -> None:
        self._run("create configuration files", command_line("init"), init.init)

    def _do_destroy_all(self) -> None:
        command = self._command("destroy_all")

        def confirm(plan: destroy.DestroyAllPlan) -> None:
            if not plan.nodes:
                self.notify("There are no nodes to destroy.")
                return
            dialog = ConfirmDialog(
                f"The following will be destroyed:\n\n{destroy.describe_destroy_all(plan)}",
                yes="Destroy all",
                expected=plan.base_name,
            )
            self.push_screen(dialog, lambda yes: destroy_all(plan) if yes else None)

        def destroy_all(plan: destroy.DestroyAllPlan) -> None:
            self._run("destroy all", command, lambda: destroy.destroy_all(plan))

        self._run("find all nodes", command, destroy.plan_destroy_all, done=confirm)

    # --- Operations ---

    def _log_path(self, target: NodeTarget, name: str) -> Path:
        assert self.workspace is not None
        return self.workspace.workspace_root / target.label / name

    def _relative(self, path: Path) -> Path:
        assert self.workspace is not None
        return path.relative_to(self.workspace.working_dir)

    def _run_simple(
        self, action_id: str, target: NodeTarget, operation: Callable[[NodeTarget], None]
    ) -> None:
        """Run an operation that needs only the node."""
        self._run(
            f"{action_id} {target.label}",
            self._command(action_id, target),
            lambda: operation(target),
            log=self._log_path(target, APPLY_LOG_FILENAME),
        )

    def _run(
        self,
        title: str,
        command: str,
        operation: Callable[[], Any],
        *,
        log: Path | None = None,
        done: Callable[[Any], None] | None = None,
    ) -> None:
        """Run ``operation`` in a thread and show its output.

        ``log`` is the file that the operation can write. ``done`` gets the
        result of the operation after success.
        """
        self.busy = True
        self._planned = None
        self.approval.display = False
        self.output.start(f"{title}: running")
        self.output.add(Text(f"$ {command}\n", style="bold cyan"))
        self.output.focus()
        self._work(title, operation, log, done)

    @work(thread=True)
    def _work(
        self,
        title: str,
        operation: Callable[[], Any],
        log: Path | None,
        done: Callable[[Any], None] | None,
    ) -> None:
        started = time.time()
        result: Any = None
        error = ""
        set_debug(self.trace_output)
        with capture_output(lambda content: self._from_thread(self.output.add, content)):
            try:
                result = operation()
            except Exception as exc:  # noqa: BLE001 - the dashboard must stay open
                error = error_text(exc)
            finally:
                set_debug(False)
        # An operation does not always write its log. Do not show an old one.
        if log and not (log.is_file() and log.stat().st_mtime >= started - 1):
            log = None
        self._from_thread(self._finished, title, result, error, log, done)

    def _finished(
        self,
        title: str,
        result: Any,
        error: str,
        log: Path | None,
        done: Callable[[Any], None] | None,
    ) -> None:
        self.busy = False
        self._show_result(title, error)
        if log:
            path = self._relative(log)
            self.output.add(Text(f"\nFull log: {path}", style="dim"))
            self.last_result += f" (log: {path})"
        if done and not error:
            done(result)
        self.refresh_nodes()

    def _show_result(self, title: str, error: str = "") -> None:
        if error:
            self.output.add(Text(f"\nERROR! {error}", style="red"))
            self.notify("The operation failed. Read the output.", severity="error")
        state = "failed" if error else "complete"
        self.output.status = f"{title}: {state}"
        self.last_result = f"vpnb {title}: {state}"

    def _run_in_terminal(
        self, title: str, command: str, prepare: Callable[[], list[str]], hint: str
    ) -> None:
        """Give the terminal to the command that ``prepare`` returns."""

        def ready(args: list[str]) -> None:
            try:
                with self.suspend(), _ignore_interrupt():
                    print(f"\n{title}. {hint}\n", flush=True)
                    code = run_interactive(args)
            except VpnNodeBuilderError as exc:
                self._show_result(title, str(exc))
            else:
                self.output.add(Text(f"{title}: ended (code {code})"))

        self._run(title, command, prepare, done=ready)

    # --- Keys ---

    def action_auto_scroll(self) -> None:
        self.output.set_auto_scroll(not self.output.auto_scroll)

    def action_wide(self) -> None:
        self.query_one("#body").toggle_class("wide")
        self.call_after_refresh(self.output.wrap_again)

    def action_trace(self) -> None:
        self.trace_output = not self.trace_output
        self._show_title()

    async def action_quit(self) -> None:
        if self.busy:
            self.notify("You can quit when the operation is complete.", severity="warning")
        else:
            self.exit()
