"""Static checks of the Terraform recipes in this repository."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

CLOUD_DIR = Path(__file__).resolve().parents[4] / "cloud"
RECIPES = sorted((CLOUD_DIR / "cookbook" / "recipes").glob("*/*"))

_MODULE_RE = re.compile(r'^module "[^"]+" \{\n(.*?)^\}', re.MULTILINE | re.DOTALL)
_ARG_RE = re.compile(r"^  ([a-z_0-9]+)\s*=", re.MULTILINE)
_VARIABLE_RE = re.compile(r'^variable "?([a-z_0-9]+)"? \{\n(.*?)^\}', re.MULTILINE | re.DOTALL)
_META_ARGS = {"source", "count", "for_each", "providers", "depends_on"}


@pytest.mark.parametrize("recipe", RECIPES, ids=lambda p: f"{p.parent.name}-{p.name}")
def test_recipe_modules(recipe: Path) -> None:
    """Modules must come from the same release, with correct arguments."""
    blocks = [
        block
        for tf in sorted(recipe.glob("*.tf"))
        for block in _MODULE_RE.findall(tf.read_text(encoding="utf-8"))
    ]
    assert blocks
    for block in blocks:
        source = re.search(r'^  source\s*=\s*"([^"]+)"', block, re.MULTILINE)
        assert source and source[1].startswith("../"), "use a relative module source"
        module = (recipe / source[1]).resolve()
        assert module.is_relative_to(CLOUD_DIR / "modules")
        variables = {
            name: body
            for tf in module.glob("*.tf")
            for name, body in _VARIABLE_RE.findall(tf.read_text(encoding="utf-8"))
        }
        assert variables
        args = set(_ARG_RE.findall(block)) - _META_ARGS
        assert args <= variables.keys(), "the module does not have these inputs"
        required = {
            name
            for name, body in variables.items()
            if not re.search(r"^\s*default\s*=", body, re.MULTILINE)
        }
        assert required <= args, "the module must have these inputs"


def test_no_concourse_references() -> None:
    pattern = re.compile("concourse|bootstrap_pipeline", re.IGNORECASE)
    found = [
        str(path.relative_to(CLOUD_DIR))
        for path in CLOUD_DIR.rglob("*.tf")
        if ".terraform" not in path.parts and pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert found == []
