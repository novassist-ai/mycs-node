from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.ipsec_profile import make_profile
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.operations import router
from vpn_node_builder.operations.deployment import Deployment
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.router.config import RouterFiles, RouterSettings
from vpn_node_builder.router.profile import read_profile
from vpn_node_builder.router.ssh import (
    HostKey,
    RouterFunctionFailed,
    RouterNotReachable,
    RouterShell,
    save_host_keys,
    saved_host_keys,
)

EAST = NodeTarget("sandbox", "aws", "us-east-1")
KEY = "AAAAC3NzaC1lZDI1NTE5AAAAIIbqg0rGk1Ff3cEhzVRlOGR0TnUqd6gDqXxvGHCMsTXZ"


@pytest.mark.parametrize("legacy", [True, False])
def test_profile_becomes_a_strongswan_connection(tmp_path: Path, legacy: bool) -> None:
    profile = read_profile(make_profile(tmp_path, legacy=legacy))
    assert profile.user == "user1"
    assert profile.certificate == (tmp_path / "u.pem").read_text().strip()
    assert profile.ca == (tmp_path / "ca.pem").read_text().strip()
    assert "PRIVATE KEY" in profile.key
    assert profile.key not in repr(profile)
    connection = profile.connection("vpnb-x")
    assert "remote_addrs = 192.0.2.1" in connection
    assert 'id = "node.example.com"' in connection
    assert connection.count("{") == connection.count("}")


def test_profile_cannot_add_settings(tmp_path: Path) -> None:
    with pytest.raises(VpnNodeBuilderError, match="name that is not correct"):
        read_profile(make_profile(tmp_path, server="192.0.2.1\n    updown = /bin/evil"))
    with pytest.raises(VpnNodeBuilderError, match="is not correct"):
        read_profile(b"<html>")


@pytest.mark.parametrize("address", ["", "-oProxyCommand=x", "a b", "root@192.168.1.1", "a;b"])
def test_router_address_must_be_correct(address: str) -> None:
    with pytest.raises(VpnNodeBuilderError, match="router address"):
        RouterSettings(address).check()


def test_node_names_are_different_and_safe() -> None:
    others = [
        router.node_name("a", EAST),
        router.node_name("b", EAST),
        router.node_name("a", NodeTarget("sandbox", "aws", "us-east-2")),
        router.node_name("a", NodeTarget("node@aws:cook:recipe" * 9, "aws", "us-east-1")),
        router.node_name("a", NodeTarget("node-aws:cook:recipe" * 9, "aws", "us-east-1")),
    ]
    assert len(set(others)) == len(others)
    assert all(len(name) < 64 and name.replace("-", "").isalnum() for name in others)


def test_fingerprint_is_the_same_as_ssh_shows() -> None:
    key = HostKey(f"r ssh-ed25519 {KEY}")
    assert key.fingerprint.startswith("SHA256:")
    assert key.fingerprint.endswith("(ssh-ed25519)")
    assert "=" not in key.fingerprint


def test_only_an_approved_host_key_is_accepted(fake: FakeRouter, monkeypatch) -> None:
    ed25519, rsa, other = (f"ssh-ed25519 {KEY}", "ssh-rsa AAAA", "ssh-rsa BBBB")
    found = [rsa, ed25519]

    def scan(args: list[str], **_: object) -> SimpleNamespace:
        return SimpleNamespace(stdout="".join(f"{args[-1]} {key}\n" for key in found).encode())

    monkeypatch.setattr("vpn_node_builder.router.ssh._run", scan)
    monkeypatch.setattr(router, "_workspace", lambda: fake.deployment.recipe.workspace)
    settings = RouterSettings("192.168.1.1")
    key, is_new = router.check_host_key(settings)
    assert (key.key, is_new) == (ed25519, True)
    save_host_keys(fake.files, key)
    # The other key of this device is not approved. Thus, vpnb does not save it.
    found[0] = other
    assert router.check_host_key(settings) == (key, False)
    found.remove(ed25519)
    with pytest.raises(VpnNodeBuilderError, match="is not the key that you approved"):
        router.check_host_key(settings)


def test_setup_that_fails_keeps_the_old_router(fake: FakeRouter, monkeypatch) -> None:
    monkeypatch.setattr(router, "_workspace", lambda: fake.deployment.recipe.workspace)
    monkeypatch.setattr(router, "_project", lambda _: "my-nodes")
    old = HostKey(f"192.168.1.1 ssh-ed25519 {KEY}")
    save_host_keys(fake.files, old)
    fake.answers = False
    with pytest.raises(RouterNotReachable):
        router.setup(RouterSettings("10.0.0.1"), HostKey(f"10.0.0.1 ssh-ed25519 {KEY}"), "pw")
    assert saved_host_keys(fake.files) == (old,)
    assert fake.files.load().address == "192.168.1.1"


def test_ssh_gets_a_private_copy_of_the_key(fake: FakeRouter) -> None:
    fake.files.key.write_text("key")
    fake.files.key.chmod(0o777)
    shell = RouterShell(fake.files, RouterSettings("192.168.1.1"))
    with shell._command_with_key() as command:
        key = Path(command[command.index("-i") + 1])
        assert key.read_text() == "key"
        assert key.stat().st_mode & 0o777 == 0o600
    assert not key.exists()


