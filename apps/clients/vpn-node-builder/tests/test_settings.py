from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from vpn_node_builder.cloud.credentials import CloudSession
from vpn_node_builder.core.control_files import write_exports
from vpn_node_builder.core.environment import source_shell_files
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.init_files import BUILD_VARS_STUB, initialize_control_files
from vpn_node_builder.core.process import CommandResult
from vpn_node_builder.operations import deploy, settings
from vpn_node_builder.operations.deployment import Deployment
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.terraform import backend

COOKBOOK = Path(__file__).resolve().parents[4] / "cloud" / "cookbook"
NO_SUFFIX: dict[str, str] = {}
SUFFIX = {"VPNB_STATE_SUFFIX": "3fa9c1"}


@pytest.mark.parametrize("value", ["a b", "it's", '"$HOME" `id` \\', "x|p#1,y|p;2", "é"])
def test_write_exports_keeps_the_value_and_the_other_lines(tmp_path: Path, value: str) -> None:
    path = tmp_path / "build-vars.sh"
    path.write_text(BUILD_VARS_STUB)
    names = ("TF_VAR_vpn_users", "TF_VAR_aws_dns_zone", "TF_VAR_new")
    write_exports(path, dict.fromkeys(names, value))
    environ = source_shell_files([path], environ={})
    assert [environ[name] for name in names] == [value] * 3
    old, new = BUILD_VARS_STUB.splitlines(), path.read_text().splitlines()
    # One value changed, one comment became a value, and one line is new.
    assert sum(a != b for a, b in zip(old, new, strict=False)) == 2
    assert len(new) == len(old) + 1
    assert path.stat().st_mode & 0o777 == 0o600
    assert list(tmp_path.iterdir()) == [path]


def test_write_exports_does_not_damage_a_difficult_file(tmp_path: Path) -> None:
    path = tmp_path / "build-vars.sh"
    texts = (
        'export A="one\ntwo"\n',
        "if true; then\nexport A=1\nfi\n",
        # The other variables and commands in these lines must not disappear.
        "export A=1 B=2\n",
        "export A=1; export B=2\n",
        "export A=1 \\\n  B=2\n",
    )
    for text in texts:
        path.write_text(text)
        for value in (None, "new") if "if" not in text else (None,):
            with pytest.raises(VpnNodeBuilderError, match="Could not change A"):
                write_exports(path, {"A": value})
            assert path.read_text() == text


def test_write_exports_keeps_the_comment_of_a_line(tmp_path: Path) -> None:
    path = tmp_path / "build-vars.sh"
    path.write_text("  A=\"1 # 2\"  # Don't delete\n")
    write_exports(path, {"A": "x # y"})
    assert path.read_text() == "  export A='x # y'  # Don't delete\n"
    write_exports(path, {"A": None})
    assert path.read_text() == "#  export A='x # y'  # Don't delete\n"


@pytest.mark.parametrize("cloud", ["aws", "azure", "google", "vagrant-vbox"])
def test_defaults_are_the_defaults_of_the_recipes(cloud: str) -> None:
    recipe = COOKBOOK / "recipes" / "sandbox" / cloud
    files = [COOKBOOK / "common" / "sandbox" / "input.tf", *recipe.glob("*.tf")]
    found = {}
    for path in files:
        # Each part of the text starts with the name of one variable.
        for part in path.read_text().split('\nvariable "')[1:]:
            default = re.search(r'^\s*default\s*=\s*"?([^"\n]*)', part, re.MULTILINE)
            found[part.split('"')[0]] = default and default[1]
    for group in settings.DEPLOYMENT_SETTINGS:
        for setting in group.settings:
            # vpnb always sets the VPN type.
            if setting.default and setting.name != "TF_VAR_vpn_type":
                default = setting.default
                if cloud == "vagrant-vbox":
                    default = setting.virtualbox_default or default
                assert found[setting.name.removeprefix("TF_VAR_")] == default


def _workspace(tmp_path: Path) -> SimpleNamespace:
    initialize_control_files(tmp_path)
    return SimpleNamespace(working_dir=tmp_path, workspace_root=tmp_path / "run")


