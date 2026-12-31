#!/usr/bin/env python3
"""Apply the versions in ``cloud/cookbook/versions.json`` to the recipes.

Terraform does not permit variables in version limits. Thus, this script writes
``versions_override.tf.json`` in each recipe. Terraform merges this file with the
configuration of the recipe. Each file contains only the providers that the
recipe and its modules use.

Usage:
  apply_terraform_versions.py COOKBOOK_DIR [NAME=VERSION ...]

``NAME`` is ``terraform`` or a provider name. It replaces the version in
``versions.json`` for this run. The script prints the Terraform version.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

OVERRIDE_FILE = "versions_override.tf.json"

_TYPE_RE = re.compile(r'^\s*(?:resource|data)\s+"([a-z0-9]+)_', re.MULTILINE)
_PROVIDER_RE = re.compile(r'^\s*provider\s+"([a-z0-9]+)"', re.MULTILINE)
_REQUIRED_RE = re.compile(r'^\s*([a-z0-9]+)\s*=\s*\{\s*source\s*=\s*"', re.MULTILINE)
_MODULE_RE = re.compile(r'^\s*source\s*=\s*"(\.{1,2}/[^"]+)"', re.MULTILINE)


def load_versions(cookbook: Path, overrides: list[str]) -> dict:
    """Read ``versions.json`` and apply the ``NAME=VERSION`` arguments."""
    versions = json.loads((cookbook / "versions.json").read_text(encoding="utf-8"))
    for item in overrides:
        name, _, version = item.partition("=")
        if not version:
            raise ValueError(f"'{item}' is not correct. Use NAME=VERSION.")
        if name == "terraform":
            versions["terraform"] = version
        elif name in versions["providers"]:
            versions["providers"][name]["version"] = version
        else:
            raise ValueError(f"'{name}' is not in versions.json.")
    return versions


def used_providers(directory: Path, seen: set[Path] | None = None) -> set[str]:
    """Find the providers that a configuration and its local modules use."""
    seen = set() if seen is None else seen
    directory = directory.resolve()
    if directory in seen:
        return set()
    seen.add(directory)
    found: set[str] = set()
    for tf in directory.glob("*.tf"):
        text = tf.read_text(encoding="utf-8")
        for pattern in (_TYPE_RE, _PROVIDER_RE, _REQUIRED_RE):
            found.update(pattern.findall(text))
        for source in _MODULE_RE.findall(text):
            found |= used_providers(directory / source, seen)
    # The "terraform" provider is a part of Terraform.
    return found - {"terraform"}


def apply_versions(cookbook: Path, versions: dict) -> None:
    """Write the override file in each recipe."""
    for recipe in sorted((cookbook / "recipes").glob("*/*/")):
        used = used_providers(recipe)
        missing = used - versions["providers"].keys()
        if missing:
            raise ValueError(
                f"{recipe} uses providers that are not in versions.json: "
                f"{', '.join(sorted(missing))}."
            )
        config = {
            "terraform": {
                "required_version": versions["terraform"],
                "required_providers": {n: versions["providers"][n] for n in sorted(used)},
            }
        }
        (recipe / OVERRIDE_FILE).write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    cookbook = Path(argv[0])
    try:
        versions = load_versions(cookbook, argv[1:])
        apply_versions(cookbook, versions)
    except (OSError, ValueError) as exc:
        print(f"ERROR! {exc}", file=sys.stderr)
        return 1
    print(versions["terraform"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
