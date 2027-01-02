"""Create or update a node, or show the plan."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Any

from vpn_node_builder.core.debug import debug_detail, debug_step
from vpn_node_builder.core.environment import source_shell_files
from vpn_node_builder.core.node_output import (
    OUTPUT_FILENAME,
    first_instance,
    output_text,
    output_value,
    read_node_output,
)
from vpn_node_builder.core.output import emit
from vpn_node_builder.core.vpn_type import VPN_TYPE_VAR, apply_vpn_type
from vpn_node_builder.operations import router
from vpn_node_builder.operations.context import INPUT_VARS_FILENAME
from vpn_node_builder.operations.deployment import Deployment, open_deployment
from vpn_node_builder.operations.node_address import address_problem, require_permanent_address
from vpn_node_builder.operations.target import NodeTarget, command_line, path_label
from vpn_node_builder.terraform.lifecycle import (
    has_other_providers,
    has_remote_modules,
    resources_to_replace,
    terraform_apply,
    terraform_plan,
)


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
    use_existing_state: bool = False
    dev: bool = False

    def command(self, *, debug: bool = False) -> str:
        """Return the direct command that does the same."""
        flags = {
            "-c": self.clean,
            "-i": self.init,
            "-u": self.upgrade,
            "-b": self.rebuild,
            "-a": self.no_idle_shutdown,
            "-s": self.show,
            "--use-existing-state": self.use_existing_state,
            "--dev": self.dev,
        }
        options = [flag for flag, enabled in flags.items() if enabled]
        return command_line("deploy-node", self.target, options, debug=debug)


def deploy(request: DeployRequest) -> None:
    """Create or update the node, or only show the plan."""
    debug_step("prepare workspace and environment")
    deployment = open_deployment(request.target, "deploy_node")
    recipe, run_dir, environ = deployment.recipe, deployment.run_dir, deployment.environ

    path = deployment.output_path
    deployed = read_node_output(path) if path.is_file() else {}
    apply_vpn_type(environ, deployed_vpn_type=output_value(deployed, "cb_vpn_type"))
    debug_detail(f"{VPN_TYPE_VAR}={environ[VPN_TYPE_VAR]}")
    environ["TF_VAR_idle_action"] = _idle_action(request, deployed)
    if not recipe.input_node:
        _check_address(request, environ, is_new=not deployed)

    if deployed and not request.show:
        router.release(deployment)
    run_dir.mkdir(parents=True, exist_ok=True)
    if recipe.input_node:
        _load_inputs(deployment, show_values=request.dev)
    deployment.set_region()
    debug_detail(
        f"workspace={deployment.workspace_name} backend={recipe.backend} "
        f"run_dir={run_dir} TF_VAR_name={environ.get('TF_VAR_name')}"
    )
    _init_if_necessary(deployment, request)
    if not request.use_existing_state:
        deployment.require_own_state()

    replace: list[str] = []
    if request.rebuild or request.upgrade:
        replace = resources_to_replace(
            recipe.template_dir, request.target.cloud, include_data_store=request.rebuild
        )
        debug_detail(f"replace: {', '.join(replace)}")

    if recipe.input_node:
        # A recipe that uses a different node makes its own name.
        environ.pop("TF_VAR_name", None)

    terraform = terraform_plan if request.show else terraform_apply
    terraform(
        template_dir=recipe.template_dir, work_dir=run_dir, environ=environ, replace=replace
    )
    if not request.show:
        if request.rebuild:
            # The new node has new VPN users. Their old certificates do not work.
            router.forget(deployment)
        _show_result(deployment)


def _check_address(request: DeployRequest, environ: dict[str, str], *, is_new: bool) -> None:
    """Stop if a new node would have an address that changes.

    Only warn about a node that exists. The user must still be able to start it
    and update it, and these settings do not change its VPN profiles.
    """
    cloud = request.target.cloud
    if is_new or request.rebuild:
        require_permanent_address(cloud, environ)
    elif problem := address_problem(cloud, environ):
        emit(
            f"\nCaution: {problem} VPN profiles can stop working after the node stops. "
            "To correct this, set a static IP address or a DNS zone, and rebuild the node.\n",
            markup=False,
        )


def _idle_action(request: DeployRequest, deployed: dict[str, Any]) -> str:
    """Return what an idle node does. An update keeps the value of the node.

    An empty value tells the node that it must never stop.
    """
    if request.no_idle_shutdown:
        return ""
    current = output_value(deployed, "cb_idle_action")
    return "shutdown" if current is None else str(current)


def _load_inputs(deployment: Deployment, *, show_values: bool) -> None:
    """Give the outputs of a different node to the recipe, as ``TF_VAR`` variables.

    Also write them to a file, because ``destroy-node`` needs them later.
    """
    recipe = deployment.recipe
    source = path_label(recipe.input_node, recipe.input_node_cloud, deployment.target.region)
    if show_values:
        emit(f"\nDeploying recipe with inputs from node '{source}'...\n", markup=False)
    debug_step(f"load dependent inputs from {source}")

    output_path = recipe.workspace.workspace_root / source / OUTPUT_FILENAME
    output = read_node_output(output_path) if output_path.is_file() else {}
    lines = [f"# inputs from node '{recipe.input_node}'"]
    for name, entry in output.items():
        value = entry.get("value") if isinstance(entry, dict) else entry
        quoted = str(value).replace("'", "'\"'\"'")
        lines.append(f"export TF_VAR_{name}='{quoted}'")
        if show_values:
            emit(f'  {name} = "{value}"', markup=False)
    path = deployment.run_dir / INPUT_VARS_FILENAME
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    deployment.environ.update(source_shell_files([path], environ=deployment.environ))


def _init_if_necessary(deployment: Deployment, request: DeployRequest) -> None:
    """Initialize Terraform if the user asks for it, or if its files are not correct."""
    # Do this before the clean, which deletes the name of the last state storage.
    storage_changed = deployment.check_state_storage()
    if request.clean:
        debug_step("clean terraform workspace context")
        for path in deployment.run_dir.glob(".terraform*"):
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)

    tf_dir = deployment.run_dir / ".terraform"
    if (
        request.init
        or storage_changed
        or not tf_dir.exists()
        or has_remote_modules(tf_dir)
        or has_other_providers(deployment.recipe.template_dir, tf_dir)
    ):
        deployment.init_terraform()
    else:
        debug_detail("skipping terraform init (.terraform already present)")


def _show_result(deployment: Deployment) -> None:
    """Show the descriptions that the recipe gives for the node."""
    output = read_node_output(deployment.output_path)
    node = output_text(output, "cb_node_description")
    bastion = first_instance(output).get("description") or ""
    emit(f"\n{node}\n\n{bastion}", markup=False)
