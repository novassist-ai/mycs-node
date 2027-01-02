"""Prepare the tunnel client that hides VPN traffic."""

from __future__ import annotations

import time

from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit
from vpn_node_builder.core.vpn_type import TUNNEL_TYPES
from vpn_node_builder.operations.deployment import open_deployment
from vpn_node_builder.operations.target import NodeTarget

# Maximum time to wait for a node that starts: 24 x 5 seconds.
START_CHECKS = 24
START_CHECK_SECONDS = 5


def prepare_tunnel(target: NodeTarget, tunnel_type: str | None) -> list[str]:
    """Start the node if necessary. Return the tunnel command.

    The command needs the terminal and runs until the user stops it. Thus, the
    caller must run it.
    """
    deployment = open_deployment(target, "start_tunnel")
    if tunnel_type not in TUNNEL_TYPES:
        problem = "Invalid tunnel type." if tunnel_type else "Please provide a tunnel type."
        raise VpnNodeBuilderError(f"{problem} Expected one of: {', '.join(TUNNEL_TYPES)}")
    node = deployment.read_node()
    if not node.has_masking:
        raise VpnNodeBuilderError("Node does not provide a VPN with a masking service.")
    tunnel_script = deployment.run_dir / "client_tunnel"
    if not tunnel_script.is_file():
        raise VpnNodeBuilderError(
            "The client tunnel script has not been retrieved. "
            'Run "vpnb download-vpn-config" for this node first.'
        )

    state = deployment.vm_state(node)
    if state == "stopped":
        emit("\n[green bold]Node is not running. Starting it...[/green bold]")
        deployment.start_vm(node)
        for _ in range(START_CHECKS):
            time.sleep(START_CHECK_SECONDS)
            state = deployment.vm_state(node)
            if state == "running":
                break
    if state != "running":
        raise VpnNodeBuilderError(f'Node is not running. Current state of node is "{state}".')
    return [str(tunnel_script), tunnel_type]
