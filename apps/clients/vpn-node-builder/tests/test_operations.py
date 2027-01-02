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
from vpn_node_builder.operations import deploy as deploy_operation
from vpn_node_builder.operations import deployment, nodes, tunnel
from vpn_node_builder.operations.context import load_input_vars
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
    node = SimpleNamespace(state="running", calls=[], run_dir=run_dir)
    ctx = SimpleNamespace(
        workspace=SimpleNamespace(workspace_root=tmp_path), environ={}, session=None
    )
    monkeypatch.setattr(deployment, "prepare_command_context", lambda: ctx)
    monkeypatch.setattr(deployment, "resolve_deployment", lambda *a, **k: (None, run_dir))
    monkeypatch.setattr(deployment, "get_node_state", lambda *a, **k: node.state)
    monkeypatch.setattr(deployment, "stop_node", lambda *a, **k: node.calls.append(("stop", *a)))
    monkeypatch.setattr(deployment, "start_node", lambda *a, **k: node.calls.append(("start", *a)))
    monkeypatch.setattr(nodes, "deploy", lambda request: node.calls.append(request))
    monkeypatch.setattr(nodes.router, "release", lambda *_, **__: node.calls.append("release"))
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
    # A start also deploys, because the address of the node can change. The router
    # disconnects from the node before each change.
    assert [call for call in deployed_node.calls if call != "release"] == [
        ("stop", "aws", "us-east-1", "i-1"),
        ("start", "aws", "us-east-1", "i-1"),
        DeployRequest(TARGET),
    ]
    for number, call in enumerate(deployed_node.calls):
        if isinstance(call, tuple):
            assert deployed_node.calls[number - 1] == "release"


def test_messages_show_a_private_address(deployed_node, capsys) -> None:
    """Rich must not read "[private]" as a style."""
    instance = {"id": "i-1", "private_ip": "10.0.0.5"}
    (deployed_node.run_dir / "output.json").write_text(
        json.dumps({"cb_managed_instances": {"value": [instance]}})
    )
    nodes.stop(TARGET)
    assert 'Stopping "10.0.0.5[private]"' in capsys.readouterr().out


def test_tunnel_starts_a_node_that_is_off(deployed_node, monkeypatch) -> None:
    def prepare(tunnel_type: str | None = "udp_over_tcp") -> list[str]:
        return tunnel.prepare_tunnel(TARGET, tunnel_type)

    with pytest.raises(VpnNodeBuilderError, match="Please provide a tunnel type"):
        prepare(None)
    with pytest.raises(VpnNodeBuilderError, match="masking"):
        prepare()
    output = {
        "cb_managed_instances": {"value": [{"id": "i-1"}]},
        "cb_vpn_masking_available": {"value": "yes"},
    }
    (deployed_node.run_dir / "output.json").write_text(json.dumps(output))
    with pytest.raises(VpnNodeBuilderError, match="has not been retrieved"):
        prepare()
    script = deployed_node.run_dir / "client_tunnel"
    script.touch()
    assert prepare() == [str(script), "udp_over_tcp"]
    assert deployed_node.calls == []

    deployed_node.state = "stopped"
    monkeypatch.setattr(tunnel, "START_CHECKS", 2)
    monkeypatch.setattr(tunnel.time, "sleep", lambda _: None)
    with pytest.raises(VpnNodeBuilderError, match='state of node is "stopped"'):
        prepare()
    assert deployed_node.calls == [("start", "aws", "us-east-1", "i-1")]


def test_inputs_from_a_different_node(tmp_path: Path, capsys) -> None:
    value = "it's [/bold] $HOME"
    source = tmp_path / "run" / "sandbox" / "aws" / "us-east-1"
    source.mkdir(parents=True)
    (source / "output.json").write_text(json.dumps({"text": {"value": value}}))
    run_dir = tmp_path / "new"
    run_dir.mkdir()
    recipe = SimpleNamespace(
        input_node="sandbox",
        input_node_cloud="aws",
        workspace=SimpleNamespace(workspace_root=tmp_path / "run"),
    )
    target = NodeTarget("sandbox:book:recipe", "aws", "us-east-1")
    node = deployment.Deployment(target, recipe, run_dir, {}, None)
    deploy_operation._load_inputs(node, show_values=True)
    assert node.environ["TF_VAR_text"] == value
    assert value in capsys.readouterr().out
    # destroy-node reads the same values from the file.
    environ: dict[str, str] = {}
    load_input_vars(run_dir, environ)
    assert environ["TF_VAR_text"] == value
