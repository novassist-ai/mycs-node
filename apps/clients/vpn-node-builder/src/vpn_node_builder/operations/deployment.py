"""One node of the workspace: its recipe, its directory and its VM."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vpn_node_builder.cloud.credentials import CloudSession
from vpn_node_builder.cloud.nodes import NodeRecord, get_node_state, has_node, read_node
from vpn_node_builder.cloud.power import start_node, stop_node
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.node_output import OUTPUT_FILENAME
from vpn_node_builder.core.workspace import (
    WORKSPACE_NAME_ENV,
    ValidatedWorkspace,
    deployment_folder,
)
from vpn_node_builder.operations.context import prepare_command_context, resolve_deployment
from vpn_node_builder.operations.target import NodeTarget
from vpn_node_builder.terraform.backend import (
    CLOUD_BACKEND,
    STATE_SUFFIX_ENV,
    cached_state_storage,
    state_storage_name,
)
from vpn_node_builder.terraform.lifecycle import state_has_resources, terraform_init
from vpn_node_builder.terraform.region import set_cloud_region


@dataclass(frozen=True)
class Deployment:
    """Everything that an operation needs to work on one node.

    Make it with :func:`open_deployment`. ``environ`` belongs only to this
    object. Thus, the variables of one node do not get into a different node.
    """

    target: NodeTarget
    recipe: ValidatedWorkspace
    run_dir: Path
    environ: dict[str, str]
    session: CloudSession

    @property
    def output_path(self) -> Path:
        return self.run_dir / OUTPUT_FILENAME

    @property
    def workspace_name(self) -> str:
        return deployment_folder(self.recipe.workspace, self.environ)

    def require_run_dir(self) -> None:
        """Stop if the node was not deployed from this workspace."""
        if not self.run_dir.is_dir():
            raise VpnNodeBuilderError(
                "Deployment workspace path does not exist. "
                "The server may not have been deployed."
            )

    # --- Terraform ---

    def set_region(self) -> None:
        """Set the region, the node name and the state path for Terraform."""
        self.environ["TF_VAR_cb_local_state_path"] = str(self.run_dir / "state")
        set_cloud_region(
            self.target.cloud,
            self.target.region,
            base_name=self.workspace_name,
            backend=self.recipe.backend,
            session=self.session,
            environ=self.environ,
        )

    def check_state_storage(self) -> bool:
        """Return True if the last ``terraform init`` used a different state storage.

        Raise if there is also a node. Terraform would not find its state, and
        then could not change or destroy it.
        """
        old = cached_state_storage(self.run_dir)
        if old is None or self.recipe.backend not in CLOUD_BACKEND.values():
            return False
        new = state_storage_name(
            self.recipe.backend, self.workspace_name, self.target.region, self.environ
        )
        if new != old and has_node(self.run_dir):
            raise VpnNodeBuilderError(
                f'The state of this node is in "{old}", but the settings give "{new}". '
                f"Set the previous workspace name or {STATE_SUFFIX_ENV} again."
            )
        return new != old

    def init_terraform(self) -> None:
        """Run ``terraform init``. Call :meth:`set_region` first."""
        self.check_state_storage()
        terraform_init(
            node_type=self.recipe.node_type,
            region=self.target.region,
            base_name=self.workspace_name,
            template_dir=self.recipe.template_dir,
            work_dir=self.run_dir,
            backend=self.recipe.backend,
            session=self.session,
            environ=self.environ,
        )

    def require_own_state(self) -> None:
        """Stop if the state has a node that was not deployed from this project.

        Two projects with the same name use the same state. Then one project
        could change or destroy the node of the other. Call this after
        :meth:`init_terraform`.
        """
        if self.recipe.backend not in CLOUD_BACKEND.values() or has_node(self.run_dir):
            return
        if state_has_resources(
            template_dir=self.recipe.template_dir, work_dir=self.run_dir, environ=self.environ
        ):
            # With these files, destroy-all would think that the node belongs to this project.
            shutil.rmtree(self.run_dir / ".terraform", ignore_errors=True)
            raise VpnNodeBuilderError(
                f'A node for {self.target.label} with the workspace name "{self.workspace_name}" '
                "already exists, but this project did not deploy it. Possibly a different "
                "project has the same name. To deploy a separate node, set a different "
                f"{WORKSPACE_NAME_ENV} in build-vars.sh. If the node belongs to this project, "
                "for example because you deleted the .workspace directory, use "
                '"vpnb deploy-node" with the option --use-existing-state.'
            )

    # --- VM ---

    def read_node(self) -> NodeRecord:
        """Read the node from its output file. This does not contact the cloud."""
        self.require_run_dir()
        node = read_node(self.run_dir, environ=self.environ)
        if not node.deployed:
            raise VpnNodeBuilderError(
                "The deployment of this node did not succeed. Deploy it again or destroy it."
            )
        return node

    def vm_state(self, node: NodeRecord) -> str:
        return self._call_cloud(get_node_state, node)

    def start_vm(self, node: NodeRecord) -> None:
        self._call_cloud(start_node, node)

    def stop_vm(self, node: NodeRecord) -> None:
        self._call_cloud(stop_node, node)

    def _call_cloud(self, function: Callable[..., Any], node: NodeRecord) -> Any:
        return function(
            node.cloud,
            node.region,
            node.managed_instance_id,
            session=self.session,
            environ=self.environ,
        )


def open_deployment(target: NodeTarget, command: str) -> Deployment:
    """Check the workspace, the tools and the arguments, and find the recipe.

    ``command`` selects the usage text that goes with an argument error.
    """
    ctx = prepare_command_context()
    recipe, run_dir = resolve_deployment(
        ctx,
        node_type=target.node_type,
        cloud=target.cloud,
        region=target.region,
        command=command,
    )
    return Deployment(target, recipe, run_dir, ctx.environ, ctx.session)
