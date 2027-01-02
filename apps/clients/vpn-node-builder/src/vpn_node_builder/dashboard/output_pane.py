"""The scrollable output pane."""

from __future__ import annotations

from collections import deque
from typing import Any

from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import RichLog

MAX_LINES = 20_000


class OutputPane(RichLog):
    """A log that follows the newest line until the user scrolls up.

    The parent has the border, thus it can show other widgets in the same pane.
    """

    status: reactive[str] = reactive("no operation")

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(wrap=True, max_lines=MAX_LINES, **kwargs)
        self._history: deque[Any] = deque(maxlen=MAX_LINES)

    def on_mount(self) -> None:
        self._show_state()

    def add(self, content: Any) -> None:
        self._history.append(content)
        self._write(content)

    def _write(self, content: Any) -> None:
        # RichLog scrolls some time after a write. That would undo a scroll by the user.
        self.write(content, scroll_end=False)
        self._follow()

    def _follow(self) -> None:
        if self.auto_scroll:
            self.scroll_to(y=self.max_scroll_y, animate=False, immediate=True)

    def start(self, status: str) -> None:
        """Remove the old output and follow the new output."""
        self._history.clear()
        self.clear()
        self.set_auto_scroll(True)
        self.status = status

    def wrap_again(self) -> None:
        """Write all lines again for a new width."""
        self.clear()
        for content in self._history:
            self._write(content)

    def set_auto_scroll(self, enabled: bool) -> None:
        self.auto_scroll = enabled
        self._follow()
        self._show_state()

    def watch_status(self) -> None:
        self._show_state()

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        super().watch_scroll_y(old_value, new_value)
        if new_value > old_value and new_value >= self.max_scroll_y:
            self.auto_scroll = True
        elif new_value < old_value and new_value < self.max_scroll_y:
            self.auto_scroll = False
        self._show_state()

    def on_resize(self) -> None:
        self.call_after_refresh(self._follow)

    def _pause(self) -> None:
        if self.max_scroll_y > 0:
            self.set_auto_scroll(False)

    def action_scroll_up(self) -> None:
        self._pause()
        super().action_scroll_up()

    def action_page_up(self) -> None:
        self._pause()
        super().action_page_up()

    def action_scroll_home(self) -> None:
        self._pause()
        super().action_scroll_home()

    def on_mouse_scroll_up(self) -> None:
        self._pause()

    def _show_state(self) -> None:
        if not isinstance(self.parent, Widget):
            return
        self.parent.border_title = f"Output: {self.status}"
        self.parent.border_subtitle = f"auto-scroll {'on' if self.auto_scroll else 'paused'}"
