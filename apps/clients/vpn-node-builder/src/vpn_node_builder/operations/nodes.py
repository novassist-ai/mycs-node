"""List the nodes, start and stop them, and connect to them."""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path

from vpn_node_builder.cloud.credentials import CloudSession
from vpn_node_builder.cloud.nodes import (
    NodeRecord,
    get_node_state,
    list_nodes,
    parse_node_from_output,
)
from vpn_node_builder.cloud.power import start_node, stop_node
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit
from vpn_node_builder.operations.context import (
    CommandContext,
    prepare_command_context,
    require_run_dir,
    resolve_deployment,
)
from vpn_node_builder.operations.deploy import DeployRequest, deploy
from vpn_node_builder.operations.target import NodeTarget


def nodes_with_status() -> list[NodeRecord]:
    """Return all nodes of the workspace with their current state in the cloud."""
    ctx = prepare_command_context()
    return list_nodes(ctx.workspace.workspace_root, session=ctx.session, environ=ctx.environ)


def nodes_without_status(workspace_root: Path, environ: dict[str, str]) -> list[NodeRecord]:
    """Return all nodes of the workspace. This does not contact the cloud."""
    return list_nodes(
        workspace_root, session=CloudSession(), environ=environ, state_fn=lambda *a, **k: "..."
    )


def target_of(node: NodeRecord) -> NodeTarget:
    return NodeTarget(node.node_type, node.cloud, node.region or None)


def _find_node(target: NodeTarget, command: str) -> tuple[CommandContext, NodeRecord, str]:
    """Return the node and its current state."""
    ctx = prepare_command_context()
    _, run_dir = resolve_deployment(
        ctx,
        node_type=target.node_type,
        cloud=target.cloud,
        region=target.region,
        command=command,
    )
    require_run_dir(run_dir)
    output_path = run_dir / "output.json"
    if not output_path.is_file():
        raise VpnNodeBuilderError("output.json not found for this deployment.")
    node = parse_node_from_output(
        output_path, workspace_root=ctx.workspace.workspace_root, environ=ctx.environ
    )
    state = get_node_state(
        node.cloud,
        node.region,
        node.managed_instance_id,
        session=ctx.session,
        environ=ctx.environ,
    )
    return ctx, node, state


def stop(target: NodeTarget) -> None:
    """Stop the VM of a node."""
    ctx, node, state = _find_node(target, "stop_node")
    if state != "running":
        raise VpnNodeBuilderError(f'Cannot stop a node with the state "{state}".')
    emit(f'\n[green]Stopping "{node.address}"...[/green]')
    stop_node(
        node.cloud,
        node.region,
        node.managed_instance_id,
        session=ctx.session,
        environ=ctx.environ,
    )


def start(target: NodeTarget) -> None:
    """Start the VM of a node. Then deploy, because its address can change."""
    ctx, node, state = _find_node(target, "start_node")
    if state != "stopped":
        raise VpnNodeBuilderError(f'Cannot start a node with the state "{state}".')
    emit(f'\n[green]Starting "{node.address}"...[/green]')
    start_node(
        node.cloud,
        node.region,
        node.managed_instance_id,
        session=ctx.session,
        environ=ctx.environ,
    )
    deploy(DeployRequest(target))


def ssh_host_for_address(address: str | None, instance_ip: str | None) -> str:
    """Choose SSH host the same way bash ``show-nodes`` does.

    IP-mapped DNS names matching ``*.mycs.appbricks.org`` connect via
    ``instance_ip``; everything else uses the displayed address.
    """
    addr = address or ""
    if fnmatch.fnmatch(addr, "*.mycs.appbricks.org"):
        return instance_ip or addr
    return addr or (instance_ip or "")


def ssh_command(target: NodeTarget) -> list[str]:
    """Return the SSH command for a node that is on. The caller must run it."""
    _, node, state = _find_node(target, "ssh_node")
    if state != "running":
        raise VpnNodeBuilderError("Node is not running.")
    output = json.loads(node.output_path.read_text(encoding="utf-8"))
    first = (output.get("cb_managed_instances", {}).get("value") or [{}])[0]
    key_file = node.output_path.parent / f"{first.get('name') or ''}-ssh-key.pem"
    return [
        "ssh",
        "-o",
        "UserKnownHostsFile=/dev/null",
        "-o",
        "StrictHostKeyChecking=no",
        "-i",
        str(key_file),
        f"{first.get('ssh_user') or ''}@{ssh_host_for_address(node.address, node.instance_ip)}",
    ]
