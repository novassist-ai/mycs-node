"""Download the VPN client configuration from a node."""

from __future__ import annotations

import http.client
import os
import platform
import shutil
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from base64 import b64encode
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rich.markup import escape

from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.node_output import (
    first_instance,
    has_masking,
    output_text,
    read_node_output,
)
from vpn_node_builder.core.output import emit, is_captured
from vpn_node_builder.core.workspace import deployment_name
from vpn_node_builder.operations.deployment import Deployment, open_deployment
from vpn_node_builder.operations.target import NodeTarget

# Maximum time to wait for the node, for all files of one command.
DOWNLOAD_WAIT_SECONDS = 600
RETRY_SECONDS = 5

# The macOS launcher sets this variable when vpnb runs in Docker. The launcher
# opens the profile whose path is in the file.
OPEN_REQUEST_ENV = "VPNB_OPEN_REQUEST"


def _wait_reason(exc: Exception) -> str:
    """Give a short reason for a download that did not succeed."""
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} {exc.reason}"
    if isinstance(exc, urllib.error.URLError):
        return str(exc.reason)
    return str(exc) or type(exc).__name__


def _download(
    url: str,
    dest: Path,
    *,
    user: str,
    password: str,
    skip_ssl: bool,
    deadline: float,
) -> None:
    """Download ``url`` to ``dest``. Try again until ``deadline``.

    A new node needs some minutes before it can supply the files. During that
    time, connection errors and most HTTP errors are normal. HTTP 401 is not:
    it tells that the user name or the password is incorrect.
    """
    token = b64encode(f"{user}:{password}".encode()).decode()
    request = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})
    # nosec - intentional for self-signed bastion certs when not certified
    context = ssl._create_unverified_context() if skip_ssl else None
    last_reason = None
    while True:
        try:
            with urllib.request.urlopen(request, context=context, timeout=30) as resp:
                content = resp.read()
            break
        except (OSError, http.client.HTTPException) as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code == 401:
                raise VpnNodeBuilderError(
                    f"The node did not accept the password of user '{user}'. "
                    "Make sure that the user name and the password are correct."
                ) from exc
            reason = _wait_reason(exc)
            if time.monotonic() + RETRY_SECONDS > deadline:
                raise VpnNodeBuilderError(
                    f"The download of {url} did not complete in "
                    f"{DOWNLOAD_WAIT_SECONDS // 60} minutes. Last error: {reason}. "
                    f"Make sure that the node is running and that user '{user}' "
                    "exists. Then run the command again."
                ) from exc
            if reason != last_reason:
                emit(
                    f"Waiting for VPN node to become available ({reason})...",
                    markup=False,
                )
                last_reason = reason
            time.sleep(RETRY_SECONDS)
    # Write only a complete download. Keep the old file if the download fails.
    dest.write_bytes(content)


@dataclass(frozen=True)
class _NodeFiles:
    """The files of one VPN user on the web server of the node."""

    url: str
    user: str
    password: str
    skip_ssl: bool
    deadline: float

    def download(self, name: str, directory: Path) -> Path:
        dest = directory / name
        _download(
            f"{self.url}/{name}",
            dest,
            user=self.user,
            password=self.password,
            skip_ssl=self.skip_ssl,
            deadline=self.deadline,
        )
        return dest


def download_vpn_config(target: NodeTarget, *, user: str, password: str) -> None:
    """Download the client files of one VPN user."""
    deployment = open_deployment(target, "download_vpn_config")
    if not user or not password:
        raise VpnNodeBuilderError("The user name and password of the VPN user cannot be empty.")
    deployment.require_run_dir()
    output = read_node_output(deployment.output_path)
    vpn_type = output_text(output, "cb_vpn_type")
    if not vpn_type:
        raise VpnNodeBuilderError("Node does not provide a VPN service.")
    if vpn_type == "wireguard":
        emit(
            "\n[yellow]The Space node is configured with a wireguard VPN which "
            "can be configured only via the MyCS node service API.[/yellow]"
        )
        return
    if vpn_type not in {"openvpn", "ipsec"}:
        raise VpnNodeBuilderError(f"Unknown VPN type '{vpn_type}'.")

    files = _node_files(deployment, output, user, password)
    emit(f'\n[green]Downloading VPN configs from "{escape(files.url)}/"...[/green]')

    # Only an OpenVPN node makes the client_tunnel script.
    if vpn_type == "openvpn" and has_masking(output):
        files.download("client_tunnel", deployment.run_dir).chmod(0o755)

    node_name = output_text(output, "cb_vpc_name") or "node"
    configs_dir = deployment.recipe.workspace.working_dir / "configs" / node_name
    configs_dir.mkdir(parents=True, exist_ok=True)
    config_name = _config_name(deployment) + (
        ".ovpn" if vpn_type == "openvpn" else ".mobileconfig"
    )

    os_type = platform.system()
    if os_type == "Darwin":
        # macOS opens the file in the correct application.
        config = files.download(config_name, configs_dir)
        subprocess.run(["open", str(config)], check=False)
        if vpn_type == "ipsec":
            _show_profile_steps()
    elif os_type == "Linux":
        if vpn_type == "openvpn":
            _download_tunnelblick(files, configs_dir)
        config = files.download(config_name, configs_dir)
        if vpn_type == "ipsec":
            files.download(f"{user}.p12", configs_dir)
        _show_files(files, configs_dir, vpn_type)
        request = os.environ.get(OPEN_REQUEST_ENV)
        if vpn_type == "ipsec" and request:
            project = deployment.recipe.workspace.working_dir
            _request_open(Path(request), config.relative_to(project))
            _show_profile_steps()
    else:
        raise VpnNodeBuilderError(
            "Unable to determine OS type for VPN download. "
            f"Download manually from {files.url}"
        )


