"""List the nodes, start and stop them, and connect to them."""

from __future__ import annotations

import fnmatch
from pathlib import Path

from rich.markup import escape

from vpn_node_builder.cloud.credentials import CloudSession
from vpn_node_builder.cloud.nodes import NodeRecord, list_nodes
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit
from vpn_node_builder.operations import router
from vpn_node_builder.operations.context import prepare_command_context
from vpn_node_builder.operations.deploy import DeployRequest, deploy
from vpn_node_builder.operations.deployment import open_deployment
from vpn_node_builder.operations.target import NodeTarget


def nodes_with_status() -> list[NodeRecord]:
    """Return all nodes of the workspace with their current state in the cloud."""
    ctx = prepare_command_context()
    return list_nodes(ctx.workspace.workspace_root, session=ctx.session, environ=ctx.environ)


def nodes_without_status(workspace_root: Path, environ: dict[str, str]) -> list[NodeRecord]:
    """Return all nodes of the workspace. This does not contact the cloud."""
    return list_nodes(
        workspace_root, session=CloudSession(), environ=environ, state_fn=lambda *_, **__: "..."
    )


def target_of(node: NodeRecord) -> NodeTarget:
    """Return the arguments that select ``node``."""
    return NodeTarget(node.node_type, node.cloud, node.region or None)


def stop(target: NodeTarget) -> None:
    """Stop the VM of a node."""
    deployment = open_deployment(target, "stop_node")
    node = deployment.read_node()
    router.release(deployment)
    state = deployment.vm_state(node)
    if state != "running":
        raise VpnNodeBuilderError(f'Cannot stop a node with the state "{state}".')
    emit(f'\n[green]Stopping "{escape(node.address)}"...[/green]')
    deployment.stop_vm(node)


def start(target: NodeTarget) -> None:
    """Start the VM of a node. Then deploy, because its address can change."""
    deployment = open_deployment(target, "start_node")
    node = deployment.read_node()
    # A tunnel that operates shows that the node is on. Then this function fails.
    router.release(deployment, only_without_tunnel=True)
    state = deployment.vm_state(node)
    if state != "stopped":
        raise VpnNodeBuilderError(f'Cannot start a node with the state "{state}".')
    emit(f'\n[green]Starting "{escape(node.address)}"...[/green]')
    deployment.start_vm(node)
    deploy(DeployRequest(target))


def ssh_host_for_address(address: str | None, instance_ip: str | None) -> str:
    """Return the host name for SSH.

    The names of ``*.mycs.appbricks.org`` contain an IP address. For these
    names, connect to the IP address of the VM.
    """
    addr = address or ""
    if fnmatch.fnmatch(addr, "*.mycs.appbricks.org"):
        return instance_ip or addr
    return addr or (instance_ip or "")


def ssh_command(target: NodeTarget) -> list[str]:
    """Return the SSH command for a node that is on. The caller must run it."""
    deployment = open_deployment(target, "ssh_node")
    node = deployment.read_node()
    if deployment.vm_state(node) != "running":
        raise VpnNodeBuilderError("Node is not running.")
    return [
        "ssh",
        "-o",
        "UserKnownHostsFile=/dev/null",
        "-o",
        "StrictHostKeyChecking=no",
        "-i",
        str(deployment.run_dir / f"{node.instance_name}-ssh-key.pem"),
        f"{node.ssh_user}@{ssh_host_for_address(node.address, node.instance_ip)}",
    ]