def test_vpn_users_of_the_settings() -> None:
    environ = {"TF_VAR_vpn_users": "user1|a|b, user2|c,broken,|d"}
    assert router.vpn_users(environ) == {"user1": "a|b", "user2": "c"}


@pytest.mark.parametrize(
    ("lines", "state"),
    [
        ("system=Linux\nroot=yes", router.NOT_SUPPORTED),
        ("system=OpenWrt", router.NOT_SUPPORTED),
        ("system=OpenWrt\nroot=yes\nmissing=xfrm", router.NOT_SET_UP),
        ("system=OpenWrt\nroot=yes\nmissing=", router.RESTART),
        ("system=OpenWrt\nroot=yes\nprotocol=yes", router.NOT_SET_UP),
        ("READY", router.READY),
        ("READY\nactive=vpnb-x", router.TUNNEL_DOWN),
        ("READY\nactive=vpnb-x\nup=yes", router.CONNECTED),
    ],
)
def test_state(monkeypatch: pytest.MonkeyPatch, lines: str, state: str) -> None:
    ready = "system=OpenWrt\nroot=yes\nprotocol=yes\nset_up=yes\ndevice=yes"
    monkeypatch.setattr(RouterShell, "run", lambda *a, **k: lines.replace("READY", ready))
    shell = RouterShell(RouterFiles(Path("x")), RouterSettings("192.168.1.1"))
    status = router._query(shell, "my-nodes")
    assert status.state == state
    # An active node that has no description is still shown.
    assert (status.active is not None) == ("active=v" in lines)


class FakeRouter:
    """Records the functions that run on the router."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.calls: list[list[str]] = []
        self.answers = True
        self.active = ""
        self.files = RouterFiles(tmp_path / ".workspace" / "router")
        self.files.save(RouterSettings("192.168.1.1"))
        workspace = SimpleNamespace(workspace_root=tmp_path / ".workspace" / "run")
        recipe = SimpleNamespace(workspace=workspace)
        environ = {"VPNB_WORKSPACE_NAME": "my-nodes"}
        self.deployment = Deployment(EAST, recipe, tmp_path, environ, None)
        self.name = router.node_name("my-nodes", EAST)
        monkeypatch.setattr(RouterShell, "run", lambda _, *calls, **k: self.run(*calls))
        monkeypatch.setattr(router, "_wait_for_internet", lambda: None)

    def run(self, *calls: list[str]) -> str:
        if not self.answers:
            raise RouterNotReachable("The router 192.168.1.1 does not answer.")
        self.calls += calls
        node = {"label": EAST.label, "project": "my-nodes", "address": "a", "user": "u"}
        return (
            "system=OpenWrt\nroot=yes\nprotocol=yes\nset_up=yes\ndevice=yes\nup=yes\n"
            f"active={self.active}\nnode={self.name} {json.dumps(node)}"
        )


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeRouter:
    return FakeRouter(tmp_path, monkeypatch)


def test_release_disconnects_only_from_this_node(fake: FakeRouter) -> None:
    router.release(fake.deployment)
    fake.active = "vpnb-other"
    router.release(fake.deployment)
    assert ["cmd_disconnect"] not in fake.calls
    fake.active = fake.name
    router.release(fake.deployment, only_without_tunnel=True)
    assert ["cmd_disconnect"] not in fake.calls
    router.release(fake.deployment)
    assert fake.calls[-1] == ["cmd_disconnect"]


def test_destroyed_node_is_removed_when_the_router_answers_again(
    fake: FakeRouter, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.answers = False
    router.release(fake.deployment)  # A router problem does not stop the operation.
    router.forget(fake.deployment)
    assert "vpnb will do this when the router answers again" in " ".join(
        capsys.readouterr().out.split()
    )
    assert fake.files.load().pending_removal == (fake.name,)

    fake.answers = True
    router._remove_pending(RouterShell(fake.files, fake.files.load()))
    assert fake.calls == [["cmd_forget", fake.name]]
    assert fake.files.load().pending_removal == ()


def test_cleanup_problem_does_not_hide_the_status(fake: FakeRouter, monkeypatch) -> None:
    fake.files.add_pending("vpnb-old")

    def run(*calls: list[str]) -> str:
        if calls[0][0] == "cmd_forget":
            raise RouterFunctionFailed("x")
        return FakeRouter.run(fake, *calls)

    monkeypatch.setattr(RouterShell, "run", lambda _, *calls, **k: run(*calls))
    monkeypatch.setattr(router, "_project", lambda _: "my-nodes")
    status = router.read_status(fake.deployment.recipe.workspace)
    assert status.state == router.READY
    assert fake.files.load().pending_removal == ("vpnb-old",)


def test_project_without_a_router_runs_nothing(fake: FakeRouter) -> None:
    fake.files.delete()
    router.release(fake.deployment)
    router.forget(fake.deployment)
    assert fake.calls == []