def _node_files(
    deployment: Deployment, output: dict[str, Any], user: str, password: str
) -> _NodeFiles:
    return _NodeFiles(
        url=f"https://{_web_host(output)}/static/~{user}",
        user=user,
        password=password,
        # A node that is not certified has a self-signed certificate.
        skip_ssl=deployment.environ.get("TF_VAR_certify_bastion") in {None, "", "false"},
        deadline=time.monotonic() + DOWNLOAD_WAIT_SECONDS,
    )


def _config_name(deployment: Deployment) -> str:
    target = deployment.target
    return deployment_name(deployment.workspace_name, target.cloud, target.region)


def read_ipsec_profile(deployment: Deployment, *, user: str, password: str) -> bytes:
    """Return the ``.mobileconfig`` profile of a user. Do not keep it in the project."""
    output = read_node_output(deployment.output_path)
    with tempfile.TemporaryDirectory() as directory:
        files = _node_files(deployment, output, user, password)
        return files.download(
            f"{_config_name(deployment)}.mobileconfig", Path(directory)
        ).read_bytes()


def _request_open(request: Path, profile: Path) -> None:
    """Tell the macOS launcher to open ``profile``, a path in the project."""
    # The launcher must not read an incomplete file.
    incomplete = request.with_suffix(".tmp")
    incomplete.write_text(profile.as_posix(), encoding="utf-8")
    incomplete.replace(request)


def _show_profile_steps() -> None:
    """macOS opens a profile, but only the user can install it."""
    emit(
        "\nmacOS opens the VPN profile. To install it, go to System Settings > General > "
        "Device Management and double-click the profile. In older versions of macOS, "
        "search for Profiles in the settings.\n",
        markup=False,
    )


def _web_host(output: dict[str, Any]) -> str:
    """Return the host and the port of the web server of the node."""
    instance = first_instance(output)
    uses_dns = output_text(output, "cb_dns_configured") == "true"
    host = str(instance.get("fqdn" if uses_dns else "public_ip") or "")
    port = str(instance.get("api_port") or "443")
    return host if port in {"443", "null"} else f"{host}:{port}"


def _download_tunnelblick(files: _NodeFiles, configs_dir: Path) -> None:
    """Replace the Tunnelblick configuration, which is a directory in a zip file."""
    zipped = files.download("openvpn-config.tunnelblick.zip", configs_dir)
    for old in configs_dir.glob("*.tblk"):
        if old.is_dir():
            shutil.rmtree(old)
    subprocess.run(
        ["unzip", "-q", "-o", str(zipped), "-d", str(configs_dir)],
        check=False,
        capture_output=is_captured(),
    )
    zipped.unlink(missing_ok=True)


def _show_files(files: _NodeFiles, configs_dir: Path, vpn_type: str) -> None:
    """Show the files, and tell the user how to use them."""
    emit(
        f'\nVPN client config files downloaded to "configs/{configs_dir.name}/":\n', markup=False
    )
    for path in sorted(configs_dir.iterdir()):
        emit(f'- "{path.name}"', markup=False)
    if vpn_type == "openvpn":
        emit("\nImport it to your OpenVPN or Tunnelblick client and login using:\n")
        emit(f"  user: {files.user}", markup=False)
        # The dashboard keeps its output on the screen. Do not show the password there.
        shown = "(hidden)" if is_captured() else files.password
        emit(f"  password: {shown}\n", markup=False)
    else:
        emit(
            f'\nImport the "{files.user}.p12" / mobileconfig profile as appropriate '
            "for your client.\n",
            markup=False,
        )
