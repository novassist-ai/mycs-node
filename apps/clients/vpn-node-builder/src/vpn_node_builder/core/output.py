"""One place for all console output of the operations.

A direct command writes to the terminal. The dashboard owns the full screen, so
it sends the same output to its own pane with :func:`capture_output`. Code that
can run in the dashboard must use these functions instead of ``print``.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from rich.console import Console
from rich.text import Text

Sink = Callable[[Any], None]

_sink: ContextVar[Sink | None] = ContextVar("vpnb_output_sink", default=None)
_console = Console()


@contextmanager
def capture_output(sink: Sink) -> Iterator[None]:
    """Send the output of this thread to ``sink`` as Rich renderables."""
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)


def is_captured() -> bool:
    """True when a different screen owns the terminal."""
    return _sink.get() is not None


def emit(content: Any = "", *, markup: bool = True, soft_wrap: bool = False) -> None:
    """Print a Rich renderable or a string with Rich markup."""
    sink = _sink.get()
    if sink is None:
        _console.print(content, markup=markup, soft_wrap=soft_wrap)
    elif isinstance(content, str):
        sink(Text.from_markup(content) if markup else Text(content))
    else:
        sink(content)


def emit_line(line: str) -> None:
    """Print one line from a subprocess. Keep its ANSI colors."""
    sink = _sink.get()
    if sink is None:
        print(line, flush=True)
    else:
        sink(Text.from_ansi(line))


def emit_trace(line: str) -> None:
    """Print one ``--debug`` line. Direct commands send it to stderr."""
    sink = _sink.get()
    if sink is None:
        print(line, file=sys.stderr, flush=True)
    else:
        sink(Text(line, style="dim"))
