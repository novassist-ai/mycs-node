"""Make sure that VPN clients can always find a node.

The VPN profile of a user contains the address of the node. A cloud can give a
node a new IP address each time that the node starts. Thus, a new node must have
an IP address that does not change, or a name in a DNS zone of the user.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from vpn_node_builder.core.errors import VpnNodeBuilderError

DOMAIN_PATTERN = r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9][a-z0-9-]{0,61}[a-z0-9]"

# The recipes make a static IP address only together with the admin network.
STATIC_IP_VAR = "TF_VAR_configure_admin_network"
USE_ZONE_VAR = "TF_VAR_attach_dns_zone"
# Azure is not here, because it gives each node a name that does not change.
ZONE_VARS = {"aws": "TF_VAR_aws_dns_zone", "google": "TF_VAR_google_dns_zone"}


def address_problem(cloud: str, environ: Mapping[str, str]) -> str:
    """Tell why the address of a node is not permanent, or return an empty string."""
    zone_var = ZONE_VARS.get(cloud)
    if zone_var is None:
        return ""
    if _is_true(environ, USE_ZONE_VAR):
        zone = environ.get(zone_var, "")
        if re.fullmatch(DOMAIN_PATTERN, zone):
            return ""
        return f'{USE_ZONE_VAR} is true, but {zone_var} is not a correct DNS zone: "{zone}".'
    if _is_true(environ, STATIC_IP_VAR):
        return ""
    return "The node has no static IP address and no name in a DNS zone."


def require_permanent_address(cloud: str, environ: Mapping[str, str]) -> None:
    """Raise if VPN clients could lose the node after it starts again."""
    problem = address_problem(cloud, environ)
    if problem:
        raise VpnNodeBuilderError(
            f"{problem}\n\n"
            "VPN clients need an address that does not change. Set one of these in "
            "build-vars.sh, or in the deployment settings of the dashboard:\n"
            f"- A static IP address: {STATIC_IP_VAR}=true. This also makes an internal "
            "network for applications.\n"
            f"- A DNS zone in your {cloud} account: {USE_ZONE_VAR}=true and "
            f"{ZONE_VARS[cloud]}=<zone>."
        )


def _is_true(environ: Mapping[str, str], name: str) -> bool:
    return environ.get(name, "") in {"true", "1"}  # Terraform accepts these values.
