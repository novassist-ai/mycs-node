"""The usage text that goes before an argument error."""

from __future__ import annotations

from dataclasses import dataclass

from vpn_node_builder.core.vpn_type import TUNNEL_TYPES
from vpn_node_builder.core.workspace import PLACEHOLDER_CLOUD, PLACEHOLDER_NODE_TYPE


@dataclass(frozen=True)
class _Usage:
    """One command: what it does, and its options with their descriptions."""

    summary: str
    options: tuple[tuple[str, str], ...]

    def text(self, command: str, node_type: str, cloud: str) -> str:
        options = (*self.options, ("-d|--debug", "Enable trace output"))
        synopsis = " ".join(f"[{option}]" for option, _ in options)
        width = max(len(option) for option, _ in options)
        lines = [f"  {option:<{width}}  {description}" for option, description in options]
        return (
            f"\nUSAGE: vpnb {command} {node_type} {cloud} {synopsis}\n\n"
            f"  {self.summary}\n\n" + "\n".join(lines) + "\n"
        )


_REGION = ("-r|--region <REGION>", "The region where the node is deployed")

_USAGE = {
    "deploy_node": _Usage(
        "This CLI command creates a node in the given region.",
        (
            ("-r|--region <REGION>", "The region to create the server in"),
            ("-c|--clean", "Clean the Terraform workspace context before deploying"),
            ("-i|--init", "Re-initialize Terraform workspace context before deploying"),
            ("-u|--upgrade", "Rebuild the bastion VM (keeps the data store volume)"),
            ("-b|--rebuild", "Rebuild the bastion VM and replace its data store volume"),
            ("-a|--no-idle-shutdown", "Do not shut down the node when idle"),
            ("-s|--show", "Show cloud resources to be created or changed but do not deploy"),
        ),
    ),
    "reinit_node": _Usage(
        "This CLI command reinitializes the remote state of a node in the given region.",
        (_REGION,),
    ),
    "destroy_node": _Usage(
        "This CLI command destroys a node that has been deployed to the given region.",
        (_REGION,),
    ),
    "download_vpn_config": _Usage(
        "This CLI command downloads the VPN client configuration from a node.",
        (
            _REGION,
            ("-u|--user <USERNAME>", "The name of the VPN user"),
            ("-p|--password <PASSWORD>", "The password of the VPN user"),
        ),
    ),
    "start_tunnel": _Usage(
        "This CLI command starts tunnel services which obfuscate VPN traffic to a node.",
        (_REGION, ("-t|--type <TUNNEL_TYPE>", f"One of: {', '.join(TUNNEL_TYPES)}")),
    ),
    "start_node": _Usage("This CLI command starts a node that is off.", (_REGION,)),
    "stop_node": _Usage("This CLI command stops a node that is on.", (_REGION,)),
    "configure_router": _Usage(
        "This CLI command installs the VPN of an IPsec node on the router.",
        (
            _REGION,
            ("-u|--user <USERNAME>", "The name of the VPN user"),
            ("-p|--password <PASSWORD>", "The password of the VPN user"),
        ),
    ),
    "connect_router": _Usage(
        "This CLI command connects the router to a node.", (_REGION,)
    ),
    "ssh_node": _Usage("This CLI command connects to a node with SSH.", (_REGION,)),
}


def usage_for(
    command: str,
    *,
    node_type: str = PLACEHOLDER_NODE_TYPE,
    cloud: str = PLACEHOLDER_CLOUD,
) -> str:
    """Return the usage of ``command``, for example ``deploy_node``."""
    usage = _USAGE.get(command)
    return usage.text(command.replace("_", "-"), node_type, cloud) if usage else ""
