from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.operations import vpn_config as dl
from vpn_node_builder.operations.deployment import Deployment
from vpn_node_builder.operations.target import NodeTarget

NODE = NodeTarget("sandbox", "aws", "us-east-1")


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch):
    """HTTP server that answers with ``statuses`` in order; the last one repeats."""
    monkeypatch.setattr(dl, "RETRY_SECONDS", 0.01)
    state = SimpleNamespace(statuses=[200], count=0, url="")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            status = state.statuses[min(state.count, len(state.statuses) - 1)]
            state.count += 1
            if status == 0:  # close the connection with no answer
                return
            self.send_response(status)
            self.end_headers()
            self.wfile.write(b"config")

        def log_message(self, *args: object) -> None:
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{httpd.server_port}/file"
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield state
    httpd.shutdown()
    httpd.server_close()


def _get(url: str, dest: Path, wait: float = 5) -> None:
    dl._download(
        url,
        dest,
        user="user1",
        password="pw",
        skip_ssl=False,
        deadline=time.monotonic() + wait,
    )


def test_waits_for_a_node_that_starts(server, tmp_path: Path) -> None:
    server.statuses = [0, 503, 404, 403, 200]
    _get(server.url, tmp_path / "f")
    assert (tmp_path / "f").read_bytes() == b"config"
    assert server.count == 5


def test_incorrect_password_stops_immediately(server, tmp_path: Path) -> None:
    server.statuses = [401]
    dest = tmp_path / "f"
    dest.write_text("old")
    with pytest.raises(VpnNodeBuilderError, match="did not accept the password of user 'user1'"):
        _get(server.url, dest)
    assert server.count == 1
    assert dest.read_text() == "old"


def test_stops_at_the_deadline(server, tmp_path: Path) -> None:
    server.statuses = [404]
    with pytest.raises(VpnNodeBuilderError, match="HTTP 404"):
        _get(server.url, tmp_path / "f", wait=0.1)
    assert server.count > 1
    assert not (tmp_path / "f").exists()


def _download_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, vpn_type: str) -> list[str]:
    """Download the files of a node of the project "proj". Return their names."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "output.json").write_text(
        json.dumps(
            {
                "cb_vpn_type": {"value": vpn_type},
                "cb_vpc_name": {"value": "n"},
                "cb_vpn_masking_available": {"value": "yes"},
                "cb_managed_instances": {"value": [{"public_ip": "192.0.2.1"}]},
            }
        )
    )
    recipe = SimpleNamespace(workspace=SimpleNamespace(working_dir=tmp_path))
    deployment = Deployment(NODE, recipe, run_dir, {"VPNB_WORKSPACE_NAME": "proj"}, None)
    monkeypatch.setattr(dl, "open_deployment", lambda *a: deployment)
    monkeypatch.setattr(dl.platform, "system", lambda: "Linux")
    monkeypatch.setattr(dl.subprocess, "run", lambda *a, **k: None)
    names: list[str] = []

    def fake(url: str, dest: Path, **k: object) -> None:
        names.append(url.rsplit("/", 1)[1])
        dest.write_text("x")

    monkeypatch.setattr(dl, "_download", fake)
    dl.download_vpn_config(NODE, user="user1", password="pw")
    return names


@pytest.mark.parametrize("vpn_type", ["openvpn", "ipsec"])
def test_macos_launcher_opens_only_the_ipsec_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys, vpn_type: str
) -> None:
    request = tmp_path / "request"
    monkeypatch.setenv(dl.OPEN_REQUEST_ENV, str(request))
    _download_all(tmp_path, monkeypatch, vpn_type)
    is_profile = vpn_type == "ipsec"
    assert request.exists() == is_profile
    assert ("Device Management" in capsys.readouterr().out) == is_profile
    if is_profile:
        assert request.read_text() == "configs/n/proj-aws-us-east-1.mobileconfig"


@pytest.mark.parametrize(("vpn_type", "tunnel"), [("openvpn", True), ("ipsec", False)])
def test_client_tunnel_is_only_for_openvpn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, vpn_type: str, tunnel: bool
) -> None:
    monkeypatch.delenv(dl.OPEN_REQUEST_ENV, raising=False)
    names = _download_all(tmp_path, monkeypatch, vpn_type)
    config = "proj-aws-us-east-1"
    assert names == (
        ["client_tunnel", "openvpn-config.tunnelblick.zip", f"{config}.ovpn"]
        if tunnel
        else [f"{config}.mobileconfig", "user1.p12"]
    )
