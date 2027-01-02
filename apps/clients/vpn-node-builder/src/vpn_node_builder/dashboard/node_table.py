"""The table of the deployed nodes."""

from __future__ import annotations

from collections.abc import Sequence

from rich.text import Text
from textual.widgets import DataTable

from vpn_node_builder.cloud.nodes import NodeRecord
from vpn_node_builder.operations.nodes import target_of
from vpn_node_builder.operations.target import NodeTarget

_STATE_STYLES = {"running": "green", "stopped": "yellow", "incomplete": "yellow"}
_PROBLEM_STYLE = "red"


class NodeTable(DataTable[str | Text]):
    """One row for each node. The subtitle shows progress and problems."""

    def __init__(self, *, id: str) -> None:
        super().__init__(id=id, cursor_type="row")
        self.border_title = "Nodes deployed to the cloud"
        self.records: dict[NodeTarget, NodeRecord] = {}
        self.router_node: NodeTarget | None = None  # The router is connected to this node.

    def on_mount(self) -> None:
        self.add_columns("Node", "Cloud", "Region", "Address", "Status", "Version")

    @property
    def selected(self) -> NodeTarget | None:
        targets = list(self.records)
        return targets[self.cursor_row] if 0 <= self.cursor_row < len(targets) else None

    def show(self, found: Sequence[NodeRecord]) -> None:
        """Replace the rows. Keep the selection if the node is still there."""
        selected = self.selected
        self.records = {target_of(node): node for node in found}
        self.clear()
        for node in found:
            problem = node.error or node.state == "unknown"
            style = _PROBLEM_STYLE if problem else _STATE_STYLES.get(node.state, "")
            status = Text(node.status, style=style)
            if target_of(node) == self.router_node:
                status.append(", router", style="cyan")
            cells = (node.node_type, node.cloud, node.region, node.address, status, node.version)
            self.add_row(*(cell if isinstance(cell, Text) else Text(cell or "-") for cell in cells))
        if selected in self.records:
            self.move_cursor(row=list(self.records).index(selected))
