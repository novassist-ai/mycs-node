"""The actions of the dashboard, and the command that each action matches."""

from __future__ import annotations

from dataclasses import dataclass

from vpn_node_builder.cloud.nodes import NodeRecord


@dataclass(frozen=True)
class Action:
    """One line in the action list.

    ``options`` are the names of the command options that the action can set.
    The node, and the trace output (``t`` key), apply to all actions.
    """

    id: str
    label: str
    command: str
    options: tuple[str, ...] = ()


_DEPLOY_OPTIONS = ("show", "clean", "init", "no_idle_shutdown", "dev")

NODE_ACTIONS = (
    Action("plan", "Show the plan", "deploy-node", ("show",)),
    Action("deploy", "Apply configuration changes", "deploy-node", _DEPLOY_OPTIONS),
    Action("download", "Download VPN configuration", "download-vpn-config", ("user", "password")),
    Action("ssh", "Connect with SSH", "ssh-node"),
    Action("stop", "Stop the node", "stop-node"),
    Action("start", "Start the node", "start-node"),
    Action("tunnel", "Start a tunnel", "start-tunnel", ("tunnel_type",)),
    Action("password", "Show administrator password", "show-nodes"),
    Action("upgrade", "Replace the VM, keep the data", "deploy-node", ("upgrade",)),
    Action("rebuild", "Rebuild the VM, delete the data", "deploy-node", ("rebuild",)),
    Action("reinit", "Initialize Terraform again", "reinit-node"),
    Action("destroy", "Destroy the node", "destroy-node"),
)

WORKSPACE_ACTIONS = (
    Action("new", "Deploy a new node", "deploy-node", _DEPLOY_OPTIONS),
    Action("refresh", "Refresh the node status", "show-nodes"),
    Action("regions", "Show cloud regions", "show-regions"),
    Action("doctor", "Check the configuration", "doctor"),
    Action("init", "Create configuration files", "init"),
    Action("destroy_all", "Destroy all nodes and state", "destroy-all"),
)

# These options have no place in the dashboard, which always asks for approval.
EXCLUDED_OPTIONS = {"destroy-all": {"yes"}}


def unavailable_reason(action: Action, node: NodeRecord, *, masking: bool) -> str | None:
    """Tell why ``node`` cannot do ``action`` now, or return None."""
    running = node.state == "running"
    if action.id == "download":
        if node.vpn_type not in {"openvpn", "ipsec"}:
            return "no IPsec or OpenVPN"
        return None if running else "node is not on"
    if action.id == "ssh":
        return None if running else "node is not on"
    if action.id == "tunnel" and not masking:
        return "no traffic masking"
    if action.id == "password" and not node.root_passwd:
        return "no password"
    return None


def node_actions(node: NodeRecord) -> list[Action]:
    """Show only one of stop and start."""
    hidden = "stop" if node.state == "stopped" else "start"
    return [action for action in NODE_ACTIONS if action.id != hidden]
