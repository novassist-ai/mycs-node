#!/usr/bin/env python3
"""Write the navigation of the documents: the parent links and the tables of contents.

Run it from any directory, after you add a page or change a heading:

    venv/bin/python docs/checks/navigation.py

With ``--check``, it changes nothing and exits with 1 if a page is not current.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
DOCUMENTS = REPOSITORY / "docs"
START_PAGE = DOCUMENTS / "README.md"
START_LABEL = "Documents"
CONTENTS = "Table of contents"

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")


@dataclass(frozen=True)
class Heading:
    line: int  # The index of the line in the file.
    level: int
    text: str
    anchor: str


def text_lines(lines: list[str]) -> Iterator[tuple[int, str]]:
    """Return the lines that are not in a code block, with their index."""
    fence = ""
    for index, line in enumerate(lines):
        match = _FENCE.match(line)
        if fence:
            if match and match[1].startswith(fence):
                fence = ""
        elif match:
            fence = match[1]
        else:
            yield index, line


def read_headings(text: str) -> list[Heading]:
    """Return the headings with the anchors that GitHub makes."""
    headings: list[Heading] = []
    used: dict[str, int] = {}
    for index, line in text_lines(text.splitlines()):
        match = _HEADING.match(line)
        if not match:
            continue
        title = _LINK.sub(r"\1", match[2])
        plain = re.sub(r"[`*]", "", title).lower()
        anchor = re.sub(r"[^\w\- ]", "", plain).replace(" ", "-")
        count = used.get(anchor, 0)
        used[anchor] = count + 1
        if count:
            anchor = f"{anchor}-{count}"
        headings.append(Heading(index, len(match[1]), title, anchor))
    return headings


def pages() -> list[Path]:
    return sorted(DOCUMENTS.rglob("*.md"))


def title_of(page: Path) -> str:
    """Return the title without code marks. It is the label of the page in the parent links."""
    headings = read_headings(page.read_text(encoding="utf-8"))
    return headings[0].text.replace("`", "") if headings else page.stem


def parent_links(page: Path) -> str:
    """Return, for example, ``[Documents](../README.md) / [Cloud](README.md) / Recipes``."""
    parts = [
        f"[{START_LABEL}]({'../' * (len(page.relative_to(DOCUMENTS).parts) - 1)}README.md)"
    ]
    folders = [folder for folder in page.parents if DOCUMENTS in folder.parents]
    for folder in reversed(folders):
        start = folder / "README.md"
        if start != page:
            steps = len(page.parent.relative_to(folder).parts)
            parts.append(f"[{title_of(start)}]({'../' * steps}README.md)")
    return " / ".join([*parts, title_of(page)])


def contents(headings: list[Heading]) -> list[str]:
    """Return the table of contents. It has the headings of levels 2 and 3."""
    return [
        f"{'  ' * (heading.level - 2)}- [{heading.text}](#{heading.anchor})"
        for heading in headings
        if heading.level in (2, 3) and heading.text != CONTENTS
    ]


def with_navigation(page: Path) -> str:
    """Return the text of ``page`` with current parent links and table of contents."""
    lines = page.read_text(encoding="utf-8").splitlines()
    headings = read_headings("\n".join(lines))
    if not headings or headings[0].level != 1 or headings[0].line != 0:
        raise ValueError(f"{page}: the first line must be the title.")
    table = ["", *contents(headings), ""]

    found = next((h for h in headings if h.text == CONTENTS), None)
    first = next((h for h in headings[1:] if h.text != CONTENTS), None)
    if first is not None:
        if found is None:
            lines[first.line : first.line] = [f"## {CONTENTS}", *table]
        else:
            following = next(
                (h.line for h in headings if h.line > found.line), len(lines)
            )
            lines[found.line + 1 : following] = table

    if page != START_PAGE:
        links = parent_links(page)
        if len(lines) > 2 and lines[2].startswith(f"[{START_LABEL}]("):
            lines[2] = links
        else:
            lines[1:1] = ["", links]
    return "\n".join(lines).rstrip("\n") + "\n"


def main() -> int:
    check = "--check" in sys.argv[1:]
    changed = []
    for page in pages():
        text = with_navigation(page)
        if text != page.read_text(encoding="utf-8"):
            changed.append(page.relative_to(REPOSITORY).as_posix())
            if not check:
                page.write_text(text, encoding="utf-8")
    for name in changed:
        print(f"{'not current' if check else 'changed'}: {name}")
    return 1 if check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
