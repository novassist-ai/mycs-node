"""Arguments and error output that the commands share."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import typer

from vpn_node_builder.core.debug import set_debug
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.workspace import PLACEHOLDER_CLOUD, PLACEHOLDER_NODE_TYPE
from vpn_node_builder.ui import print_cli_error

NODE_TYPE = typer.Argument(
    PLACEHOLDER_NODE_TYPE,
    help="Node type / recipe family (lists available types if omitted)",
)
CLOUD = typer.Argument(
    PLACEHOLDER_CLOUD,
    help="Cloud target (aws | azure | google | …); lists targets if omitted",
)
REGION = typer.Option(None, "-r", "--region", help="The region where the node is deployed")
DEBUG = typer.Option(False, "-d", "--debug", help="Enable trace output")


@contextmanager
def run_operation(*, debug: bool = False) -> Iterator[None]:
    """Show an operation error as a message, and exit with code 1."""
    set_debug(debug)
    try:
        yield
    except VpnNodeBuilderError as exc:
        print_cli_error(exc)
        raise typer.Exit(code=1) from exc
