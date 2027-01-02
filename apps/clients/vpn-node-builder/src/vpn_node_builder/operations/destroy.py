"""Destroy nodes, destroy the workspace, and initialize a node again."""

from __future__ import annotations

import shutil
from dataclasses import dataclass

from rich.markup import escape

from vpn_node_builder.core.credentials import configured_clouds
from vpn_node_builder.core.debug import debug_detail, debug_step
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit
from vpn_node_builder.core.workspace import deployment_folder, iter_deployed_configs
from vpn_node_builder.operations.context import (
    CommandContext,
    load_input_vars,
    prepare_command_context,
    require_run_dir,
    resolve_deployment,
)
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.terraform.backend import (
    CLOUD_BACKEND,
    backend_state_exists,
    delete_backend_resources,
)
from vpn_node_builder.terraform.lifecycle import terraform_destroy, terraform_init
from vpn_node_builder.terraform.region import set_cloud_region

# Return values of :func:`destroy_deployment`.
DESTROYED = "destroyed"
MISSING_STATE = "missing-state"


def destroy_deployment(
    ctx: CommandContext,
    *,
    node_type: str,
    cloud: str,
    region: str | None,
) -> str:
    """Destroy a single deployed node (shared by ``destroy-node``/``destroy-all``).

    Returns ``DESTROYED`` normally, or ``MISSING_STATE`` when the remote state
    storage the node was initialized with no longer exists (in which case the
    stale local run directory is removed and no destroy is attempted).

    When state storage is present, runs ``terraform init -reconfigure`` before
    destroy so providers and backend wiring are current (e.g. after switching
    between Docker and native hosts).
    """
    validated, run_dir = resolve_deployment(
        ctx,
        node_type=node_type,
        cloud=cloud,
        region=region,
        command="destroy_node",
    )
    require_run_dir(run_dir)
    env = ctx.environ
    env["TF_VAR_cb_local_state_path"] = str(run_dir / "state")
    load_input_vars(run_dir, env)
    base_name = deployment_folder(validated.workspace, env)
    set_cloud_region(
        cloud,
        region,
        base_name=base_name,
        backend=validated.backend,
        session=ctx.session,
        environ=env,
    )
    exists = backend_state_exists(run_dir, environ=env, session=ctx.session)
    if exists is False:
        debug_step("remote state storage missing; removing stale local run dir")
        shutil.rmtree(run_dir, ignore_errors=True)
        return MISSING_STATE
    debug_step(f"init before destroy {node_type}/{cloud}/{region or '-'}")
    terraform_init(
        node_type=validated.node_type,
        cloud=cloud,
        region=region,
        base_name=base_name,
        template_dir=validated.template_dir,
        work_dir=run_dir,
        backend=validated.backend,
        session=ctx.session,
        environ=env,
    )
    debug_step(f"destroy {node_type}/{cloud}/{region or '-'}")
    debug_detail(f"TF_VAR_name={env.get('TF_VAR_name')} run_dir={run_dir}")
    terraform_destroy(
        template_dir=validated.template_dir,
        work_dir=run_dir,
        environ=env,
    )
    return DESTROYED


def destroy(target: NodeTarget) -> None:
    """Destroy one node."""
    status = destroy_deployment(
        prepare_command_context(),
        node_type=target.node_type,
        cloud=target.cloud,
        region=target.region,
    )
    if status == MISSING_STATE:
        emit(
            "[yellow]Remote state storage no longer exists; nothing to "
            "destroy. Removed the stale local deployment directory (any "
            "leftover cloud resources must be cleaned up manually).[/yellow]"
        )
    else:
        emit("[green]Destroy completed.[/green]")


def reinit(target: NodeTarget) -> None:
    """Initialize Terraform again for a node that exists."""
    ctx = prepare_command_context()
    validated, run_dir = resolve_deployment(
        ctx,
        node_type=target.node_type,
        cloud=target.cloud,
        region=target.region,
        command="reinit_node",
    )
    require_run_dir(run_dir)
    env = ctx.environ
    env["TF_VAR_cb_local_state_path"] = str(run_dir / "state")
    env["TF_VAR_idle_action"] = ""
    base_name = deployment_folder(validated.workspace, env)
    set_cloud_region(
        target.cloud,
        target.region,
        base_name=base_name,
        backend=validated.backend,
        session=ctx.session,
        environ=env,
    )
    terraform_init(
        node_type=validated.node_type,
        cloud=target.cloud,
        region=target.region,
        base_name=base_name,
        template_dir=validated.template_dir,
        work_dir=run_dir,
        backend=validated.backend,
        session=ctx.session,
        environ=env,
    )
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
    lines = [f"  - node: {node.label}" for node in plan.nodes]
    if plan.state_targets:
        lines.append("  - state buckets:")
        for cloud, region in plan.state_targets:
            lines.append(f"      {cloud}" + (f"/{region}" if region else ""))
    return "\n".join(lines)


def destroy_all(plan: DestroyAllPlan) -> None:
    """Destroy all nodes of ``plan``, and then delete the state storage."""
    ctx = prepare_command_context()
    failures: list[str] = []
    for node in plan.nodes:
        label = node.label
        emit(f"\n[bold]Destroying {label}...[/bold]")
        try:
            # Fresh context per node so per-node env vars do not leak.
            node_ctx = prepare_command_context()
            status = destroy_deployment(
                node_ctx, node_type=node.node_type, cloud=node.cloud, region=node.region
            )
            if status == MISSING_STATE:
                emit(
                    f"[yellow]{label}: remote state already gone; skipped "
                    f"(removed stale local directory).[/yellow]"
                )
            else:
                emit(f"[green]Destroyed {label}.[/green]")
        except VpnNodeBuilderError as exc:
            failures.append(f"{label}: {exc}")
            emit(f"[red]Failed to destroy {label}: {escape(str(exc))}[/red]")

    if failures:
        emit(
            "\n[red]Some nodes failed to destroy; leaving state buckets "
            "in place so they can be retried:[/red]"
        )
        for failure in failures:
            emit(f"  - {failure}", markup=False)
        raise VpnNodeBuilderError(f"{len(failures)} of {len(plan.nodes)} nodes remain.")

    emit("\n[bold]Deleting workspace state buckets...[/bold]")
    for cloud, region in plan.state_targets:
        backend = CLOUD_BACKEND[cloud]
        label = f"{cloud}" + (f"/{region}" if region else "")
        debug_step(f"delete state storage for {label}")
        try:
            deleted = delete_backend_resources(
                backend,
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

    emit("\n[green]destroy-all completed.[/green]")
