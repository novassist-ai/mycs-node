"""Prepare the tunnel client that hides VPN traffic."""

from __future__ import annotations

import json
import time
from pathlib import Path

from vpn_node_builder.cloud.nodes import get_node_state
from vpn_node_builder.cloud.power import start_node
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit
from vpn_node_builder.operations.context import (
    prepare_command_context,
    require_run_dir,
    resolve_deployment,
)
from vpn_node_builder.operations.target import NodeTarget

TUNNEL_TYPES = frozenset(
    {
        "udp_over_tcp",
        "udp_over_icmp",
        "udp_over_udp",
        "udp_over_udp_with_fec",
        "tcp_over_udp_with_fec",
    }
)


def has_masking(output: dict) -> bool:
    """True when the node hides VPN traffic. The recipes use "true" and "yes"."""
    value = str((output.get("cb_vpn_masking_available") or {}).get("value") or "")
    return value.lower() in {"true", "yes"}


def prepare_tunnel(target: NodeTarget, tunnel_type: str | None) -> list[str]:
    """Start the node if necessary. Return the tunnel command.

    The command needs the terminal and runs until the user stops it. Thus, the
    caller must run it.
    """
    ctx = prepare_command_context()
    _, run_dir = resolve_deployment(
        ctx,
        node_type=target.node_type,
        cloud=target.cloud,
        region=target.region,
        command="start_tunnel",
    )
    if tunnel_type not in TUNNEL_TYPES:
        problem = "Invalid tunnel type." if tunnel_type else "Please provide a tunnel type."
        raise VpnNodeBuilderError(
            f"{problem} Expected one of: " + ", ".join(sorted(TUNNEL_TYPES))
        )
    require_run_dir(run_dir)
    output_path = run_dir / "output.json"
    if not output_path.is_file():
        raise VpnNodeBuilderError(
            "Deployment workspace path does not exist or is incomplete."
        )
    tunnel_script: Path = run_dir / "client_tunnel"
    if not tunnel_script.is_file():
        raise VpnNodeBuilderError(
            "The client tunnel script has not been retrieved. "
            'Run "vpnb download-vpn-config" for this node first.'
        )
    data = json.loads(output_path.read_text(encoding="utf-8"))
    if not has_masking(data):
        raise VpnNodeBuilderError("Node does not provide a VPN with a masking service.")

    first = (data.get("cb_managed_instances", {}).get("value") or [{}])[0]
    instance = (target.cloud, target.region or "", str(first.get("id") or ""))
    access = {"session": ctx.session, "environ": ctx.environ}
    state = get_node_state(*instance, **access)
    if state == "stopped":
        emit("\n[green bold]Node is not running. Starting it...[/green bold]")
        start_node(*instance, **access)
        for _ in range(24):
            time.sleep(5)
            state = get_node_state(*instance, **access)
            if state == "running":
                break
    if state != "running":
        raise VpnNodeBuilderError(
            f'Node is not running. Current state of node is "{state}".'
        )
    return [str(tunnel_script), tunnel_type]
