from __future__ import annotations

import threading
from pathlib import Path

import pytest
from textual.widgets import Button, Input, Select

from tests.test_dashboard import NODE, Session, _disabled, dashboard_test
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.dashboard.dialogs import ConfirmDialog, MessageDialog, VpnUserDialog
from vpn_node_builder.dashboard.router_dialog import RouterDialog
from vpn_node_builder.operations import nodes, router
from vpn_node_builder.operations.deploy import DeployRequest
from vpn_node_builder.router.config import RouterFiles, RouterSettings
from vpn_node_builder.router.ssh import HostKey

KEY = HostKey("192.168.1.1 ssh-ed25519 AAAA")
OTHER = router.RouterNode("sandbox/aws/us-west-2", "my-nodes", "192.0.2.2", "user1")


class FakeOperations:
    """Replaces the operations that use the router."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.calls: list[tuple[object, ...]] = []
        self.status: router.RouterStatus | None = None
        self.setup_state = router.READY
        self.is_new = True
        monkeypatch.setattr(router, "read_status", lambda _: self.status)
        monkeypatch.setattr(router, "check_host_key", lambda _: (KEY, self.is_new))
        monkeypatch.setattr(router, "setup", self._setup)
        monkeypatch.setattr(router, "restart", self._restart)
        monkeypatch.setattr(router, "release", lambda _: None)
        for name in ("configure", "connect", "disconnect", "remove"):
            monkeypatch.setattr(router, name, self._record(name))

    def set(self, state: str, *nodes: router.RouterNode, active: object = None) -> None:
        names = {f"n{number}": node for number, node in enumerate(nodes)}
        for node in nodes:
            if node.label == NODE.label:
                names[router.node_name("my-nodes", NODE)] = node
        self.status = router.RouterStatus(
            "192.168.1.1", state, project="my-nodes", nodes=names, active=active
        )

    def _record(self, name: str):
        return lambda *args, **options: self.calls.append((name, *args, options))

    def _setup(self, settings, key, password) -> router.RouterStatus:
        self.calls.append(("setup", settings, password))
        self.set(self.setup_state)
        return self.status

    def _restart(self) -> router.RouterStatus:
        self.calls.append(("restart",))
        self.set(router.READY)
        return self.status


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeOperations:
    return FakeOperations(monkeypatch)


def _reason(s: Session, name: str) -> str:
    actions = s.app.actions
    number = next(i for i, option in enumerate(actions.options) if option.id == name)
    return actions._tooltips.get(number, "")


def _this(address: str = "192.0.2.1") -> router.RouterNode:
    return router.RouterNode(NODE.label, "my-nodes", address, "user1")


def _set_type(project: Path, vpn_type: str) -> None:
    for path in (*project.rglob("output.json"), project.parent / "home" / "output.json"):
        path.write_text(path.read_text().replace('"ipsec"', f'"{vpn_type}"'))


def test_set_up_asks_for_the_key_and_the_restart(tmp_path, monkeypatch, fake) -> None:
    fake.setup_state = router.RESTART

    async def steps(s: Session) -> None:
        await s.ready()
        assert {"router_vpn", "router_connect", "router_disconnect"} <= _disabled(s)
        assert "no router" in _reason(s, "router_connect")
        assert "router" not in _disabled(s)
        s.app.action_start("router")
        await s.pilot.pause()
        dialog = s.app.screen
        assert isinstance(dialog, RouterDialog)
        dialog.query_one("#yes", Button).press()
        await s.pilot.pause()
        assert s.app.screen is dialog  # There is no address.
        dialog.query_one("#address", Input).value = "192.168.1.1"
        dialog.query_one("#password", Input).value = "s3cret"
        dialog.query_one("#yes", Button).press()
        await s.until(lambda: isinstance(s.app.screen, ConfirmDialog))
        assert KEY.fingerprint in s.app.screen._text
        assert fake.calls == []
        await s.ready()
        s.app.screen.query_one("#yes", Button).press()
        await s.until(lambda: fake.calls)
        await s.until(lambda: isinstance(s.app.screen, ConfirmDialog))
        assert fake.calls == [("setup", RouterSettings("192.168.1.1"), "s3cret")]
        s.app.screen.query_one("#yes", Button).press()
        await s.until(lambda: len(fake.calls) == 2)
        await s.ready()
        assert fake.calls[-1] == ("restart",)
        labels = {o.id: str(o.prompt).strip() for o in s.app.actions.options}
        assert labels["router"] == "Router 192.168.1.1: ready"
        assert "s3cret" not in s.text()

    dashboard_test(tmp_path, monkeypatch, steps)


def test_configure_then_connect(tmp_path, monkeypatch, fake) -> None:
    fake.set(router.CONNECTED, OTHER, active=OTHER)

    def prepare(project: Path) -> None:
        with (project / "build-vars.sh").open("a") as file:
            file.write('export TF_VAR_vpn_users="user1|pw1"\n')

    async def steps(s: Session) -> None:
        await s.ready()
        assert "not configured" in _reason(s, "router_connect")
        assert "router_disconnect" not in _disabled(s)
        s.app.action_start("router_vpn")
        await s.pilot.pause()
        dialog = s.app.screen
        assert isinstance(dialog, VpnUserDialog)
        dialog.query_one("#users", Select).value = "user1"
        await s.pilot.pause()
        dialog.query_one("#yes", Button).press()
        await s.until(lambda: fake.calls)
        assert fake.calls == [("configure", NODE, {"user": "user1", "password": "pw1"})]
        assert "pw1" not in s.text()

        fake.set(router.CONNECTED, OTHER, _this(), active=OTHER)
        await s.ready()
        s.app.refresh_nodes()
        await s.ready()
        s.app.action_start("router_connect")
        await s.pilot.pause()
        assert f"disconnects from {OTHER.label}" in s.app.screen._text
        s.app.screen.query_one("#yes", Button).press()
        await s.until(lambda: len(fake.calls) == 2)
        assert fake.calls[-1] == ("connect", NODE, {})

        # The node that the router uses: disconnect it in the workspace section.
        fake.set(router.CONNECTED, _this(), active=_this())
        await s.ready()
        s.app.refresh_nodes()
        await s.ready()
        assert "already connected" in _reason(s, "router_connect")
        assert s.status() == "running, router"
        s.app.action_start("router_disconnect")
        await s.until(lambda: len(fake.calls) == 3)
        assert fake.calls[-1] == ("disconnect", {})

    dashboard_test(tmp_path, monkeypatch, steps, prepare=prepare)


@pytest.mark.parametrize("has_node", [True, False])
def test_openvpn_disables_the_router(tmp_path, monkeypatch, fake, has_node: bool) -> None:
    def prepare(project: Path) -> None:
        _set_type(project, "openvpn")
        path = project / "build-vars.sh"
        path.write_text(path.read_text().replace("=ipsec", "=ovpn"))

    async def steps(s: Session) -> None:
        await s.ready()
        assert "only IPsec" in _reason(s, "router")
        if has_node:
            assert "only IPsec" in _reason(s, "router_vpn")
            assert "only IPsec" in _reason(s, "router_connect")
        # The user can still remove a router that exists.
        fake.set(router.READY)
        s.app.refresh_nodes()
        await s.ready()
        assert not {"router", "router_remove"} & _disabled(s)

    dashboard_test(tmp_path, monkeypatch, steps, node=has_node, prepare=prepare)


def test_reasons_of_the_node_actions(tmp_path, monkeypatch, fake) -> None:
    async def steps(s: Session) -> None:
        async def reason() -> str:
            s.app.refresh_nodes()
            await s.ready()
            return _reason(s, "router_connect")

        await s.ready()
        fake.set(router.READY, _this("192.0.2.9"))
        assert "address of the node changed" in await reason()
        fake.set(router.READY, _this())
        assert await reason() == ""
        (s.home / "state").write_text("stopped")
        assert "the node is not on" in await reason()
        fake.set(router.NOT_REACHABLE, _this())
        assert "not ready (not reachable)" in await reason()
        # The status can be old. Thus, the user can always try to disconnect.
        assert "router_disconnect" not in _disabled(s)
        s.app.action_start("router_remove")
        await s.pilot.pause()
        s.app.screen.query_one("#yes", Button).press()
        await s.until(lambda: fake.calls)
        assert fake.calls == [("remove", {"force": True})]

    dashboard_test(tmp_path, monkeypatch, steps)


def test_deploy_disconnects_the_router_first_and_a_rebuild_removes_the_vpn(
    tmp_path, monkeypatch, fake
) -> None:
    async def steps(s: Session) -> None:
        def record(name: str):
            return lambda _: fake.calls.append((name, any("apply" in c for c in s.calls())))

        monkeypatch.setattr(router, "release", record("release"))
        monkeypatch.setattr(router, "forget", record("forget"))
        await s.ready()
        await s.pilot.press("p")
        await s.until(lambda: s.app.approval.display)
        assert fake.calls == []  # A plan changes nothing.
        await s.pilot.click("#approve")
        await s.until(lambda: any("apply" in call for call in s.calls()))
        await s.ready()
        assert fake.calls == [("release", False)]

        fake.calls.clear()
        (s.home / "calls").write_text("")
        s.app._deploy(DeployRequest(NODE, rebuild=True))
        await s.until(lambda: len(fake.calls) == 2)
        await s.ready()
        assert fake.calls == [("release", False), ("forget", True)]

    dashboard_test(tmp_path, monkeypatch, steps)


def test_router_status_does_not_wait_for_the_clouds(tmp_path, monkeypatch, fake) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        fake.set(router.CONNECTED, _this(), active=_this())
        internet = threading.Event()
        read = nodes.nodes_with_status

        def without_internet():
            internet.wait(20)
            return read()

        monkeypatch.setattr(nodes, "nodes_with_status", without_internet)
        s.app.refresh_nodes()
        try:
            await s.until(lambda: s.app.router and s.app.router.state == router.CONNECTED)
            assert "router_disconnect" not in _disabled(s)
            s.app.action_start("router_disconnect")
            await s.until(lambda: fake.calls)
            assert fake.calls == [("disconnect", {})]
            # The new status appears while the first request still waits for the clouds.
            fake.set(router.READY, _this())
            s.app.refresh_nodes()
            await s.until(lambda: s.app.router.state == router.READY)
        finally:
            internet.set()
        await s.ready()
        assert s.app.table.router_node is None

    dashboard_test(tmp_path, monkeypatch, steps)


def test_damaged_router_file_does_not_close_the_dashboard(tmp_path, monkeypatch) -> None:
    def prepare(project: Path) -> None:
        files = RouterFiles(project / ".workspace" / "router")
        files.make()
        (files.directory / "router.json").write_text("{")

    async def steps(s: Session) -> None:
        await s.ready()
        assert s.status() == "running"
        assert "not ready (unknown)" in _reason(s, "router_vpn")
        s.app.action_start("router")
        await s.pilot.pause()
        assert isinstance(s.app.screen, MessageDialog)

    dashboard_test(tmp_path, monkeypatch, steps, prepare=prepare)
    with pytest.raises(VpnNodeBuilderError, match="Could not read"):
        RouterFiles(tmp_path / "my-nodes/.workspace/router").load()
