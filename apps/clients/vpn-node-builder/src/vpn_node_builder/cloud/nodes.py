"""Discover deployed nodes from workspace output.json files."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from contextvars import copy_context
from dataclasses import dataclass, field, replace
from pathlib import Path

from vpn_node_builder.cloud import CLOUD_VAGRANT_VBOX
from vpn_node_builder.cloud.credentials import CloudSession, ensure_cloud_cli
from vpn_node_builder.cloud.regions import first_zone_for_region
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.node_output import (
    OUTPUT_FILENAME,
    first_instance,
    has_masking,
    output_text,
    read_node_output,
)
from vpn_node_builder.core.process import run_cmd
from vpn_node_builder.core.workspace import clouds_without_regions


@dataclass(frozen=True)
class NodeRecord:
    """One deployed node, from its ``output.json``. ``state`` comes from the cloud."""

    node_type: str
    cloud: str
    region: str
    address: str
    state: str
    version: str
    root_user: str
    root_passwd: str = field(repr=False)
    managed_instance_id: str
    vpn_type: str
    instance_ip: str
    instance_name: str
    ssh_user: str
    has_masking: bool


def iter_output_files(workspace_root: Path) -> Iterator[Path]:
    if not workspace_root.is_dir():
        return
    yield from workspace_root.rglob(OUTPUT_FILENAME)


def parse_node_from_output(
    output_path: Path, *, environ: dict[str, str] | None = None
) -> NodeRecord:
    """Read one node. Its path gives the node type, the cloud and the region."""
    output = read_node_output(output_path)
    instance = first_instance(output)

    def instance_text(*names: str) -> str:
        """Return the first value that is not empty."""
        return next((str(instance[name]) for name in names if instance.get(name)), "")

    address = instance_text("fqdn", "public_ip")
    private_ip = instance_text("private_ip")
    if not address and private_ip:
        address = f"{private_ip}[private]"

    region_path = output_path.parent
    region = region_path.name
    without_regions = clouds_without_regions(environ)
    if region in without_regions:
        cloud_path = region_path
        region = ""
    else:
        cloud_path = region_path.parent
    cloud = cloud_path.name
    node_type = cloud_path.parent.name

    return NodeRecord(
        node_type=node_type,
        cloud=cloud,
        region=region,
        address=address,
        state="unknown",
        # Old releases write "prefix_1.2.3". New releases write only the version.
        version=output_text(output, "cb_node_version").strip().rsplit("_", 1)[-1],
        root_user=instance_text("root_user"),
        root_passwd=instance_text("root_passwd"),
        managed_instance_id=instance_text("id"),
        vpn_type=output_text(output, "cb_vpn_type"),
        instance_ip=instance_text("public_ip", "private_ip"),
        instance_name=instance_text("name"),
        ssh_user=instance_text("ssh_user"),
        has_masking=has_masking(output),
    )


def get_node_state(
    cloud: str,
    region: str,
    managed_instance_id: str,
    *,
    session: CloudSession,
    environ: dict[str, str],
) -> str:
    session.bind_environ(environ)
    state = ""
    try:
        if cloud == "aws":
            session.ensure_aws()
            result = run_cmd(
                [
                    "aws",
                    "ec2",
                    "describe-instances",
                    "--instance-ids",
                    managed_instance_id,
                    "--region",
                    region,
                    "--output",
                    "json",
                ],
                environ=dict(environ),
                check=False,
            )
            if result.returncode == 0:
                payload = json.loads(result.stdout)
                state = (
                    payload["Reservations"][0]["Instances"][0]["State"]["Name"]
                )
        elif cloud == "azure":
            session.ensure_azure()
            result = run_cmd(
                ["az", "vm", "show", "--id", managed_instance_id, "--show-details", "-o", "json"],
                environ=dict(environ),
                check=False,
            )
            if result.returncode == 0:
                payload = json.loads(result.stdout)
                azure_state = str(payload.get("powerState") or "")
                if azure_state == "VM running":
                    state = "running"
                elif azure_state in {"VM stopped", "VM deallocated"}:
                    state = "stopped"
                else:
                    state = azure_state.split(" ", 1)[-1] if azure_state else ""
        elif cloud == "google":
            session.ensure_google()
            zone = first_zone_for_region(region, environ=environ)
            result = run_cmd(
                [
                    "gcloud",
                    "compute",
                    "instances",
                    "describe",
                    managed_instance_id,
                    "--zone",
                    zone,
                    "--format=json",
                ],
                environ=dict(environ),
                check=False,
            )
            if result.returncode == 0:
                payload = json.loads(result.stdout)
                gcp_state = str(payload.get("status") or "").lower()
                if gcp_state == "running":
                    state = "running"
                elif gcp_state == "terminated":
                    state = "stopped"
                else:
                    state = gcp_state
        elif cloud == CLOUD_VAGRANT_VBOX:
            result = run_cmd(
                ["vboxmanage", "showvminfo", managed_instance_id],
                environ=dict(environ),
                check=False,
            )
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    if line.startswith("State:"):
                        raw = line.split(":", 1)[1].strip().split()[0]
                        if raw in {"powered", "saved"}:
                            state = "stopped"
                        else:
                            state = raw
                        break
    except Exception:
        state = ""
    return state or "unknown"


def list_nodes(
    workspace_root: Path,
    *,
    session: CloudSession,
    environ: dict[str, str],
    state_fn: Callable[..., str] | None = None,
) -> list[NodeRecord]:
    """Return the nodes with their state. Ask the clouds for all states at once."""
    resolver = state_fn or get_node_state
    records = [
        parse_node_from_output(path, environ=environ)
        for path in sorted(iter_output_files(workspace_root))
    ]
    if not records:
        return []
    if state_fn is None:
        # Sign in one time for each cloud, before the parallel requests use the session.
        for cloud in {record.cloud for record in records}:
            # After an error here, get_node_state gives "unknown".
            with suppress(VpnNodeBuilderError):
                ensure_cloud_cli(cloud, session, environ)

    def with_state(record: NodeRecord) -> NodeRecord:
        state = resolver(
            record.cloud,
            record.region,
            record.managed_instance_id,
            session=session,
            environ=environ,
        )
        return replace(record, state=state)

    with ThreadPoolExecutor(max_workers=8) as pool:
        # Each task gets a copy of the context, so that it uses the same output.
        tasks = [pool.submit(copy_context().run, with_state, record) for record in records]
        return [task.result() for task in tasks]
