"""The actions of the dashboard, and the command that each action matches."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from vpn_node_builder.cloud.nodes import NodeRecord
from vpn_node_builder.core.vpn_type import DEFAULT_VPN_TYPE, VPN_TYPE_VAR
from vpn_node_builder.operations import router
from vpn_node_builder.operations.node_address import address_problem
from vpn_node_builder.operations.nodes import target_of


@dataclass(frozen=True)
class Action:
    """One line in the action list.

    ``Dashboard._do_<id>`` does the action. ``options`` are the names of the
    command options that the action can set. The node, and the trace output
    (``t`` key), apply to all actions. ``command`` is empty for an action that
    changes a file, because a user can edit the file without vpnb.
    """

    id: str
    label: str
    command: str
    options: tuple[str, ...] = ()
    # False for an action that can start during a different operation.
    exclusive: bool = True
    # False for an action that can start without the configuration files.
    needs_files: bool = True
    # The tooltip while the action is possible.
    hint: str = ""


_DEPLOY_OPTIONS = ("show", "clean", "init", "no_idle_shutdown", "dev")

NODE_ACTIONS = (
    Action("plan", "Show the plan", "deploy-node", ("show",)),
    Action("deploy", "Apply configuration changes", "deploy-node", _DEPLOY_OPTIONS),
    Action("download", "Download VPN configuration", "download-vpn-config", ("user", "password")),
    Action("router_vpn", "Configure the router VPN", "configure-router", ("user", "password")),
    Action("router_connect", "Connect the router", "connect-router"),
    Action("ssh", "Log in via SSH", "ssh-node", hint="SSH to the node to troubleshoot it."),
    Action("stop", "Stop the node", "stop-node"),
    Action("start", "Start the node", "start-node"),
    Action("tunnel", "Start a tunnel", "start-tunnel", ("tunnel_type",)),
    Action(
        "password",
        "Show administrator password",
        "show-nodes",
        exclusive=False,
        needs_files=False,
    ),
    Action("error", "Show the last error", "show-nodes", exclusive=False, needs_files=False),
    Action("upgrade", "Replace the VM, keep the data", "deploy-node", ("upgrade",)),
    Action("rebuild", "Rebuild the VM, delete the data", "deploy-node", ("rebuild",)),
    Action("reinit", "Initialize Terraform again", "reinit-node"),
    Action("destroy", "Destroy the node", "destroy-node"),
)

WORKSPACE_ACTIONS = (
    Action("new", "Deploy a new node", "deploy-node", _DEPLOY_OPTIONS),
    Action(
        "refresh",
        "Refresh the node status",
        "show-nodes",
        exclusive=False,
        needs_files=False,
    ),
    Action("credentials", "Cloud credentials", ""),
    Action("settings", "Deployment settings", ""),
    Action(
        "router", "Set up the router", "setup-router", ("address", "port", "lan", "restart")
    ),
    Action("router_status", "Show the router status", "show-router"),
    Action("router_disconnect", "Disconnect the router", "disconnect-router"),
    Action("router_remove", "Remove the router", "remove-router", ("force",)),
    Action("regions", "Show cloud regions", "show-regions"),
    Action("doctor", "Check the configuration", "doctor", needs_files=False),
    Action("init", "Create configuration files", "init", needs_files=False),
    Action("destroy_all", "Destroy all nodes and state", "destroy-all"),
)

ACTIONS = {action.id: action for action in (*NODE_ACTIONS, *WORKSPACE_ACTIONS)}

# The actions for a node whose first deployment did not succeed.
_PARTIAL_NODE_ACTIONS = {"plan", "deploy", "error", "reinit", "destroy"}

# These options have no place in the dashboard. It always asks for approval, and
# ``--use-existing-state`` is only to repair a project.
EXCLUDED_OPTIONS = {
    "destroy-all": {"yes"},
    "setup-router": {"yes"},
    "deploy-node": {"use_existing_state"},
}


NO_ADDRESS = "the deployment settings have no static IP address and no correct DNS zone"


def new_node_problem(clouds: Sequence[str], environ: Mapping[str, str]) -> str | None:
    """Tell why a new node is not possible in any of ``clouds``, or return None.

    ``clouds`` are the clouds that have credentials. If there are none, the user
    can still deploy a local VirtualBox node.
    """
    if clouds and all(address_problem(cloud, environ) for cloud in clouds):
        return NO_ADDRESS
    return None


def unavailable_reason(
    action: Action, node: NodeRecord, environ: Mapping[str, str]
) -> str | None:
    """Tell why ``node`` cannot do ``action`` now, or return None."""
    if not node.deployed and action.id not in _PARTIAL_NODE_ACTIONS:
        return "the deployment did not succeed"
    makes_vm = action.id == "rebuild" or (not node.deployed and action.id in {"plan", "deploy"})
    # A recipe that uses a different node ("node:cookbook:recipe") has no address of its own.
    if makes_vm and ":" not in node.node_type and address_problem(node.cloud, environ):
        return NO_ADDRESS
    running = node.state == "running"
    if action.id == "download":
        if node.vpn_type not in {"openvpn", "ipsec"}:
            return "no IPsec or OpenVPN"
        return None if running else "the node is not on"
    if action.id == "ssh":
        return None if running else "the node is not on"
    if action.id == "tunnel" and not node.has_masking:
        return "no traffic masking"
    if action.id == "password" and not node.root_passwd:
        return "no password"
    if action.id == "error" and not node.error:
        return "no error"
    return None


def router_node_problem(
    action: Action, node: NodeRecord, status: router.RouterStatus | None
) -> str | None:
    """Tell why the router cannot do ``action`` for ``node``, or return None."""
    if not node.deployed:
        return "the deployment did not succeed"
    if node.vpn_type != "ipsec":
        return "the router can use only IPsec nodes"
    if status is None:
        return router.NO_ROUTER
    if not status.is_ready:
        return f"the router is not ready ({status.state})"
    target = target_of(node)
    if action.id == "router_connect":
        # A rebuilt node can have the same address, but then vpnb removed its configuration.
        configured = status.node(target)
        if configured is None:
            return "the VPN of this node is not configured on the router"
        if status.is_active(target):
            return "the router is already connected to this node"
        if configured.address != node.address:
            return "the address of the node changed, configure the router VPN again"
    return None if node.state == "running" else "the node is not on"


def router_problem(
    action: Action,
    status: router.RouterStatus | None,
    nodes: Sequence[NodeRecord],
    environ: Mapping[str, str],
) -> str | None:
    """Tell why a router action of the workspace is not possible, or return None."""
    if action.id == "router":
        types = {node.vpn_type for node in nodes if node.vpn_type}
        if status is None and "ipsec" not in (types or {_new_vpn_type(environ)}):
            return "the router can use only IPsec nodes"
        return None
    if status is None:
        return router.NO_ROUTER
    if action.id == "router_disconnect":
        if status.state in {router.NOT_REACHABLE, router.SIGN_IN_FAILED}:
            return f"the router is {status.state}"
        if status.active is None:
            return "the router is not connected to a node"
    return None


def _new_vpn_type(environ: Mapping[str, str]) -> str:
    return environ.get(VPN_TYPE_VAR, "").strip() or DEFAULT_VPN_TYPE


def node_actions(node: NodeRecord) -> list[Action]:
    """Return the actions to show for ``node``.

    Show only one of stop and start, and show the error only if there is one.
    """
    hidden = {"stop" if node.state == "stopped" else "start"}
    if not node.error:
        hidden.add("error")
    if not node.deployed:
        hidden |= ACTIONS.keys() - _PARTIAL_NODE_ACTIONS
    return [action for action in NODE_ACTIONS if action.id not in hidden]
