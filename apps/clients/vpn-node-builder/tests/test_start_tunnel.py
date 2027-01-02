from __future__ import annotations

from vpn_node_builder.core.node_output import has_masking
from vpn_node_builder.core.vpn_type import TUNNEL_TYPES


def test_masking_true_and_yes_accepted() -> None:
    for value in ("true", "yes", "TRUE", "Yes"):
        assert has_masking({"cb_vpn_masking_available": {"value": value}})
    assert not has_masking({"cb_vpn_masking_available": {"value": "no"}})
    assert not has_masking({})


def test_client_tunnel_types() -> None:
    assert "tcp_over_udp_with_fec" in TUNNEL_TYPES
