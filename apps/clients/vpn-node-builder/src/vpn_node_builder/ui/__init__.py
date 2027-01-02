"""Rich UI helpers."""

from __future__ import annotations

from rich.markup import escape
from rich.table import Table

from vpn_node_builder.cloud.nodes import NodeRecord
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit


def print_cli_error(exc: VpnNodeBuilderError) -> None:
    """Print optional usage banner then the error (bash ``usage::*`` parity)."""
    if exc.usage:
        emit(exc.usage.rstrip(), markup=False)
        emit()
    if exc.soft:
        emit(str(exc), markup=False)
    else:
        emit(f"[red]ERROR![/red] {escape(str(exc))}")


def print_nodes_table(nodes: list[NodeRecord]) -> None:
    table = Table(show_header=True, header_style="bold")
    table.add_column("#", justify="right")
    table.add_column("Node")
    table.add_column("Cloud")
    table.add_column("Region")
    table.add_column("Address")
    table.add_column("Status")
    table.add_column("Version")
    for i, node in enumerate(nodes):
        table.add_row(
            str(i),
            node.node_type[:30],
            node.cloud,
            node.region or "-",
            (node.address or "")[:40],
            node.status,
            node.version or "-",
        )
    emit(table)
