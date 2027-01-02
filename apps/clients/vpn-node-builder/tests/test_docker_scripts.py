from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest


def test_get_cloud_image_dev() -> None:
    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "get-cloud-image.sh"
    )
    result = subprocess.run(
        ["bash", str(script), "dev"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == "mycs-node-image_dev"


def test_get_cloud_image_usage() -> None:
    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "get-cloud-image.sh"
    )
    result = subprocess.run(
        ["bash", str(script), "nope"],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "Usage:" in result.stderr


def test_windows_launchers_copy_with_the_same_command() -> None:
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    commands = set()
    for name in ("vpnb.ps1", "vpnb-dev.ps1", "vpnb.cmd", "vpnb-dev.cmd"):
        text = (scripts / name).read_text()
        start = text.index("$d = $env:VPNB_CLIPBOARD_DIR")
        commands.add(text[start:].splitlines()[0].removesuffix('"'))
    assert len(commands) == 1
    # These characters have a special meaning in a batch file.
    assert not set('"%!') & set(commands.pop())


PROFILE = "configs/n/proj.mobileconfig"

# Write the request as vpnb does. In the dashboard, the container continues to run.
FAKE_DOCKER = """#!/bin/bash
[[ "$1" == run ]] || exit 0
printf '%s\\n' "$@" > "$FAKE_HOME/args"
for arg in "$@"; do
  case "$arg" in *:/run/vpnb-open) dir="${arg%:/run/vpnb-open}" ;; esac
done
if [[ -n "${dir:-}" ]]; then
  echo "$dir" > "$FAKE_HOME/dir"
  if [[ -n "$FAKE_TEXT" ]]; then
    printf '%s' "$FAKE_TEXT" > "$dir/clipboard"
    for _ in {1..50}; do [[ -f "$dir/clipboard" ]] || exit 3; sleep 0.1; done
    exit 9
  fi
  printf '%s' "$FAKE_REQUEST" > "$dir/request"
  if [[ -n "$FAKE_DASHBOARD" ]]; then
    for _ in {1..50}; do [[ -f "$FAKE_HOME/opened" ]] && break; sleep 0.1; done
    [[ -f "$FAKE_HOME/opened" ]] || exit 9
  fi
fi
exit 3
"""


def _launch(
    tmp_path: Path, system: str, request: str, *, dashboard: bool = False, text: str = ""
) -> Path:
    """Run the launcher on a computer with fake commands. Return its home directory."""
    home, bin_dir, project = (tmp_path / name for name in ("home", "bin", "my project"))
    for path in (home, bin_dir, project / "configs" / "n"):
        path.mkdir(parents=True)
    (project / PROFILE).touch()
    (project / "configs" / "link.mobileconfig").symlink_to(project / PROFILE)
    (tmp_path / "other.mobileconfig").touch()
    fakes = {
        "docker": FAKE_DOCKER,
        "uname": f"#!/bin/sh\necho {system}\n",
        "open": '#!/bin/sh\necho "$@" >> "$FAKE_HOME/opened"\n',
        "pbcopy": '#!/bin/sh\ncat > "$FAKE_HOME/copied"\n',
    }
    for name, code in fakes.items():
        (bin_dir / name).write_text(code)
        (bin_dir / name).chmod(0o755)
    result = subprocess.run(
        ["bash", str(Path(__file__).resolve().parents[1] / "scripts" / "vpnb-docker"), "a b"],
        cwd=project,
        env={
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "FAKE_HOME": str(home),
            "FAKE_REQUEST": request,
            "FAKE_TEXT": text,
            "FAKE_DASHBOARD": "1" if dashboard else "",
        },
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 3, result.stderr  # The launcher returns the code of vpnb.
    assert (home / "args").read_text().splitlines()[-1] == "a b"
    return home


@pytest.mark.parametrize("dashboard", [False, True])
def test_launcher_opens_the_vpn_profile_on_macos(tmp_path: Path, dashboard: bool) -> None:
    home = _launch(tmp_path, "Darwin", PROFILE, dashboard=dashboard)
    assert (home / "opened").read_text() == f"./{PROFILE}\n"
    assert not Path((home / "dir").read_text().strip()).exists()


@pytest.mark.parametrize(
    "request_path",
    [
        "configs/../../other.mobileconfig",
        "/etc/hosts",
        "configs/n/missing.mobileconfig",
        "configs/link.mobileconfig",
        "configs/n/run.command",
    ],
)
def test_launcher_opens_no_other_file(tmp_path: Path, request_path: str) -> None:
    assert not (_launch(tmp_path, "Darwin", request_path) / "opened").exists()


def test_launcher_copies_a_text_on_macos(tmp_path: Path) -> None:
    password = "p@ss 'w\"ord$é"
    home = _launch(tmp_path, "Darwin", "", text=password)
    assert (home / "copied").read_text(encoding="utf-8") == password
    assert not Path((home / "dir").read_text().strip()).exists()
    assert "VPNB_CLIPBOARD_REQUEST=/run/vpnb-open/clipboard" in (home / "args").read_text()


def test_launcher_on_linux_opens_nothing(tmp_path: Path) -> None:
    home = _launch(tmp_path, "Linux", PROFILE)
    assert not (home / "opened").exists()
    assert "VPNB_OPEN_REQUEST" not in (home / "args").read_text()
