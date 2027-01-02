"""Test the router operations with real OpenWrt systems in Docker.

These tests need Docker and the OpenWrt images. To run them:

    VPNB_OPENWRT_TESTS=1 pytest tests/test_router_openwrt.py

``openwrt/prepare.sh`` tells which parts are not real: strongSwan, the tunnel
interface and the installation of packages. Thus, no test sends VPN traffic.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.fake_tools import make_project
from tests.ipsec_profile import make_profile
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.operations import router
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.router.config import RouterSettings
from vpn_node_builder.router.ssh import RouterSignInFailed, _program

pytestmark = pytest.mark.skipif(
    not os.environ.get("VPNB_OPENWRT_TESTS"), reason="VPNB_OPENWRT_TESTS is not set"
)

COOKBOOK = Path(__file__).resolve().parents[4] / "cloud" / "cookbook"
EAST = NodeTarget("sandbox", "aws", "us-east-1")
WEST = NodeTarget("sandbox", "aws", "us-west-2")


class Router:
    def __init__(self, version: str) -> None:
        self.name = f"vpnb-test-{version}"
        self._docker("rm", "-f", self.name, check=False)
        self._docker(
            "run", "-d", "--privileged", "--restart=always", "--name", self.name,
            f"openwrt/rootfs:x86-64-{version}", "/sbin/init",
        )
        self.wait_for("ubus call network get_proto_handlers | grep -q static")
        self.address = self._docker(
            "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", self.name
        )
        self._install_ip()
        script = Path(__file__).with_name("openwrt") / "prepare.sh"
        self._docker("exec", "-i", self.name, "sh", "-s", self.address, text=script.read_text())
        self.wait_for("pidof dropbear && ip -4 addr show eth0 | grep -q 'inet '")

    def _install_ip(self) -> None:
        """Copy the ``ip`` program of this computer. It replaces the package ``ip-full``."""
        program = Path(shutil.which("ip") or "/sbin/ip").resolve()
        libraries = subprocess.run(
            ["ldd", str(program)], check=True, capture_output=True, text=True
        ).stdout
        files = [program, *(Path(w) for w in libraries.split() if w.startswith("/"))]
        self._docker("exec", self.name, "mkdir", "-p", "/usr/fake/lib")
        for file in files:
            self._docker("cp", "-L", str(file), f"{self.name}:/usr/fake/lib/{file.name}")
        loader = next(file.name for file in files if file.name.startswith("ld-"))
        command = f"/usr/fake/lib/{loader} --library-path /usr/fake/lib /usr/fake/lib/ip"
        self.sh(f"printf '#!/bin/sh\\nexec {command} \"$@\"\\n' > /usr/sbin/ip")
        self.sh("chmod +x /usr/sbin/ip")
        assert "iproute2" in self.sh("/usr/sbin/ip -V")

    def lan_route(self) -> str:
        """Return the way of the traffic of a LAN device to the internet."""
        return self.sh("ip route get 1.1.1.1 from 172.17.99.9 iif eth0 2>&1")

    @staticmethod
    def _docker(*args: str, text: str | None = None, check: bool = True) -> str:
        result = subprocess.run(
            ["docker", *args], input=text, check=check, capture_output=True, text=True
        )
        return result.stdout.strip()

    def sh(self, command: str) -> str:
        return self._docker("exec", self.name, "sh", "-c", command, check=False)

    def wait_for(self, command: str) -> None:
        for _ in range(60):
            if self.sh(f"({command}) >/dev/null 2>&1 && echo yes") == "yes":
                return
            time.sleep(0.5)
        raise AssertionError(f"{command}: {self.sh('logread | tail -n 30')}")

    def settings(self) -> str:
        return self.sh("uci show network; uci show firewall; ls /etc/init.d; cat /etc/rc.d/*ipsec")

    def rules(self) -> str:
        return self.sh("ip rule show")

    def delete(self) -> None:
        self._docker("rm", "-f", self.name, check=False)


@pytest.fixture(params=["21.02.7", "24.10.4", "25.12.0"])
def device(request: pytest.FixtureRequest) -> Iterator[Router]:
    found = Router(request.param)
    yield found
    found.delete()


def test_full_life_of_a_router(
    device: Router, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    project, environ = make_project(tmp_path, COOKBOOK)
    (tmp_path / "bin" / "ssh").unlink()  # Use the real one.
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(project)
    run_dirs = project / ".workspace" / "run" / "sandbox" / "aws"
    shutil.copytree(run_dirs / "us-east-1", run_dirs / "us-west-2")
    profile = make_profile(tmp_path)
    monkeypatch.setattr(router, "read_ipsec_profile", lambda *a, **k: profile)
    monkeypatch.setattr(router, "_wait_for_internet", lambda: None)
    monkeypatch.setattr(router, "RESTART_PAUSE_SECONDS", 3)
    before = device.settings()

    # The setup. An incorrect password changes nothing.
    settings = RouterSettings(device.address)
    key, is_new = router.check_host_key(settings)
    assert is_new
    with pytest.raises(RouterSignInFailed, match="did not accept the root password"):
        router.setup(settings, key, "wrong")
    assert not (project / ".workspace/router/router.json").exists()

    # It stops before it changes a package of the router.
    device.sh("echo 'Upgrading libopenssl on root from 1 to 2' > /usr/fake/plan")
    with pytest.raises(VpnNodeBuilderError, match="would change packages"):
        router.setup(settings, key, "secret")
    assert not device.sh("ls /usr/fake/installed 2>/dev/null")
    device.sh("rm /usr/fake/plan")

    # The key is there now. A password is not necessary.
    status = router.setup(settings, key, "")
    assert status.state == router.RESTART
    status = router.restart()
    assert status.state == router.READY, status
    assert "OpenWrt" in status.system
    assert list((project / ".workspace/router").glob("backup-*.tar.gz"))
    assert "default dev vpnb0 table 7667" in device.sh("ip route show table all")
    assert "lookup 7667" in device.rules()
    assert "501:" not in device.rules()
    # A second setup changes nothing.
    assert router.setup(settings, key, "").state == router.READY

    # Two nodes.
    for node in (EAST, WEST):
        router.configure(node, user="user1", password="pw")
    east = router.node_name("my-nodes", EAST)
    assert device.sh(f"ls -l /etc/swanctl/private/{east}.pem").startswith("-rw------- ")
    assert "BEGIN" in device.sh(f"cat /etc/swanctl/private/{east}.pem")
    router.connect(EAST)
    workspace = router._workspace()
    status = router.read_status(workspace)
    assert status.state == router.CONNECTED
    assert status.is_active(EAST)
    rules = device.rules()
    assert "500:" in rules and "501:" in rules and "502:" in rules
    firewall = device.sh("nft list ruleset 2>/dev/null; iptables -t nat -S 2>/dev/null")
    print(firewall if "172.16.31.253" not in firewall else "")
    assert "172.16.31.253" in firewall
    assert device.sh("pgrep -f 'router.sh watch'")
    device.sh("echo '1 00:00:00:00:00:01 172.17.99.9 mac *' > /tmp/dhcp.leases")

    # The checks of the connection. There is no real DNS server.
    capsys.readouterr()
    router.show_status()
    checks = capsys.readouterr().out
    print(checks)
    assert "Route into the tunnel: ok" in checks
    assert "DNS through the tunnel, 172.16.31.253: ok" in checks
    assert "1300 bytes: ok" in checks
    assert "Firewall, address of the tunnel: ok" in checks
    assert "Firewall, DNS of the LAN: ok" in checks
    assert "1.1.1.1 from 172.17.99.9 dev vpnb0" in " ".join(checks.split())
    assert "498:" not in device.rules()

    # The service starts the tunnel again.
    device.sh("rm /usr/fake/up")
    assert router.read_status(workspace).state == router.TUNNEL_DOWN
    device.wait_for("test -f /usr/fake/up")

    # The router connects again after a restart, and keeps the LAN rules.
    device.sh("rm /usr/fake/up; reboot")
    time.sleep(3)
    device.wait_for("test -f /usr/fake/up")
    device.wait_for("pidof dropbear && ip rule show | grep -q ^502:")
    assert "501:" in device.rules()
    assert router.read_status(workspace).is_active(EAST)

    # Also after a change of the node. The first tunnel took the route with it.
    router.connect(WEST)
    assert "dev vpnb0" in device.lan_route()
    status = router.read_status(workspace)
    assert status.is_active(WEST) and not status.is_active(EAST)

    # A node that does not answer: the LAN gets its normal connection again.
    device.sh("touch /usr/fake/no-answer")
    with pytest.raises(VpnNodeBuilderError, match="could not connect to the node"):
        router.connect(EAST)
    assert router.read_status(workspace).state == router.READY
    assert "501:" not in device.rules() and "502:" not in device.rules()
    device.sh("rm /usr/fake/no-answer")
    assert "vpnb0" not in device.lan_route()

    # A new configuration of the node that the router uses connects again.
    router.connect(WEST)
    router.configure(WEST, user="user1", password="pw")
    assert router.read_status(workspace).is_active(WEST)
    assert "dev vpnb0" in device.lan_route()
    assert device.sh("uci get firewall.vpnb_dns6.target") == "REJECT"

    # The computer of the user loses the connection while the router changes the node.
    shell = router._open(workspace)
    east_name = router.node_name("my-nodes", EAST)
    with shell._command_with_key() as command, subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as ssh:
        ssh.stdin.write(_program([["cmd_connect", east_name]]))
        ssh.stdin.close()
        ssh.stdout.readline()
        ssh.kill()
    device.wait_for(f"grep -q {east_name} /etc/vpnb/active && pgrep -f 'router.sh watch'")
    assert "dev vpnb0" in device.lan_route()

    # A firmware update keeps the network settings, but not the directory of vpnb.
    device.sh("mv /etc/vpnb /tmp/vpnb")
    assert router.read_status(workspace).state == router.NOT_SET_UP
    router.setup(settings, key, "")
    assert "502:" not in device.rules()
    device.sh("rm -rf /etc/vpnb; mv /tmp/vpnb /etc/vpnb; rm /etc/vpnb/active")

    # A DNS server that does not answer must not stop the LAN.
    device.sh("touch /usr/fake/no-dns")
    router.connect(WEST)
    assert "1.1.1.1" == device.sh("uci get firewall.vpnb_dns.dest_ip")
    device.sh("rm /usr/fake/no-dns")

    # Disconnect also removes the LAN rules that the network service leaves.
    router.connect(EAST)
    device.sh("ip rule add unreachable from 10.9.9.0/24 priority 502")
    assert "dev vpnb0" in device.lan_route()
    assert device.sh("uci get firewall.vpnb_dns.dest_ip") == "172.16.31.253"
    router.disconnect()
    assert "501:" not in device.rules() and "502:" not in device.rules()

    # An operation on the node disconnects the router first.
    router.connect(EAST)
    deployment = router.open_deployment(EAST, "destroy_node")
    router.release(deployment)
    assert router.read_status(workspace).state == router.READY
    router.forget(deployment)
    assert router.read_status(workspace).node(EAST) is None
    assert east not in device.sh("find /etc -name '*.pem' -o -name '*.conf'")

    # Remove everything.
    router.connect(WEST)
    router.remove()
    assert device.settings() == before
    assert "vpnb" not in device.sh("find /etc -name '*vpnb*'; cat /etc/dropbear/authorized_keys")
    assert router.read_status(workspace) is None
    assert "502:" not in device.rules()
