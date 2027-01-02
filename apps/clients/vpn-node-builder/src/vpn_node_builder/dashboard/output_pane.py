"""The scrollable output pane."""

from __future__ import annotations

from collections import deque
from typing import Any, Self

from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual.app import App
from textual.events import MouseDown, MouseMove, MouseUp
from textual.geometry import Offset
from textual.reactive import reactive
from textual.selection import Selection
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import RichLog

from vpn_node_builder.core import clipboard

MAX_LINES = 20_000
DRAG_SCROLL_SECONDS = 0.05


def _separators(source: str, rows: list[str]) -> list[str]:
    """Return the text between each row on the screen and the row before it.

    This is a line break, or the spaces at which the pane wrapped a long line.
    """
    separators = []
    position = 0
    for row in rows:
        start = source.find(row, position) if row else -1
        gap = source[position:start] if start > 0 else "\n"
        separators.append("\n" if "\n" in gap else gap)
        position = max(position, start + len(row))
    return separators


class OutputPane(RichLog):
    """A log that follows the newest line until the user scrolls up.

    The user can select text with the mouse, and the pane copies it. Textual can
    select text in other widgets, but not in a ``RichLog``.

    The parent has the border, thus it can show other widgets in the same pane.
    """

    status: reactive[str] = reactive("no operation")

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(wrap=True, max_lines=MAX_LINES, **kwargs)
        self._history: deque[Any] = deque(maxlen=MAX_LINES)
        self._separators: deque[str] = deque()  # One for each row in "lines".
        self._drag_start: Offset | None = None
        self._drag_pointer = Offset()

    def on_mount(self) -> None:
        self._drag_timer = self.set_interval(
            DRAG_SCROLL_SECONDS, self._scroll_while_dragging, pause=True
        )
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

    # --- Selection ---
    #
    # A position in a selection is a column and a row number. The row number does
    # not change when the log removes its oldest rows.

    def write(self, content: Any, *args: Any, **kwargs: Any) -> Self:
        old_end = self._start_line + len(self.lines)
        super().write(content, *args, **kwargs)
        added = self._start_line + len(self.lines) - old_end
        rows = [line.text.rstrip() for line in self.lines[len(self.lines) - added :]]
        source = content.plain if isinstance(content, Text) else str(content)
        self._separators.extend(_separators(source, rows))
        while len(self._separators) > len(self.lines):
            self._separators.popleft()
        return self

    def clear(self) -> Self:
        self.screen.clear_selection()
        self._separators.clear()
        return super().clear()

    def _position(self, pointer: Offset) -> Offset:
        """Return the text position at the pointer, or the nearest one."""
        size = self.scrollable_content_region.size
        x = min(max(pointer.x, 0), size.width) + self.scroll_offset.x
        y = min(max(pointer.y, 0), size.height - 1) + self.scroll_offset.y
        return Offset(x, y + self._start_line)

    def on_mouse_down(self, event: MouseDown) -> None:
        if event.button == 1:
            self._drag_start = self._position(event.offset)
            self._drag_pointer = event.offset
            self.capture_mouse()

    def on_mouse_move(self, event: MouseMove) -> None:
        if self._drag_start is not None and event.offset != self._drag_pointer:
            self._drag_pointer = event.offset
            self._pause()  # New output must not move the text below the pointer.
            self._drag_timer.resume()
            self._select()

    def on_mouse_up(self, event: MouseUp) -> None:
        if self._drag_start is None:
            return
        self._drag_start = None
        self._drag_timer.pause()
        self.release_mouse()
        text = self.screen.get_selected_text()
        if text:
            copy_text(self.app, text)

    def _scroll_while_dragging(self) -> None:
        """Scroll while the user holds the pointer above or below the pane."""
        y = self._drag_pointer.y
        bottom = self.scrollable_content_region.height
        if y < 0 or y >= bottom:
            self.scroll_to(y=self.scroll_y + (-1 if y < 0 else 1), animate=False, immediate=True)
            self._select()

    def _select(self) -> None:
        if self._drag_start is not None:
            end = self._position(self._drag_pointer)
            self.screen.selections = {self: Selection.from_offsets(self._drag_start, end)}

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        """Return the selected text, without the line breaks that the pane added."""
        parts: list[str] = []
        rows = zip(self.lines, self._separators, strict=True)
        for number, (line, separator) in enumerate(rows, self._start_line):
            span = selection.get_span(number)
            if span is not None:
                start, end = span
                text = line.text.rstrip()
                parts += [separator if parts else "", text[start : None if end < 0 else end]]
        return "".join(parts), "\n"

    def render_line(self, y: int) -> Strip:
        strip = super().render_line(y)
        selection = self.text_selection
        row = self.scroll_offset.y + y
        span = selection.get_span(row + self._start_line) if selection else None
        if span is None or row >= len(self.lines):
            return strip
        # Show the same text that get_selection returns, but show an empty row too.
        last = max(len(self.lines[row].text.rstrip()), 1)
        left = self.scroll_offset.x
        start = max(span[0] - left, 0)
        end = (last if span[1] < 0 else min(span[1], last)) - left
        if end <= start:
            return strip
        # Keep the color of the text. The theme gives only a background.
        theme = self.screen.get_component_rich_style("screen--selection")
        style = Style(bgcolor=theme.bgcolor)
        selected = Segment.apply_style(strip.crop(start, end), post_style=style)
        return Strip.join(
            [strip.crop(0, start), Strip(selected), strip.crop(end, strip.cell_length)]
        )

    def _show_state(self) -> None:
        if not isinstance(self.parent, Widget):
            return
        self.parent.border_title = f"Output: {self.status}"
        self.parent.border_subtitle = f"auto-scroll {'on' if self.auto_scroll else 'paused'}"


def copy_text(app: App, text: str) -> None:
    """Copy ``text``, and tell the user if it is in the clipboard."""
    # This needs a terminal that permits it, and the terminal does not tell if it does.
    app.copy_to_clipboard(text)
    if not clipboard.can_copy():
        _show_copy_result(app, copied=False)
        return

    def copy() -> None:
        copied = clipboard.copy(text)
        if app.is_running:
            app.call_from_thread(_show_copy_result, app, copied=copied)

    app.run_worker(copy, thread=True, group="clipboard", exclusive=True)


def _show_copy_result(app: App, *, copied: bool) -> None:
    if copied:
        app.notify("You can paste the text now.", title="Copied")
    else:
        app.notify(
            "If you cannot paste the text, select it while you hold Fn (macOS Terminal), "
            "Option (iTerm2) or Shift (Windows, Linux). Then copy it.",
            title="The terminal must permit the copy",
            severity="warning",
        )