def test_google_key_file_gets_its_full_path(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    changes = {"GOOGLE_PROJECT": "p", "GOOGLE_CREDENTIALS": "key.json"}
    with pytest.raises(VpnNodeBuilderError, match="no Google key file"):
        settings.save_credentials(workspace, {}, changes, unique_bucket=False)
    (tmp_path / "key.json").touch()
    settings.save_credentials(workspace, {}, changes, unique_bucket=False)
    environ = source_shell_files([tmp_path / "cloud-creds.sh"], environ={})
    assert environ["GOOGLE_CREDENTIALS"] == str(tmp_path / "key.json")


def test_unique_bucket_name_can_change_only_without_nodes(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    build_vars = tmp_path / "build-vars.sh"
    settings.save_credentials(workspace, {}, {}, unique_bucket=True)
    suffix = source_shell_files([build_vars], environ={})["VPNB_STATE_SUFFIX"]
    values = {"VPNB_STATE_SUFFIX": suffix}
    settings.save_credentials(workspace, values, {}, unique_bucket=True)
    assert f"VPNB_STATE_SUFFIX={suffix}\n" in build_vars.read_text()

    run_dir = workspace.workspace_root / "sandbox" / "aws" / "us-east-1"
    run_dir.mkdir(parents=True)
    (run_dir / "output.json").write_text("{}")
    with pytest.raises(VpnNodeBuilderError, match="Destroy all nodes"):
        settings.save_credentials(workspace, values, {}, unique_bucket=False)
    (run_dir / "output.json").unlink()
    settings.save_credentials(workspace, values, {}, unique_bucket=False)
    assert "VPNB_STATE_SUFFIX" not in source_shell_files([build_vars], environ={})


def test_state_storage_names() -> None:
    def names(environ: dict[str, str]) -> list[str]:
        return [
            backend.state_storage_name("s3", "my-nodes", "us-east-1", environ),
            backend.state_storage_name("azurerm", "my-nodes", "southafricanorth", environ),
        ]

    assert names(NO_SUFFIX) == ["vpnb-my-nodes-us-east-1", "vpnbmynodessouthafricano"]
    # Azure permits 24 characters. The suffix must stay complete.
    assert names(SUFFIX) == ["vpnb-my-nodes-us-east-1-3fa9c1", "vpnbmynodessouthaf3fa9c1"]
    with pytest.raises(VpnNodeBuilderError, match="VPNB_STATE_SUFFIX"):
        names({"VPNB_STATE_SUFFIX": "No_Good"})


def test_bucket_with_a_longer_name_is_a_different_bucket(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(args, **_):
        calls.append(args)
        listing = "2024-01-01 00:00:00 vpnb-demo-us-east-1-3fa9c1\n"
        return CommandResult(args=tuple(args), returncode=0, stdout=listing, stderr="")

    monkeypatch.setattr(backend, "run_cmd", run)
    environ = {"AWS_ACCESS_KEY": "a", "AWS_SECRET_KEY": "b"}
    backend.ensure_backend_resources(
        "s3", region="us-east-1", base_name="demo", environ=environ, session=CloudSession()
    )
    assert calls[-1][:4] == ["aws", "s3", "mb", "s3://vpnb-demo-us-east-1"]


def test_changed_bucket_name_initializes_again_or_protects_the_node(
    tmp_path: Path, monkeypatch
) -> None:
    (tmp_path / ".terraform").mkdir()
    (tmp_path / ".terraform" / "terraform.tfstate").write_text(
        '{"backend": {"type": "s3", "config": {"bucket": "vpnb-demo-us-east-1"}}}'
    )
    recipe = SimpleNamespace(backend="s3", template_dir=tmp_path)
    target = NodeTarget("sandbox", "aws", "us-east-1")
    inits: list[str] = []
    monkeypatch.setattr(Deployment, "workspace_name", "demo")
    monkeypatch.setattr(Deployment, "init_terraform", lambda self: inits.append("init"))
    request = deploy.DeployRequest(target, clean=True)

    def node(environ: dict[str, str]) -> Deployment:
        return Deployment(target, recipe, tmp_path, environ, None)

    deploy._init_if_necessary(node(NO_SUFFIX), deploy.DeployRequest(target))
    assert inits == []
    deploy._init_if_necessary(node(SUFFIX), deploy.DeployRequest(target))
    assert inits == ["init"]
    (tmp_path / "output.json").write_text("{}")
    with pytest.raises(VpnNodeBuilderError, match='is in "vpnb-demo-us-east-1"'):
        deploy._init_if_necessary(node(SUFFIX), request)
    assert (tmp_path / ".terraform").is_dir()
