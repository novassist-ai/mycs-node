from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from rich.text import Text

from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import capture_output, emit, emit_line
from vpn_node_builder.core.process import CommandResult, run_cmd
from vpn_node_builder.operations import nodes
from vpn_node_builder.operations.deploy import DeployRequest
from vpn_node_builder.operations.target import NodeTarget, command_line
from vpn_node_builder.terraform import lifecycle

TARGET = NodeTarget("sandbox", "aws", "us-east-1")


def test_command_line() -> None:
    assert command_line("stop-node", TARGET) == "vpnb stop-node sandbox aws -r us-east-1"
    assert command_line("destroy-all", debug=True) == "vpnb destroy-all -d"
    request = DeployRequest(NodeTarget("sandbox", "docker"), upgrade=True, show=True, dev=True)
    assert request.command(debug=True) == "vpnb deploy-node sandbox docker -u -s --dev -d"


def test_captured_output_keeps_colors_and_does_not_print(capfd) -> None:
    seen: list[Text] = []
    with capture_output(seen.append):
        emit("[green]ok[/green] [0]")
        emit_line("\x1b[1mbold\x1b[0m [id=x]")
        run_cmd([sys.executable, "-c", "print('from child'); input()"], capture=False, check=False)
    plain = [line.plain for line in seen]
    assert plain[:3] == ["ok [0]", "bold [id=x]", "from child"]
    assert "EOFError" in plain[-1]  # the command gets no input
    assert seen[0].spans
    assert capfd.readouterr() == ("", "")


def test_plan_and_apply_replace_resources_without_taint(tmp_path: Path, monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake(args, **kwargs) -> CommandResult:
        calls.append(list(args))
        return CommandResult(args=tuple(args), returncode=0, stdout="{}", stderr="")

    monkeypatch.setattr(lifecycle, "run_terraform", fake)
    monkeypatch.setattr(lifecycle, "run_terraform_tee", fake)
    paths = {"template_dir": tmp_path, "work_dir": tmp_path, "environ": {}}
    lifecycle.terraform_plan(**paths, replace=["a.vm", "a.disk"])
    lifecycle.terraform_apply(**paths, replace=["a.vm"])
    assert calls[0] == ["plan", "-replace=a.vm", "-replace=a.disk"]
    assert calls[1] == ["apply", "-auto-approve", "-replace=a.vm"]
    assert not any("taint" in call for call in calls)


@pytest.fixture
def deployed_node(tmp_path: Path, monkeypatch):
    """A node in the workspace, with a state that a test can change."""
    run_dir = tmp_path / "sandbox" / "aws" / "us-east-1"
    run_dir.mkdir(parents=True)
    instance = {"id": "i-1", "public_ip": "192.0.2.1", "ssh_user": "admin", "name": "bastion"}
    (run_dir / "output.json").write_text(
        json.dumps({"cb_managed_instances": {"value": [instance]}})
    )
    node = SimpleNamespace(state="running", calls=[])
    ctx = SimpleNamespace(
        workspace=SimpleNamespace(workspace_root=tmp_path), environ={}, session=None
    )
    monkeypatch.setattr(nodes, "prepare_command_context", lambda: ctx)
    monkeypatch.setattr(nodes, "resolve_deployment", lambda *a, **k: (None, run_dir))
    monkeypatch.setattr(nodes, "get_node_state", lambda *a, **k: node.state)
    monkeypatch.setattr(nodes, "stop_node", lambda *a, **k: node.calls.append(("stop", *a)))
    monkeypatch.setattr(nodes, "start_node", lambda *a, **k: node.calls.append(("start", *a)))
    monkeypatch.setattr(nodes, "deploy", lambda request: node.calls.append(request))
    return node


def test_stop_start_and_ssh(deployed_node) -> None:
    command = nodes.ssh_command(TARGET)
    assert command[0] == "ssh"
    assert command[-2].endswith("us-east-1/bastion-ssh-key.pem")
    assert command[-1] == "admin@192.0.2.1"
    with pytest.raises(VpnNodeBuilderError, match='state "running"'):
        nodes.start(TARGET)
    nodes.stop(TARGET)

    deployed_node.state = "stopped"
    with pytest.raises(VpnNodeBuilderError, match="not running"):
        nodes.ssh_command(TARGET)
    with pytest.raises(VpnNodeBuilderError, match='state "stopped"'):
        nodes.stop(TARGET)
    nodes.start(TARGET)
    # A start also deploys, because the address of the node can change.
    assert deployed_node.calls == [
        ("stop", "aws", "us-east-1", "i-1"),
        ("start", "aws", "us-east-1", "i-1"),
        DeployRequest(TARGET),
    ]
