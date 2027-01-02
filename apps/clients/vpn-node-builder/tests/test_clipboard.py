from __future__ import annotations

import threading
import time
from pathlib import Path

from vpn_node_builder.core import clipboard


def test_the_launcher_gets_the_complete_text(tmp_path: Path, monkeypatch) -> None:
    request = tmp_path / "clipboard"
    monkeypatch.setenv(clipboard.CLIPBOARD_REQUEST_ENV, str(request))
    seen: list[tuple[str, int]] = []

    def launcher() -> None:
        while not request.exists():
            time.sleep(0.01)
        seen.append((request.read_text(encoding="utf-8"), request.stat().st_mode & 0o777))
        request.unlink()

    thread = threading.Thread(target=launcher, daemon=True)
    thread.start()
    assert clipboard.can_copy()
    assert clipboard.copy("s3cret é")
    thread.join(5)
    assert seen == [("s3cret é", 0o600)]


def test_no_password_stays_in_a_file_without_a_launcher(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(clipboard.CLIPBOARD_REQUEST_ENV, str(tmp_path / "clipboard"))
    assert not clipboard.copy("s3cret", timeout=0.2)
    assert list(tmp_path.iterdir()) == []
    monkeypatch.setenv(clipboard.CLIPBOARD_REQUEST_ENV, str(tmp_path / "missing" / "clipboard"))
    assert not clipboard.copy("s3cret", timeout=0.2)
