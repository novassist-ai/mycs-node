"""Tests of the Terraform and provider versions."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from vpn_node_builder.terraform.lifecycle import has_other_providers

REPO = Path(__file__).resolve().parents[4]
COOKBOOK = REPO / "cloud" / "cookbook"
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "apply_terraform_versions.py"

_spec = importlib.util.spec_from_file_location("apply_terraform_versions", SCRIPT)
versions_script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(versions_script)


def test_each_recipe_provider_has_a_version() -> None:
    providers = versions_script.load_versions(COOKBOOK, [])["providers"]
    for recipe in (COOKBOOK / "recipes").glob("*/*/"):
        used = versions_script.used_providers(recipe)
        assert used
        assert used <= providers.keys(), recipe


def test_used_providers_follows_modules() -> None:
    used = versions_script.used_providers(COOKBOOK / "recipes" / "sandbox" / "aws")
    assert used == {"aws", "cloudinit", "local", "random", "tls"}


def test_versions_have_an_exact_terraform_version() -> None:
    versions = versions_script.load_versions(COOKBOOK, [])
    assert re.fullmatch(r"\d+\.\d+\.\d+", versions["terraform"])


@pytest.fixture
def cookbook(tmp_path: Path) -> Path:
    recipe = tmp_path / "recipes" / "sandbox" / "aws"
    recipe.mkdir(parents=True)
    (recipe / "main.tf").write_text('resource "aws_vpc" "v" {}\n', encoding="utf-8")
    versions = {
        "terraform": "1.5.7",
        "providers": {
            "aws": {"source": "hashicorp/aws", "version": "6.0.0"},
            "tls": {"source": "hashicorp/tls", "version": "4.0.0"},
        },
    }
    (tmp_path / "versions.json").write_text(json.dumps(versions), encoding="utf-8")
    return tmp_path


def test_apply_versions(cookbook: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert versions_script.main([str(cookbook), "aws=6.1.0", "terraform=1.5.6"]) == 0
    assert capsys.readouterr().out == "1.5.6\n"
    override = cookbook / "recipes" / "sandbox" / "aws" / versions_script.OVERRIDE_FILE
    assert json.loads(override.read_text(encoding="utf-8")) == {
        "terraform": {
            "required_version": "1.5.6",
            "required_providers": {"aws": {"source": "hashicorp/aws", "version": "6.1.0"}},
        }
    }


@pytest.mark.parametrize("argument", ["aws", "aws=", "other=1.0.0"])
def test_incorrect_argument(cookbook: Path, argument: str) -> None:
    assert versions_script.main([str(cookbook), argument]) == 1


def test_provider_without_a_version(cookbook: Path) -> None:
    main_tf = cookbook / "recipes" / "sandbox" / "aws" / "main.tf"
    main_tf.write_text('data "google_project" "p" {}\n', encoding="utf-8")
    assert versions_script.main([str(cookbook)]) == 1


def test_has_other_providers(tmp_path: Path) -> None:
    tf_dir = tmp_path / ".terraform"
    assert has_other_providers(tmp_path, tf_dir) is False
    (tmp_path / ".terraform.lock.hcl").write_text(
        'provider "registry.terraform.io/hashicorp/aws" {\n  version     = "6.1.0"\n'
        '  constraints = "6.1.0"\n}\n',
        encoding="utf-8",
    )
    aws = tf_dir / "providers" / "registry.terraform.io" / "hashicorp" / "aws"
    (aws / "6.0.0").mkdir(parents=True)
    assert has_other_providers(tmp_path, tf_dir) is True
    (aws / "6.1.0").mkdir()
    assert has_other_providers(tmp_path, tf_dir) is False
