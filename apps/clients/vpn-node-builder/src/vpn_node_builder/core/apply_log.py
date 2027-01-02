"""Read ``apply.log``, which tells how the last deploy or destroy of a node ended."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

APPLY_LOG_FILENAME = "apply.log"

# The maximum number of characters of the error that vpnb shows.
MAX_ERROR = 2000

_COLOR_RE = re.compile(r"\x1b\[[0-9;]*m")
# Terraform draws a box at the left side of each error.
_BOX_RE = re.compile(r"^[╷│╵] ?", re.MULTILINE)


@dataclass(frozen=True)
class ApplyLog:
    """The result of the last ``terraform apply`` or ``terraform destroy``."""

    destroyed: bool = False
    # The error messages of Terraform. This is empty after a success, and also
    # for an operation that continues or that was interrupted.
    error: str = ""


def read_apply_log(run_dir: Path) -> ApplyLog | None:
    """Return the result of the last operation, or None if there was no operation."""
    try:
        log = (run_dir / APPLY_LOG_FILENAME).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if "Destroy complete!" in log:
        return ApplyLog(destroyed=True)
    if "Apply complete!" in log:
        return ApplyLog()
    text = _BOX_RE.sub("", _COLOR_RE.sub("", log))
    start = text.find("Error: ")
    return ApplyLog(error=text[start:].strip()[:MAX_ERROR] if start >= 0 else "")
