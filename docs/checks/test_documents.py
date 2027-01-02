"""Checks of the documents: navigation, links and simple writing rules.

Run them from the repository root:

    venv/bin/python -m pytest docs/checks
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from navigation import (
    DOCUMENTS,
    REPOSITORY,
    START_PAGE,
    read_headings,
    text_lines,
    with_navigation,
)

_LINK = re.compile(r"\]\(<?([^)>\s]+)>?\)")
_HTML_LINK = re.compile(r"""(?:href|src)=["']([^"']+)["']""")
_CODE = re.compile(r"`[^`]*`")
_MERMAID_TYPES = ("flowchart", "sequenceDiagram", "stateDiagram-v2", "classDiagram")
# Only rules that a program can test without mistakes. AGENTS.md has all the rules.
_WRITING_RULES = {
    "a contraction": re.compile(
        r"\b(?:\w+n['\u2019]t|(?:it|that|there|let)['\u2019]s|(?:you|we|they)['\u2019](?:ll|re|ve))\b",
        re.IGNORECASE,
    ),
    "a Latin abbreviation": re.compile(r"\b(?:e\.g\.|i\.e\.|etc\.)", re.IGNORECASE),
    "a semicolon": re.compile(r";"),
}


def _markdown_files() -> list[Path]:
    """Return the Markdown files that are in git or that git does not ignore."""
    names = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "*.md"],
        cwd=REPOSITORY,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split("\0")
    return sorted(
        {REPOSITORY / name for name in names if name and (REPOSITORY / name).is_file()}
    )


FILES = _markdown_files()
PAGES = [path for path in FILES if DOCUMENTS in path.parents]


def _name(path: Path) -> str:
    return path.relative_to(REPOSITORY).as_posix()


def _links(path: Path) -> list[tuple[int, str]]:
    """Return the links to files and headings of this repository."""
    return [
        (index + 1, target)
        for index, line in text_lines(path.read_text(encoding="utf-8").splitlines())
        for pattern in (_LINK, _HTML_LINK)
        for target in pattern.findall(_CODE.sub("", line))
        if not re.match(r"[a-z]+:", target)
    ]


def _target(path: Path, link: str) -> tuple[Path, str]:
    file, _, anchor = unquote(link).partition("#")
    return (path.parent / file).resolve() if file else path, anchor


@pytest.mark.parametrize("path", FILES, ids=_name)
def test_links(path: Path) -> None:
    problems = []
    for line, link in _links(path):
        file, anchor = _target(path, link)
        if not file.exists():
            problems.append(f"line {line}: {link}: the file does not exist")
        elif anchor and file.suffix == ".md":
            anchors = {
                h.anchor for h in read_headings(file.read_text(encoding="utf-8"))
            }
            if anchor not in anchors:
                problems.append(f"line {line}: {link}: the heading does not exist")
    assert not problems


@pytest.mark.parametrize("page", PAGES, ids=_name)
def test_navigation_is_current(page: Path) -> None:
    assert page.read_text(encoding="utf-8") == with_navigation(page), (
        "Run: venv/bin/python docs/checks/navigation.py"
    )


def test_each_folder_has_a_start_page_that_lists_its_pages() -> None:
    for folder in {page.parent for page in PAGES}:
        start = folder / "README.md"
        assert start.is_file(), f"{_name(folder)} has no README.md"
        linked = {_target(start, link)[0] for _, link in _links(start)}
        missing = {page for page in folder.glob("*.md") if page != start} - linked
        assert not missing, (
            f"{_name(start)} does not link to {sorted(map(_name, missing))}"
        )


def test_each_page_has_a_path_from_the_start_page() -> None:
    found: set[Path] = set()
    waiting = [START_PAGE]
    while waiting:
        page = waiting.pop()
        if page in found or page not in PAGES:
            continue
        found.add(page)
        waiting += [_target(page, link)[0] for _, link in _links(page)]
    assert set(PAGES) == found


@pytest.mark.parametrize("page", PAGES, ids=_name)
def test_code_blocks_are_closed_and_diagrams_have_a_type(page: Path) -> None:
    lines = page.read_text(encoding="utf-8").splitlines()
    fences = [line for line in lines if re.match(r"^\s*```", line)]
    assert len(fences) % 2 == 0
    for index, line in enumerate(lines):
        if line.strip() == "```mermaid":
            assert lines[index + 1].split()[0] in _MERMAID_TYPES, f"line {index + 2}"
            end = lines.index("```", index)
            # Mermaid reads a semicolon as the end of a line. Then the diagram does not show.
            assert ";" not in "".join(lines[index:end]), (
                f"line {index + 1}: a semicolon"
            )


@pytest.mark.parametrize("page", PAGES, ids=_name)
def test_writing(page: Path) -> None:
    problems = []
    for index, line in text_lines(page.read_text(encoding="utf-8").splitlines()):
        text = _CODE.sub("", re.sub(r'"[^"]*"|Let\'s Encrypt', "", line))
        problems += [
            f"line {index + 1}: {name}"
            for name, rule in _WRITING_RULES.items()
            if rule.search(text)
        ]
    assert not problems
