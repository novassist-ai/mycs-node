"""The list of the actions for the selected node and for the workspace."""

from __future__ import annotations

from rich.text import Text
from textual.events import MouseMove
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from vpn_node_builder.cloud.nodes import NodeRecord
from vpn_node_builder.dashboard.actions import (
    WORKSPACE_ACTIONS,
    node_actions,
    unavailable_reason,
)
from vpn_node_builder.operations.nodes import target_of


class ActionList(OptionList):
    """The ID of each option is the ID of its action.

    Each action has one line. An action that is not possible is gray, and a
    tooltip tells why.
    """

    def __init__(self, *, id: str) -> None:
        super().__init__(id=id)
        self.border_title = "Actions"
        self._reasons: dict[int, str] = {}  # The line number, and why it is gray.

    def show(self, node: NodeRecord | None) -> None:
        """Show the actions. Keep the selected action if it is still possible."""
        options: list[Option] = []
        self._reasons.clear()
        if node:
            options.append(_heading(target_of(node).label))
            for action in node_actions(node):
                reason = unavailable_reason(action, node)
                name = action.label
                if action.id == "deploy" and not node.deployed:
                    name = "Deploy again"
                if reason:
                    self._reasons[len(options)] = f"Not possible: {reason}."
                options.append(Option(f"  {name}", id=action.id, disabled=bool(reason)))
        options.append(_heading("Workspace"))
        options += [Option(f"  {action.label}", id=action.id) for action in WORKSPACE_ACTIONS]

        old = self.highlighted_option
        self.set_options(options)
        for index, option in enumerate(options):
            if old and option.id == old.id and not option.disabled:
                self.highlighted = index

    def on_mouse_move(self, event: MouseMove) -> None:
        self.tooltip = self._reasons.get(event.style.meta.get("option", -1))


def _heading(text: str) -> Option:
    return Option(Text(text, style="bold"), disabled=True)
