from __future__ import annotations

import json
from pathlib import Path

import pytest

from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.init_files import BUILD_VARS_STUB
from vpn_node_builder.core.vpn_type import VPN_TYPE_VAR, apply_vpn_type
from vpn_node_builder.core.workspace import ValidatedWorkspace, WorkspaceContext
from vpn_node_builder.operations import deploy as dn
from vpn_node_builder.operations import deployment
from vpn_node_builder.operations.context import CommandContext
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.terraform.lifecycle import has_remote_modules


@pytest.mark.parametrize("value", ["ipsec", "ovpn"])
def test_supported_values(value: str) -> None:
    env = {VPN_TYPE_VAR: value}
    assert apply_vpn_type(env) == value
    assert env[VPN_TYPE_VAR] == value


@pytest.mark.parametrize("env", [{}, {VPN_TYPE_VAR: ""}])
def test_default_is_never_wireguard(env: dict[str, str]) -> None:
    apply_vpn_type(env)
    assert env[VPN_TYPE_VAR] == "ipsec"


@pytest.mark.parametrize(
    ("value", "match"),
    [
        ("wg", "does not support WireGuard"),
        ("wireguard", "does not support WireGuard"),
        ("openvpn", "use 'ovpn'"),
        ("other", "Use 'ipsec' or 'ovpn'"),
    ],
)
def test_rejected_values(value: str, match: str) -> None:
    with pytest.raises(VpnNodeBuilderError, match=match):
        apply_vpn_type({VPN_TYPE_VAR: value})


def test_unset_does_not_change_a_wireguard_node() -> None:
    with pytest.raises(VpnNodeBuilderError, match="This node uses WireGuard"):
        apply_vpn_type({}, deployed_vpn_type="wireguard")
    assert apply_vpn_type({VPN_TYPE_VAR: "ovpn"}, deployed_vpn_type="wireguard") == "ovpn"


def test_stub_value_is_supported() -> None:
    line = next(x for x in BUILD_VARS_STUB.splitlines() if x.startswith(f"export {VPN_TYPE_VAR}="))
    apply_vpn_type({VPN_TYPE_VAR: line.split("=", 1)[1]})


def _write_manifest(tf_dir: Path, source: str) -> None:
    (tf_dir / "modules").mkdir(parents=True, exist_ok=True)
    (tf_dir / "modules" / "modules.json").write_text(
        json.dumps({"Modules": [{"Key": "", "Source": ""}, {"Key": "b", "Source": source}]}),
        encoding="utf-8",
    )


def test_has_remote_modules(tmp_path: Path) -> None:
    assert has_remote_modules(tmp_path) is False
    _write_manifest(tmp_path, "../../../../modules/bootstrap/aws")
    assert has_remote_modules(tmp_path) is False
    _write_manifest(tmp_path, "git::https://github.com/novassist-ai/mycs-node.git//x?ref=dev")
    assert has_remote_modules(tmp_path) is True


SHOW = dn.DeployRequest(NodeTarget("sandbox", "aws", "us-east-1"), show=True)


def _patch_deploy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, environ: dict[str, str]):
    """Replace the cloud and Terraform calls. Return the run dir and the calls."""
    ws = WorkspaceContext(
        working_dir=tmp_path,
        recipes_source=tmp_path,
        template_dir=tmp_path / "templates",
        workspace_root=tmp_path / "run",
    )
    run_dir = ws.workspace_root / "sandbox" / "aws" / "us-east-1"
    validated = ValidatedWorkspace(
        workspace=ws,
        node_type="sandbox",
        cloud="aws",
        region="us-east-1",
        template_dir=tmp_path,
        workspace_dir=run_dir.parent,
        backend="s3",
        input_node=None,
        input_node_cloud=None,
        is_external_recipe=False,
    )
    ctx = CommandContext(workspace=ws, environ=environ, session=object())
    calls: list[tuple[str, str | None]] = []

    def record(name: str):
        return lambda **k: calls.append((name, k["environ"].get(VPN_TYPE_VAR)))

    monkeypatch.setattr(deployment, "prepare_command_context", lambda *a, **k: ctx)
    monkeypatch.setattr(deployment, "resolve_deployment", lambda *a, **k: (validated, run_dir))
    monkeypatch.setattr(deployment, "set_cloud_region", lambda *a, **k: None)
    monkeypatch.setattr(deployment, "terraform_init", record("init"))
    monkeypatch.setattr(deployment, "state_has_resources", lambda **_: False)
    monkeypatch.setattr(dn, "terraform_plan", record("plan"))
    return run_dir, calls


def test_deploy_stops_before_terraform_for_wireguard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_dir, calls = _patch_deploy(tmp_path, monkeypatch, {VPN_TYPE_VAR: "wg"})
    with pytest.raises(VpnNodeBuilderError, match="WireGuard"):
        dn.deploy(SHOW)
    assert calls == []
    assert not run_dir.exists()


def test_deploy_initializes_again_for_remote_modules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_dir, calls = _patch_deploy(
        tmp_path, monkeypatch, {"TF_VAR_configure_admin_network": "true"}
    )
    _write_manifest(run_dir / ".terraform", "../../../../modules/bootstrap/aws")
    dn.deploy(SHOW)
    assert calls == [("plan", "ipsec")]
    calls.clear()
    _write_manifest(run_dir / ".terraform", "git::https://example.com/x.git")
    dn.deploy(SHOW)
    assert calls == [("init", "ipsec"), ("plan", "ipsec")]
