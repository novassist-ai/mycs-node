"""The commands for the router of the project."""

from __future__ import annotations

import os

import typer

from vpn_node_builder.commands._common import CLOUD, DEBUG, NODE_TYPE, REGION, run_operation
from vpn_node_builder.core.output import emit
from vpn_node_builder.operations import router
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.router.config import DEFAULT_LAN, DEFAULT_SSH_PORT, RouterSettings

# For scripts. The password is not an option, because other users can see the options.
PASSWORD_ENV = "VPNB_ROUTER_PASSWORD"


def setup_router(
    address: str = typer.Argument(..., help="The address of the OpenWrt router in the LAN"),
    port: int = typer.Option(DEFAULT_SSH_PORT, "--port", help="The SSH port of the router"),
    lan: str = typer.Option(DEFAULT_LAN, "--lan", help="The OpenWrt network that uses the VPN"),
    restart: bool = typer.Option(
        False, "--restart", help="Restart the router if the installation needs it"
    ),
    yes: bool = typer.Option(
        False, "-y", "--yes", help="Accept the host key of the router without a question"
    ),
    debug: bool = DEBUG,
) -> None:
    """Prepare an OpenWrt router for the IPsec nodes of this project."""
    with run_operation(debug=debug):
        settings = RouterSettings(address, port, lan)
        key, is_new = router.check_host_key(settings)
        if is_new and not yes:
            emit(f"Host key: {key.fingerprint}", markup=False)
            typer.confirm("Is this the key of your router?", abort=True)
        password = os.environ.get(PASSWORD_ENV)
        if password is None:
            password = typer.prompt(
                "Root password (empty if the router has none, or has the key of this project)",
                default="",
                hide_input=True,
                show_default=False,
            )
        status = router.setup(settings, key, password)
        if status.state == router.RESTART:
            if not restart:
                typer.confirm("The router must restart. Restart it now?", abort=True)
            router.restart()


def show_router(debug: bool = DEBUG) -> None:
    """Show the status of the router."""
    with run_operation(debug=debug):
        router.show_status()


def configure_router(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = REGION,
    user: str = typer.Option("", "-u", "--user", help="The name of the VPN user"),
    password: str = typer.Option(
        "",
        "-p",
        "--password",
        help="The password of the VPN user. The default is the password in build-vars.sh",
    ),
    debug: bool = DEBUG,
) -> None:
    """Install the VPN of an IPsec node on the router."""
    with run_operation(debug=debug):
        router.configure(NodeTarget(node_type, cloud, region), user=user, password=password)


def connect_router(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = REGION,
    debug: bool = DEBUG,
) -> None:
    """Connect the router to a node, and disconnect it from the previous node."""
    with run_operation(debug=debug):
        router.connect(NodeTarget(node_type, cloud, region))


def disconnect_router(debug: bool = DEBUG) -> None:
    """Send the LAN traffic of the router to the normal internet connection."""
    with run_operation(debug=debug):
        router.disconnect()


def remove_router(
    force: bool = typer.Option(
        False, "--force", help="Also forget a router that does not answer"
    ),
    debug: bool = DEBUG,
) -> None:
    """Remove the settings of vpnb from the router, and forget the router."""
    with run_operation(debug=debug):
        router.remove(force=force)
