"""``deploy-node``, ``reinit-node``, ``destroy-node`` and ``destroy-all``."""

from __future__ import annotations

import typer

from vpn_node_builder.commands._common import CLOUD, DEBUG, NODE_TYPE, REGION, run_operation
from vpn_node_builder.core.output import emit
from vpn_node_builder.operations import destroy
from vpn_node_builder.operations.deploy import DeployRequest, deploy
from vpn_node_builder.operations.target import NodeTarget


def deploy_node(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = typer.Option(
        None, "-r", "--region", help="The region to create the server in"
    ),
    clean: bool = typer.Option(
        False, "-c", "--clean", help="Clean the Terraform workspace context before deploying"
    ),
    init: bool = typer.Option(
        False,
        "-i",
        "--init",
        help="Re-initialize Terraform workspace context before deploying",
    ),
    upgrade: bool = typer.Option(
        False, "-u", "--upgrade", help="Rebuild the bastion VM (keeps the data store volume)"
    ),
    rebuild: bool = typer.Option(
        False,
        "-b",
        "--rebuild",
        help="Rebuild the bastion VM and replace its data store volume",
    ),
    no_idle_shutdown: bool = typer.Option(
        False, "-a", "--no-idle-shutdown", help="Do not shut down the node when idle"
    ),
    show: bool = typer.Option(
        False,
        "-s",
        "--show",
        help="Show cloud resources to be created or changed but do not deploy",
    ),
    use_existing_state: bool = typer.Option(
        False,
        "--use-existing-state",
        help="Continue with a node that exists, but that this project did not deploy",
    ),
    debug: bool = DEBUG,
    dev: bool = typer.Option(
        False, "--dev", help="Print dependent-recipe input variables while deploying"
    ),
) -> None:
    """Create or update a VPN node in the given cloud region."""
    with run_operation(debug=debug):
        deploy(
            DeployRequest(
                target=NodeTarget(node_type, cloud, region),
                clean=clean,
                init=init,
                upgrade=upgrade,
                rebuild=rebuild,
                no_idle_shutdown=no_idle_shutdown,
                show=show,
                use_existing_state=use_existing_state,
                dev=dev,
            )
        )


def reinit_node(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = REGION,
    debug: bool = DEBUG,
) -> None:
    """Re-initialize the remote Terraform state of a node in the given region."""
    with run_operation(debug=debug):
        destroy.reinit(NodeTarget(node_type, cloud, region))


def destroy_node(
    node_type: str = NODE_TYPE,
    cloud: str = CLOUD,
    region: str | None = REGION,
    debug: bool = DEBUG,
) -> None:
    """Destroy a node that has been deployed to the given region."""
    with run_operation(debug=debug):
        destroy.destroy(NodeTarget(node_type, cloud, region))


def destroy_all(
    yes: bool = typer.Option(
        False,
        "-y",
        "--yes",
        help="Do not prompt for confirmation before destroying everything",
    ),
    debug: bool = DEBUG,
) -> None:
    """Destroy all deployed nodes and delete the workspace state buckets."""
    with run_operation(debug=debug):
        plan = destroy.plan_destroy_all()
        if not plan.nodes:
            emit("[yellow]Nothing to destroy in this workspace.[/yellow]")
            return
        emit("[bold]The following will be destroyed:[/bold]")
        emit(destroy.describe_destroy_all(plan))
        if not yes and not typer.confirm("\nProceed?", default=False):
            emit("[yellow]Aborted.[/yellow]")
            raise typer.Exit(code=1)
        destroy.destroy_all(plan)
