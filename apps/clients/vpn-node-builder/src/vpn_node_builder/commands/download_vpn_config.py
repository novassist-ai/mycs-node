"""``vpnb download-vpn-config``."""

from __future__ import annotations

import http.client
import json
import platform
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from base64 import b64encode
from pathlib import Path

import typer
from rich.console import Console

from vpn_node_builder.commands._context import (
    prepare_command_context,
    require_run_dir,
    resolve_deployment,
)
from vpn_node_builder.core.cli_options import resolve_option
from vpn_node_builder.core.debug import set_debug
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.workspace import (
    PLACEHOLDER_CLOUD,
    PLACEHOLDER_NODE_TYPE,
    deployment_folder,
)
from vpn_node_builder.core.workspace import deployment_name as derive_deployment_name
from vpn_node_builder.ui import print_cli_error

console = Console()

# Maximum time to wait for the node, for all files of one command.
DOWNLOAD_WAIT_SECONDS = 600
RETRY_SECONDS = 5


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
                console.print(
                    f"Waiting for VPN node to become available ({reason})...",
                    markup=False,
                )
                last_reason = reason
            time.sleep(RETRY_SECONDS)
    # Write only a complete download. Keep the old file if the download fails.
    dest.write_bytes(content)


def download_vpn_config(
    node_type: str = typer.Argument(
        PLACEHOLDER_NODE_TYPE,
        help="Node type / recipe family (lists available types if omitted)",
    ),
    cloud: str = typer.Argument(
        PLACEHOLDER_CLOUD,
        help="Cloud target (lists targets if omitted)",
    ),
    region: str | None = typer.Option(
        None,
        "-r",
        "--region",
        help="The region of the server from which the configuration should be downloaded",
    ),
    user: str = typer.Option(
        "",
        "-u",
        "--user",
        help="The name of the VPN user whose client configuration should be downloaded",
    ),
    password: str = typer.Option(
        "",
        "-p",
        "--password",
        help="The password of the VPN user",
    ),
    debug: bool = typer.Option(
        False,
        "-d",
        "--debug",
        help="Enable trace output",
    ),
) -> None:
    """Download the VPN client configuration from a bastion node in a given region."""
    region = resolve_option(region, None)
    user = resolve_option(user, "")
    password = resolve_option(password, "")
    debug = resolve_option(debug, False)
    set_debug(debug)
    try:
        # Resolve NODE_TYPE/CLOUD first (bash lists options before -u/-p checks).
        ctx = prepare_command_context()
        validated, run_dir = resolve_deployment(
            ctx,
            node_type=node_type,
            cloud=cloud,
            region=region,
            command="download_vpn_config",
        )
        if not user or not password:
            raise VpnNodeBuilderError(
                "The user name and password of the VPN user cannot be empty."
            )
        require_run_dir(run_dir)
        output_path = run_dir / "output.json"
        if not output_path.is_file():
            raise VpnNodeBuilderError("output.json not found for this deployment.")

        data = json.loads(output_path.read_text(encoding="utf-8"))
        vpn_type = str((data.get("cb_vpn_type") or {}).get("value") or "")
        if not vpn_type or vpn_type == "null":
            raise VpnNodeBuilderError("Node does not provide a VPN service.")
        if vpn_type == "wireguard":
            console.print(
                "\n[yellow]The Space node is configured with a wireguard VPN which "
                "can be configured only via the MyCS node service API.[/yellow]"
            )
            return

        node_name = str((data.get("cb_vpc_name") or {}).get("value") or "node")
        masking = str((data.get("cb_vpn_masking_available") or {}).get("value") or "")
        first = (data.get("cb_managed_instances", {}).get("value") or [{}])[0]
        bastion_fqdn = str(first.get("fqdn") or "")
        bastion_port = str(first.get("api_port") or "443")
        dns_configured = str((data.get("cb_dns_configured") or {}).get("value") or "")
        if dns_configured == "true":
            host = bastion_fqdn
        else:
            host = str(first.get("public_ip") or "")
        if bastion_port and bastion_port not in {"443", "null", ""}:
            host = f"{host}:{bastion_port}"

        skip_ssl = (
            not ctx.environ.get("TF_VAR_certify_bastion")
            or ctx.environ.get("TF_VAR_certify_bastion") == "false"
        )
        console.print(
            f'\n[green]Downloading VPN configs from '
            f'"https://{host}/static/~{user}/"...[/green]'
        )

        deadline = time.monotonic() + DOWNLOAD_WAIT_SECONDS

        # Only an OpenVPN node makes the client_tunnel script.
        if vpn_type == "openvpn" and masking.lower() in {"yes", "true"}:
            tunnel = run_dir / "client_tunnel"
            _download(
                f"https://{host}/static/~{user}/client_tunnel",
                tunnel,
                user=user,
                password=password,
                skip_ssl=skip_ssl,
                deadline=deadline,
            )
            tunnel.chmod(0o755)

        # configs live next to the project working dir
        configs_dir = validated.workspace.working_dir / "configs" / node_name
        configs_dir.mkdir(parents=True, exist_ok=True)
        deployment_name = derive_deployment_name(
            deployment_folder(validated.workspace, ctx.environ), cloud, region
        )
        os_type = platform.system()

        if os_type == "Darwin":
            if vpn_type == "openvpn":
                file_name = f"{deployment_name}.ovpn"
            elif vpn_type == "ipsec":
                file_name = f"{deployment_name}.mobileconfig"
            else:
                raise VpnNodeBuilderError(f"Unknown VPN type '{vpn_type}'.")
            dest = configs_dir / file_name
            _download(
                f"https://{host}/static/~{user}/{file_name}",
                dest,
                user=user,
                password=password,
                skip_ssl=skip_ssl,
                deadline=deadline,
            )
            subprocess.run(["open", str(dest)], check=False)
        elif os_type == "Linux":
            if vpn_type == "openvpn":
                zipped = configs_dir / "openvpn-config.tunnelblick.zip"
                _download(
                    f"https://{host}/static/~{user}/openvpn-config.tunnelblick.zip",
                    zipped,
                    user=user,
                    password=password,
                    skip_ssl=skip_ssl,
                    deadline=deadline,
                )
                for tblk in configs_dir.glob("*.tblk"):
                    if tblk.is_dir():
                        import shutil

                        shutil.rmtree(tblk)
                subprocess.run(
                    ["unzip", "-q", "-o", str(zipped), "-d", str(configs_dir)],
                    check=False,
                )
                zipped.unlink(missing_ok=True)
                ovpn = configs_dir / f"{deployment_name}.ovpn"
                _download(
                    f"https://{host}/static/~{user}/{deployment_name}.ovpn",
                    ovpn,
                    user=user,
                    password=password,
                    skip_ssl=skip_ssl,
                    deadline=deadline,
                )
            elif vpn_type == "ipsec":
                mobile = configs_dir / f"{deployment_name}.mobileconfig"
                _download(
                    f"https://{host}/static/~{user}/{deployment_name}.mobileconfig",
                    mobile,
                    user=user,
                    password=password,
                    skip_ssl=skip_ssl,
                    deadline=deadline,
                )
                p12 = configs_dir / f"{user}.p12"
                _download(
                    f"https://{host}/static/~{user}/{user}.p12",
                    p12,
                    user=user,
                    password=password,
                    skip_ssl=skip_ssl,
                    deadline=deadline,
                )
            else:
                raise VpnNodeBuilderError(f"Unknown VPN type '{vpn_type}'.")
            console.print(
                f'\n[green]VPN client config files downloaded to '
                f'"configs/{node_name}/":[/green]\n'
            )
            for path in sorted(configs_dir.iterdir()):
                console.print(f'- "{path.name}"')
            if vpn_type == "openvpn":
                console.print(
                    "\nImport it to your OpenVPN or Tunnelblick client and login using:\n"
                )
                console.print(f"  user: {user}")
                console.print(f"  password: {password}\n")
            else:
                console.print(
                    f'\nImport the "{user}.p12" / mobileconfig profile as appropriate '
                    "for your client.\n"
                )
        else:
            raise VpnNodeBuilderError(
                "Unable to determine OS type for VPN download. "
                f"Download manually from https://{host}/static/~{user}"
            )
    except VpnNodeBuilderError as exc:
        print_cli_error(exc)
        raise typer.Exit(code=1) from exc
