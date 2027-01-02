"""The list of the actions for the selected node and for the workspace."""

from __future__ import annotations

from collections.abc import Callable

from rich.text import Text
from textual.events import MouseMove
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from vpn_node_builder.cloud.nodes import NodeRecord
from vpn_node_builder.dashboard.actions import (
    WORKSPACE_ACTIONS,
    Action,
    node_actions,
)
from vpn_node_builder.operations.nodes import target_of


class ActionList(OptionList):
    """The ID of each option is the ID of its action.

    Each action has one line. An action that is not possible is gray, and a
    tooltip tells why. Some possible actions have a tooltip with a hint.
    """

    def __init__(self, *, id: str) -> None:
        super().__init__(id=id)
        self.border_title = "Actions"
        # The line number, and why it is gray, its hint or the full text of a long line.
        self._tooltips: dict[int, str] = {}

    def show(
        self,
        node: NodeRecord | None,
        reason_of: Callable[[Action], str | None],
        router: str = "",
    ) -> None:
        """Show the actions. Keep the selected action if it is still possible.

        ``reason_of`` tells why an action is not possible, or returns None.
        ``router`` is the address and the status of the router, if there is one.
        """
        options: list[Option] = []
        self._tooltips.clear()

        def add(action: Action, name: str) -> None:
            reason = reason_of(action)
            if reason:
                self._tooltips[len(options)] = f"Not possible: {reason}."
            elif action.hint:
                self._tooltips[len(options)] = action.hint
            options.append(Option(f"  {name}", id=action.id, disabled=bool(reason)))

        if node:
            options.append(_heading(target_of(node).label))
            for action in node_actions(node):
                again = action.id == "deploy" and not node.deployed
                add(action, "Deploy again" if again else action.label)
        options.append(_heading("Workspace"))
        for action in WORKSPACE_ACTIONS:
            if action.id == "router" and router:
                self._tooltips[len(options)] = f"Router {router}"
                add(action, f"Router {router}")
            else:
                add(action, action.label)

        old = self.highlighted_option
        self.set_options(options)
        for index, option in enumerate(options):
            if old and option.id == old.id and not option.disabled:
                self.highlighted = index

    def on_mouse_move(self, event: MouseMove) -> None:
        self.tooltip = self._tooltips.get(event.style.meta.get("option", -1))


def _heading(text: str) -> Option:
    return Option(Text(text, style="bold"), disabled=True)
