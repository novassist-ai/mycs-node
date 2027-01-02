"""Copy a text to the clipboard of the computer without the help of the terminal."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

# The macOS and Windows launchers set this variable when vpnb runs in Docker. The launcher
# copies the text in the file, and then deletes the file.
CLIPBOARD_REQUEST_ENV = "VPNB_CLIPBOARD_REQUEST"


def can_copy() -> bool:
    return bool(os.environ.get(CLIPBOARD_REQUEST_ENV)) or _has_pbcopy()


def copy(text: str, *, timeout: float = 5) -> bool:
    """Copy ``text``. Return True only when it is in the clipboard."""
    try:
        request = os.environ.get(CLIPBOARD_REQUEST_ENV)
        if request:
            return _ask_launcher(Path(request), text, timeout)
        return (
            _has_pbcopy()
            and subprocess.run(
                ["pbcopy"],
                input=text.encode(),
                env={**os.environ, "LC_CTYPE": "UTF-8"},
                timeout=timeout,
                check=False,
            ).returncode
            == 0
        )
    except (OSError, subprocess.SubprocessError):
        return False


def _has_pbcopy() -> bool:
    # In an SSH session, pbcopy changes the clipboard of the wrong computer.
    return (
        sys.platform == "darwin"
        and "SSH_CONNECTION" not in os.environ
        and shutil.which("pbcopy") is not None
    )


def _ask_launcher(request: Path, text: str, timeout: float) -> bool:
    # The launcher must not read a file that is not complete.
    part = request.with_name(f"{request.name}.part")
    part.unlink(missing_ok=True)
    try:
        descriptor = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as file:
            file.write(text.encode())
        part.replace(request)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not request.exists():
                return True
            time.sleep(0.1)
        return False
    finally:
        # The text can be a password. Do not leave it in a file.
        part.unlink(missing_ok=True)
        request.unlink(missing_ok=True)
