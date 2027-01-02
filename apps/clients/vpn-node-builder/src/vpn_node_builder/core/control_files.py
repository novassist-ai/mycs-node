"""Change values in ``cloud-creds.sh`` and ``build-vars.sh``.

These files are bash scripts that the user can also edit. Thus, a change keeps
all comments and all other lines. vpnb changes only a line that sets one
variable and does nothing else. The user must edit other lines.
"""

from __future__ import annotations

import os
import re
import shlex
import tempfile
from collections.abc import Mapping
from pathlib import Path

from vpn_node_builder.core.environment import source_shell_files
from vpn_node_builder.core.errors import VpnNodeBuilderError

# A value on one line, with no commands: text, 'text', "text", or a mixture.
_VALUE = r"""(?:[^\s'"\\;&|<>()`]|\\.|'[^']*'|"(?:\\.|[^"\\])*")*"""


def write_exports(
    path: Path, values: Mapping[str, str | None], *, sources: tuple[Path, ...] = ()
) -> None:
    """Set variables in the file ``path``. None makes the line of a variable a comment.

    ``sources`` are files that bash reads before ``path``. Bash tests the new
    text first. If a variable does not get its value, the file does not change.
    """
    old = path.read_text(encoding="utf-8")
    new = old
    for name, value in values.items():
        changed = _set_export(new, name, value)
        if changed is None:
            raise _cannot_change([name], path)
        new = changed
    if new == old:
        return
    _test(new, path, values, sources)
    # The file contains passwords. Write to the same file to keep its owner.
    path.chmod(0o600)
    path.write_text(new, encoding="utf-8")


def _set_export(text: str, name: str, value: str | None) -> str | None:
    """Return the new text, or None if a line also does something else."""
    lines = text.removesuffix("\n").split("\n")
    active = _find(lines, rf"\s*(?:export\s+)?{name}=")
    if value is None:
        for index in active:
            if not _match_export(lines[index], name):
                return None
            lines[index] = f"#{lines[index]}"
    else:
        line = f"export {name}={shlex.quote(value) if value else ''}"
        comments = _find(lines, rf"\s*#\s*export\s+{name}=")
        if active:
            old = _match_export(lines[active[-1]], name)  # Bash uses the last value.
            if not old:
                return None
            lines[active[-1]] = f"{old['indent']}{line}{old['comment']}"
        elif comments:
            lines[comments[0]] = line
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def _match_export(line: str, name: str) -> re.Match[str] | None:
    pattern = rf"(?P<indent>\s*)(?:export\s+)?{name}={_VALUE}(?P<comment>\s*|\s+#.*)"
    return re.fullmatch(pattern, line)


def _find(lines: list[str], pattern: str) -> list[int]:
    return [index for index, line in enumerate(lines) if re.match(pattern, line)]


def _test(
    text: str, path: Path, values: Mapping[str, str | None], sources: tuple[Path, ...]
) -> None:
    """Run the new text with bash, and compare the variables."""
    with tempfile.NamedTemporaryFile("w", dir=path.parent, suffix=".sh", encoding="utf-8") as new:
        new.write(text)
        new.flush()
        try:
            # With no value in the environment, a wrong value cannot come from there.
            environ = source_shell_files([*sources, Path(new.name)], environ=_environ(values))
        except VpnNodeBuilderError:
            wrong = list(values)
        else:
            wrong = [name for name, value in values.items() if environ.get(name) != value]
    if wrong:
        raise _cannot_change(wrong, path)


def _cannot_change(names: list[str], path: Path) -> VpnNodeBuilderError:
    return VpnNodeBuilderError(
        f"Could not change {', '.join(names)} in {path.name}. The file did not change. "
        "Edit the file with a text editor."
    )


def _environ(values: Mapping[str, str | None]) -> dict[str, str]:
    """Return the environment without the variables that change."""
    return {name: value for name, value in os.environ.items() if name not in values}
