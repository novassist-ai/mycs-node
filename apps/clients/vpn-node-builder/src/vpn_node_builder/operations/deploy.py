"""Create or update a node, or show the plan."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from vpn_node_builder.core.debug import debug_detail, debug_step
from vpn_node_builder.core.environment import source_shell_files
from vpn_node_builder.core.output import emit
from vpn_node_builder.core.vpn_type import VPN_TYPE_VAR, apply_vpn_type
from vpn_node_builder.core.workspace import deployment_folder
from vpn_node_builder.operations.context import prepare_command_context, resolve_deployment
from vpn_node_builder.operations.target import NodeTarget, command_line
from vpn_node_builder.terraform.lifecycle import (
    has_other_providers,
    has_remote_modules,
    resources_to_replace,
    terraform_apply,
    terraform_init,
    terraform_plan,
)
from vpn_node_builder.terraform.region import set_cloud_region


@dataclass(frozen=True)
class DeployRequest:
    """The arguments of ``vpnb deploy-node``."""

    target: NodeTarget
    clean: bool = False
    init: bool = False
    upgrade: bool = False
    rebuild: bool = False
    no_idle_shutdown: bool = False
    show: bool = False
    dev: bool = False

    def command(self, *, debug: bool = False) -> str:
        flags = {
            "-c": self.clean,
            "-i": self.init,
            "-u": self.upgrade,
            "-b": self.rebuild,
            "-a": self.no_idle_shutdown,
            "-s": self.show,
            "--dev": self.dev,
        }
        options = [flag for flag, enabled in flags.items() if enabled]
        return command_line("deploy-node", self.target, options, debug=debug)


def _write_dependent_inputs(
    *,
    run_dir: Path,
    workspace_root: Path,
    input_node: str,
    input_node_cloud: str,
    region: str | None,
    environ: dict[str, str],
    verbose: bool,
) -> None:
    input_vars = run_dir / "input-vars.sh"
    lines = [f"# inputs from node '{input_node}'"]
    if region:
        output_file = (
            workspace_root / input_node / input_node_cloud / region / "output.json"
        )
    else:
        output_file = workspace_root / input_node / input_node_cloud / "output.json"
    if output_file.is_file():
        data = json.loads(output_file.read_text(encoding="utf-8"))
        for name, entry in data.items():
            val = entry.get("value") if isinstance(entry, dict) else entry
            # Escape single quotes for shell-safe export
            rendered = str(val).replace("'", "'\"'\"'")
            lines.append(f"export TF_VAR_{name}='{rendered}'")
            if verbose:
                emit(f"  [bold]{name}[/bold] = \"{val}\"")
    input_vars.write_text("\n".join(lines) + "\n", encoding="utf-8")
    environ.update(source_shell_files([input_vars], environ=environ))


def deploy(request: DeployRequest) -> None:
    """Create or update the node, or only show the plan."""
    target = request.target
    debug_step("prepare workspace and environment")
    ctx = prepare_command_context()
    validated, run_dir = resolve_deployment(
        ctx,
        node_type=target.node_type,
        cloud=target.cloud,
        region=target.region,
        command="deploy_node",
    )
    env = ctx.environ
    output_json = run_dir / "output.json"
    deployed: dict = {}
    if output_json.is_file():
        deployed = json.loads(output_json.read_text(encoding="utf-8"))
    apply_vpn_type(
        env,
        deployed_vpn_type=(deployed.get("cb_vpn_type") or {}).get("value"),
    )
    debug_detail(f"{VPN_TYPE_VAR}={env[VPN_TYPE_VAR]}")

    run_dir.mkdir(parents=True, exist_ok=True)
    base_name = deployment_folder(validated.workspace, env)
    debug_detail(
        f"workspace={base_name} backend={validated.backend} "
        f"run_dir={run_dir} name={env.get('TF_VAR_name', '(pending)')}"
    )
    env["TF_VAR_cb_local_state_path"] = str(run_dir / "state")

    if request.no_idle_shutdown:
        env["TF_VAR_idle_action"] = ""
    else:
        if deployed:
            idle = deployed.get("cb_idle_action", {}).get("value", "shutdown")
            env["TF_VAR_idle_action"] = str(idle if idle not in (None, "null") else "shutdown")
        else:
            env["TF_VAR_idle_action"] = "shutdown"

    if validated.input_node and validated.input_node_cloud:
        if request.dev:
            emit(
                f"\n[green bold]Deploying recipe with inputs from node "
                f"'{validated.input_node}'...[/green bold]\n"
            )
        debug_step(
            f"load dependent inputs from "
            f"{validated.input_node}/{validated.input_node_cloud}"
        )
        _write_dependent_inputs(
            run_dir=run_dir,
            workspace_root=validated.workspace.workspace_root,
            input_node=validated.input_node,
            input_node_cloud=validated.input_node_cloud,
            region=target.region,
            environ=env,
            verbose=request.dev,
        )

    debug_step(f"set cloud region ({target.cloud}/{target.region or '-'})")
    set_cloud_region(
        target.cloud,
        target.region,
        base_name=base_name,
        backend=validated.backend,
        session=ctx.session,
        environ=env,
    )
    debug_detail(f"TF_VAR_name={env.get('TF_VAR_name')}")

    tf_dir = run_dir / ".terraform"
    if request.clean:
        debug_step("clean terraform workspace context")
        for path in run_dir.glob(".terraform*"):
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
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
    elif (
        request.init
        or not tf_dir.exists()
        or has_remote_modules(tf_dir)
        or has_other_providers(validated.template_dir, tf_dir)
    ):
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
    else:
        debug_detail("skipping terraform init (.terraform already present)")

    replace: list[str] = []
    if request.rebuild or request.upgrade:
        replace = resources_to_replace(
            validated.template_dir, target.cloud, include_data_store=request.rebuild
        )
        debug_detail(f"replace: {', '.join(replace)}")

    if validated.input_node:
        env.pop("TF_VAR_name", None)

    if request.show:
        terraform_plan(
            template_dir=validated.template_dir,
            work_dir=run_dir,
            environ=env,
            replace=replace,
        )
        return

    output_path = terraform_apply(
        template_dir=validated.template_dir,
        work_dir=run_dir,
        environ=env,
        replace=replace,
    )
    data = json.loads(output_path.read_text(encoding="utf-8"))
    node_description = data.get("cb_node_description", {}).get("value") or ""
    instances = data.get("cb_managed_instances", {}).get("value") or []
    bastion_description = ""
    if instances:
        bastion_description = str(instances[0].get("description") or "")
    emit(f"\n{node_description}\n\n{bastion_description}")
