"""``show-nodes``, and the commands that use a node."""

from __future__ import annotations

import os
import sys

import typer

from vpn_node_builder.commands._common import CLOUD, DEBUG, NODE_TYPE, REGION, run_operation
from vpn_node_builder.core.output import emit
from vpn_node_builder.core.process import run_interactive
from vpn_node_builder.core.vpn_type import TUNNEL_TYPES
from vpn_node_builder.operations import nodes
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.operations.tunnel import prepare_tunnel
from vpn_node_builder.operations.vpn_config import download_vpn_config as download
from vpn_node_builder.ui import print_nodes_table


def has_terminal() -> bool:
    """True when a person can use the dashboard."""
    return sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb"


def open_dashboard() -> None:
    """Show the dashboard until the user quits."""
    # Textual is necessary only here. Without this, each command starts slower.
    from vpn_node_builder.dashboard import run_dashboard

    run_dashboard()


def show_nodes() -> None:
    """Show all deployed nodes and their status. In a terminal, open the dashboard."""
    if has_terminal():
        open_dashboard()
        return
    with run_operation():
        found = nodes.nodes_with_status()
        emit("\n[green bold]Nodes deployed to the cloud[/green bold]")
        emit("[green]===========================[/green]\n")
        if found:
            print_nodes_table(found)
        else:
            emit("[green]No nodes have been deployed.[/green]")


def start_node(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = REGION,
    debug: bool = DEBUG,
) -> None:
    """Start a node that is off, and update its address."""
    with run_operation(debug=debug):
        nodes.start(NodeTarget(node_type, cloud, region))


def stop_node(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = REGION,
    debug: bool = DEBUG,
) -> None:
    """Stop a node that is on. This keeps the node and its data."""
    with run_operation(debug=debug):
        nodes.stop(NodeTarget(node_type, cloud, region))


def ssh_node(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = REGION,
    debug: bool = DEBUG,
) -> None:
    """Connect to a node with SSH."""
    with run_operation(debug=debug):
        command = nodes.ssh_command(NodeTarget(node_type, cloud, region))
        raise typer.Exit(code=run_interactive(command))


def download_vpn_config(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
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
    password: str = typer.Option("", "-p", "--password", help="The password of the VPN user"),
    debug: bool = DEBUG,
) -> None:
    """Download the VPN client configuration from a bastion node in a given region."""
    with run_operation(debug=debug):
        download(NodeTarget(node_type, cloud, region), user=user, password=password)


def start_tunnel(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = REGION,
    tunnel_type: str | None = typer.Option(
        None,
        "-t",
        "--type",
        help=f"Tunnel type: {' | '.join(TUNNEL_TYPES)}",
    ),
    debug: bool = DEBUG,
) -> None:
    """Start tunnel services that obfuscate VPN traffic to a bastion node.

    Available for OpenVPN nodes (``ovpn``) with traffic masking.
    """
    with run_operation(debug=debug):
        command = prepare_tunnel(NodeTarget(node_type, cloud, region), tunnel_type)
        run_interactive(command)
