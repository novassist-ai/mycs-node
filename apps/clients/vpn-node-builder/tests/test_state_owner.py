"""Two projects with the same name must not change the nodes of each other."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.fake_tools import make_project
from vpn_node_builder.cli import app

COOKBOOK = Path(__file__).resolve().parents[4] / "cloud" / "cookbook"
STATE = '{"resources": [{"mode": "%s", "type": "aws_instance"}]}'


@pytest.fixture
def same_name_project(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    """A project with no nodes, and a state with a node from a different project."""
    project, environ = make_project(tmp_path, COOKBOOK, node=False)
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(project)
    (tmp_path / "home" / "terraform.tfstate").write_text(STATE % "managed")
    return tmp_path / "home", project / ".workspace" / "run" / "sandbox" / "aws" / "us-east-1"


def _vpnb(*args: str):
    return CliRunner().invoke(app, [*args, "sandbox", "aws", "-r", "us-east-1"])


@pytest.mark.parametrize("options", [(), ("-s",)])
def test_deploy_stops_if_a_different_project_has_the_node(same_name_project, options) -> None:
    home, run_dir = same_name_project
    result = _vpnb("deploy-node", *options)
    assert result.exit_code == 1
    assert "this project did not deploy it" in " ".join(result.output.split())
    calls = (home / "calls").read_text()
    assert "terraform plan" not in calls and "terraform apply" not in calls
    # destroy-all must not find the node in this project.
    assert not (run_dir / ".terraform").exists()


def test_destroy_stops_if_a_different_project_has_the_node(same_name_project) -> None:
    home, run_dir = same_name_project
    (run_dir / ".terraform").mkdir(parents=True)
    assert _vpnb("destroy-node").exit_code == 1
    assert "terraform destroy" not in (home / "calls").read_text()


def test_deploy_can_use_an_existing_state(same_name_project) -> None:
    home, _ = same_name_project
    assert _vpnb("deploy-node", "--use-existing-state").exit_code == 0
    # Now the node belongs to this project, and the option is not necessary.
    assert _vpnb("deploy-node").exit_code == 0
    assert (home / "calls").read_text().count("terraform apply") == 2


@pytest.mark.parametrize("state", ["", '{"resources": []}', STATE % "data"])
def test_deploy_continues_if_the_state_has_no_node(same_name_project, state: str) -> None:
    home, _ = same_name_project
    (home / "terraform.tfstate").write_text(state)
    assert _vpnb("deploy-node").exit_code == 0
