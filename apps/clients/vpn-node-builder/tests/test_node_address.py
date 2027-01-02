from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.fake_tools import make_project
from vpn_node_builder.cli import app
from vpn_node_builder.operations.node_address import address_problem

COOKBOOK = Path(__file__).resolve().parents[4] / "cloud" / "cookbook"
STATIC_IP = {"TF_VAR_configure_admin_network": "true"}
ZONE = {"TF_VAR_attach_dns_zone": "true", "TF_VAR_aws_dns_zone": "vpn.example.com"}


@pytest.mark.parametrize(
    ("cloud", "environ", "problem"),
    [
        ("aws", {}, "no static IP address"),
        ("google", {"TF_VAR_configure_admin_network": "false"}, "no static IP address"),
        ("aws", STATIC_IP, ""),
        ("aws", ZONE, ""),
        ("aws", {**STATIC_IP, **ZONE}, ""),
        # The zone must be for the cloud of the node, and it must be a full name.
        ("google", ZONE, "TF_VAR_google_dns_zone is not a correct DNS zone"),
        ("aws", {**ZONE, "TF_VAR_aws_dns_zone": "mycs"}, 'DNS zone: "mycs"'),
        ("aws", {**STATIC_IP, "TF_VAR_attach_dns_zone": "true"}, "TF_VAR_aws_dns_zone is not"),
        # A zone has no effect if it is not attached.
        ("aws", {"TF_VAR_aws_dns_zone": "vpn.example.com"}, "no static IP address"),
        ("azure", {}, ""),
        ("vagrant-vbox", {}, ""),
    ],
)
def test_address_problem(cloud: str, environ: dict[str, str], problem: str) -> None:
    found = address_problem(cloud, environ)
    assert problem in found
    assert bool(problem) == bool(found)


@pytest.mark.parametrize(
    ("deployed", "options", "stops"),
    [
        (False, [], True),
        (False, ["-s"], True),
        (True, [], False),
        (True, ["-u"], False),
        (True, ["-b", "-s"], True),
    ],
)
def test_deploy_without_a_permanent_address(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    deployed: bool,
    options: list[str],
    stops: bool,
) -> None:
    project, environ = make_project(tmp_path, COOKBOOK, node=deployed)
    (project / "build-vars.sh").write_text("export TF_VAR_vpn_type=ipsec\n")
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(project)
    command = ["deploy-node", "sandbox", "aws", "-r", "us-east-1", *options]
    result = CliRunner().invoke(app, command)
    calls = (tmp_path / "home" / "calls").read_text()
    assert (result.exit_code != 0) == stops, result.output
    assert ("terraform" not in calls) == stops
    assert ("TF_VAR_configure_admin_network=true" in result.output) == stops
    assert ("Caution: " in result.output) != stops
