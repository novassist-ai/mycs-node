"""Show the regions of a cloud."""

from __future__ import annotations

from vpn_node_builder.cloud.regions import list_regions
from vpn_node_builder.core.credentials import validate_cloud_credentials
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit
from vpn_node_builder.operations.context import prepare_command_context

_DOCS = {
    "aws": (
        "Available Amazon Web Services (AWS) Regions",
        "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.RegionsAndAvailabilityZones.html",
    ),
    "azure": (
        "Available Microsoft Azure Regions",
        "https://azure.microsoft.com/en-us/global-infrastructure/locations/",
    ),
    "google": (
        "Available Google Cloud Regions",
        "https://cloud.google.com/compute/docs/regions-zones/",
    ),
}


def regions_of(cloud: str) -> list[str]:
    """Return the names of the regions. This asks the cloud."""
    ctx = prepare_command_context()
    if cloud not in _DOCS:
        raise VpnNodeBuilderError(f'Unknown cloud "{cloud}". Use aws, azure, or google.')
    validate_cloud_credentials(cloud, ctx.environ)
    return list_regions(cloud, session=ctx.session, environ=ctx.environ)


def show_regions(cloud: str) -> None:
    """Print the regions of ``cloud``."""
    regions = regions_of(cloud)
    title, url = _DOCS[cloud]
    emit(f"\n[green]{title}:[/green]\n")
    for name in regions:
        emit(name)
    emit("\n[green]More detail can be found at:[/green]")
    emit(f"[blue]- {url}[/blue]")
