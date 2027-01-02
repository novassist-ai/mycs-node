from __future__ import annotations

import pytest

from vpn_node_builder.operations.nodes import ssh_host_for_address


@pytest.mark.parametrize("domain", ["sslip.io", "mycs.appbricks.org"])
def test_ssh_host_uses_instance_ip_for_a_name_with_an_ip_address(domain: str) -> None:
    assert ssh_host_for_address(f"1-2-3-4.{domain}", "192.0.2.1") == "192.0.2.1"


def test_ssh_host_uses_address_for_other_hostnames() -> None:
    assert ssh_host_for_address("node.example.com", "1.2.3.4") == "node.example.com"
    assert ssh_host_for_address("bastion.mycs.example.com", "1.2.3.4") == (
        "bastion.mycs.example.com"
    )
    assert ssh_host_for_address(None, "1.2.3.4") == "1.2.3.4"
