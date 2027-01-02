"""Destroy nodes, destroy the workspace, and initialize a node again."""

from __future__ import annotations

import shutil
from dataclasses import dataclass

from rich.markup import escape

from vpn_node_builder.core.credentials import configured_clouds
from vpn_node_builder.core.debug import debug_step
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit
from vpn_node_builder.core.workspace import deployment_folder, iter_deployed_configs
from vpn_node_builder.operations import router
from vpn_node_builder.operations.context import load_input_vars, prepare_command_context
from vpn_node_builder.operations.deployment import open_deployment
from vpn_node_builder.operations.target import NodeTarget, path_label
from vpn_node_builder.terraform.backend import (
    CLOUD_BACKEND,
    backend_state_exists,
    delete_backend_resources,
)
from vpn_node_builder.terraform.lifecycle import terraform_destroy


def destroy_deployment(target: NodeTarget) -> bool:
    """Destroy one node. Return False if its remote state no longer exists.

    With no state, Terraform cannot destroy the node. Then this function only
    removes the local directory of the node.

    Terraform initializes again first, because the providers and the state
    settings can be old. For example, they are old after a change between the
    Docker and the native ``vpnb``.
    """
    deployment = open_deployment(target, "destroy_node")
    deployment.require_run_dir()
    router.release(deployment)
    load_input_vars(deployment.run_dir, deployment.environ)
    deployment.set_region()
    exists = backend_state_exists(
        deployment.run_dir, environ=deployment.environ, session=deployment.session
    )
    if exists is False:  # None tells that the check was not possible.
        debug_step("remote state storage missing; removing stale local run dir")
        shutil.rmtree(deployment.run_dir, ignore_errors=True)
        router.forget(deployment)
        return False
    debug_step(f"init and destroy {target.label}")
    deployment.init_terraform()
    deployment.require_own_state()
    terraform_destroy(
        template_dir=deployment.recipe.template_dir,
        work_dir=deployment.run_dir,
        environ=deployment.environ,
    )
    router.forget(deployment)
    return True


def destroy(target: NodeTarget) -> None:
    """Destroy one node."""
    if destroy_deployment(target):
        emit("[green]Destroy completed.[/green]")
    else:
        emit(
            "[yellow]Remote state storage no longer exists; nothing to "
            "destroy. Removed the stale local deployment directory (any "
            "leftover cloud resources must be cleaned up manually).[/yellow]"
        )


def reinit(target: NodeTarget) -> None:
    """Initialize Terraform again for a node that exists."""
    deployment = open_deployment(target, "reinit_node")
    deployment.require_run_dir()
    deployment.environ["TF_VAR_idle_action"] = ""
    deployment.set_region()
    deployment.init_terraform()
    emit("[green]Reinit completed.[/green]")


@dataclass(frozen=True)
class DestroyAllPlan:
    """Everything that ``destroy-all`` will delete."""

    base_name: str
    nodes: tuple[NodeTarget, ...]
    state_targets: tuple[tuple[str, str | None], ...]


def plan_destroy_all() -> DestroyAllPlan:
    """Find the nodes and the state storage of the workspace."""
    ctx = prepare_command_context()
    configs = iter_deployed_configs(ctx.workspace.workspace_root, ctx.environ)
    clouds = configured_clouds(ctx.environ)
    # State buckets are region-bound, so remove one per (cloud, region)
    # among the configured clouds that were actually deployed.
    state_targets = sorted(
        {
            (cloud, region)
            for _, cloud, region in configs
            if cloud in clouds and cloud in CLOUD_BACKEND
        }
    )
    return DestroyAllPlan(
        base_name=deployment_folder(ctx.workspace, ctx.environ),
        nodes=tuple(NodeTarget(*config) for config in configs),
        state_targets=tuple(state_targets),
    )


def describe_destroy_all(plan: DestroyAllPlan) -> str:
    """Return the list that the user must approve."""
    lines = [f"  - node: {node.label}" for node in plan.nodes]
    if plan.state_targets:
        lines.append("  - state buckets:")
        lines.extend(f"      {path_label(*state)}" for state in plan.state_targets)
    return "\n".join(lines)


def destroy_all(plan: DestroyAllPlan) -> None:
    """Destroy all nodes of ``plan``, and then delete the state storage.

    After a failure, continue with the other nodes, but keep the state storage.
    Without the state, Terraform cannot destroy the nodes that remain.
    """
    failures: list[str] = []
    for node in plan.nodes:
        emit(f"\n[bold]Destroying {node.label}...[/bold]")
        try:
            if destroy_deployment(node):
                emit(f"[green]Destroyed {node.label}.[/green]")
            else:
                emit(
                    f"[yellow]{node.label}: remote state already gone; skipped "
                    f"(removed stale local directory).[/yellow]"
                )
        except VpnNodeBuilderError as exc:
            failures.append(f"{node.label}: {exc}")
            emit(f"[red]Failed to destroy {node.label}: {escape(str(exc))}[/red]")

    if failures:
        emit(
            "\n[red]Some nodes failed to destroy; leaving state buckets "
            "in place so they can be retried:[/red]"
        )
        for failure in failures:
            emit(f"  - {failure}", markup=False)
        raise VpnNodeBuilderError(f"{len(failures)} of {len(plan.nodes)} nodes remain.")

    _delete_state_storage(plan)
    emit("\n[green]destroy-all completed.[/green]")


def _delete_state_storage(plan: DestroyAllPlan) -> None:
    """Delete the state storage. A problem here does not stop ``destroy-all``."""
    emit("\n[bold]Deleting workspace state buckets...[/bold]")
    ctx = prepare_command_context()
    for cloud, region in plan.state_targets:
        label = path_label(cloud, region)
        debug_step(f"delete state storage for {label}")
        try:
            deleted = delete_backend_resources(
                CLOUD_BACKEND[cloud],
                base_name=plan.base_name,
                region=region,
                environ=ctx.environ,
                session=ctx.session,
            )
        except VpnNodeBuilderError as exc:
            emit(
                f"[yellow]Could not delete state bucket for {label}: {escape(str(exc))}[/yellow]"
            )
            continue
        if deleted:
            emit(f"[green]Deleted state storage: {deleted}[/green]")
        else:
            emit(f"[yellow]No state storage found for {label}.[/yellow]")
