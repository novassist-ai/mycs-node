"""Rules for the ``TF_VAR_vpn_type`` value of a ``vpnb`` deployment."""

from __future__ import annotations

from collections.abc import MutableMapping

from vpn_node_builder.core.errors import VpnNodeBuilderError

VPN_TYPE_VAR = "TF_VAR_vpn_type"
SUPPORTED_VPN_TYPES = ("ipsec", "ovpn")
DEFAULT_VPN_TYPE = "ipsec"

# The protocols of the script that hides VPN traffic. The most usual one is first.
TUNNEL_TYPES = (
    "udp_over_tcp",
    "udp_over_icmp",
    "udp_over_udp",
    "udp_over_udp_with_fec",
    "tcp_over_udp_with_fec",
)

_WIREGUARD_NAMES = {"wg", "wireguard"}


def apply_vpn_type(
    environ: MutableMapping[str, str],
    *,
    deployed_vpn_type: str | None = None,
) -> str:
    """Validate ``TF_VAR_vpn_type`` and set the default when it is empty.

    The recipes use WireGuard when the variable is not set, and they use IPsec
    for a value that they do not know. Thus, the CLI must always give the
    recipes a correct value.

    ``deployed_vpn_type`` is the ``cb_vpn_type`` output of a node that exists.
    """
    value = environ.get(VPN_TYPE_VAR, "").strip()
    if value in SUPPORTED_VPN_TYPES:
        environ[VPN_TYPE_VAR] = value
        return value
    if value.lower() in _WIREGUARD_NAMES:
        raise VpnNodeBuilderError(
            "vpnb does not support WireGuard deployments. "
            f"In build-vars.sh, set {VPN_TYPE_VAR} to 'ipsec' or 'ovpn'."
        )
    if value.lower() == "openvpn":
        raise VpnNodeBuilderError(
            f"'{value}' is not a correct value for {VPN_TYPE_VAR}. "
            "For OpenVPN, use 'ovpn'. Earlier vpnb releases deployed IPsec for "
            "this value. To keep IPsec on a node that exists, use 'ipsec'."
        )
    if value:
        raise VpnNodeBuilderError(
            f"'{value}' is not a correct value for {VPN_TYPE_VAR}. "
            "Use 'ipsec' or 'ovpn'."
        )
    if deployed_vpn_type == "wireguard":
        raise VpnNodeBuilderError(
            "This node uses WireGuard. vpnb does not support WireGuard "
            f"deployments. To change the VPN type of the node, set {VPN_TYPE_VAR} "
            "to 'ipsec' or 'ovpn' in build-vars.sh. To delete the node, use "
            "'vpnb destroy-node'."
        )
    environ[VPN_TYPE_VAR] = DEFAULT_VPN_TYPE
    return DEFAULT_VPN_TYPE
