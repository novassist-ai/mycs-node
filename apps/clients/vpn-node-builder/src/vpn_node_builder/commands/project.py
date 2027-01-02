"""``init``, ``doctor`` and ``show-regions``."""

from __future__ import annotations

import typer

from vpn_node_builder.commands._common import run_operation
from vpn_node_builder.core.output import emit
from vpn_node_builder.operations import doctor as doctor_operation
from vpn_node_builder.operations import init as init_operation
from vpn_node_builder.operations import regions


def init() -> None:
    """Initialize the current folder with control files for deployment scripts."""
    with run_operation():
        init_operation.init()


def doctor() -> None:
    """Show resolved paths, cookbook/template health, and soft cloud checks."""
    doctor_operation.doctor()


def show_regions(
    cloud: str = typer.Argument(
        "help",
        help='Cloud to list regions for: "aws", "azure", or "google"',
    ),
) -> None:
    """Show regions that can be targeted for the supported public clouds."""
    if cloud == "help":
        emit(
            "\nUSAGE: vpnb show-regions <CLOUD>\n\n"
            "  Shows regions that can be targeted for each supported cloud.\n"
            '  Available public clouds: "aws", "azure", and "google".\n'
        )
        return
    with run_operation():
        regions.show_regions(cloud)
