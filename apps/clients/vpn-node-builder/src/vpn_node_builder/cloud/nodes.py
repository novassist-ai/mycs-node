"""Find the nodes of a workspace, and read their state from the cloud."""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from contextvars import copy_context
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from vpn_node_builder.cloud import CLOUD_VAGRANT_VBOX
from vpn_node_builder.cloud.credentials import CloudSession, ensure_cloud_cli
from vpn_node_builder.cloud.regions import first_zone_for_region
from vpn_node_builder.core.apply_log import APPLY_LOG_FILENAME, read_apply_log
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
    """One node of the workspace.

    The data comes from ``output.json``, which a successful deployment writes.
    ``state`` comes from the cloud. If the first deployment did not succeed,
    there is no ``output.json``: ``deployed`` is False, and ``state`` is
    ``failed``, or ``incomplete`` while the deployment runs.
    """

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
    deployed: bool
    # The error of the last deploy or destroy. This is empty after a success.
    error: str

    @property
    def status(self) -> str:
        """The state, and a note if the last change of a deployed node failed."""
        return f"{self.state} (last change failed)" if self.deployed and self.error else self.state


def find_run_dirs(workspace_root: Path) -> list[Path]:
    """Return the directories of the nodes that are deployed, or that are partly deployed.

    Terraform starts to write a log before it makes the first resource. Thus, a
    log with no ``output.json`` shows a deployment that did not succeed.
    """
    # <node type>/<cloud> for a cloud with no regions, or <node type>/<cloud>/<region>.
    found = {
        path.parent
        for name in (OUTPUT_FILENAME, APPLY_LOG_FILENAME)
        for pattern in (f"*/*/{name}", f"*/*/*/{name}")
        for path in workspace_root.glob(pattern)
    }
    return sorted(path for path in found if has_node(path))


def has_node(run_dir: Path) -> bool:
    """True if the directory has a node that is deployed or partly deployed."""
    if (run_dir / OUTPUT_FILENAME).is_file():
        return True
    log = read_apply_log(run_dir)
    return log is not None and not log.destroyed


def read_node(run_dir: Path, *, environ: dict[str, str] | None = None) -> NodeRecord:
    """Read one node. Its path gives the node type, the cloud and the region."""
    output_path = run_dir / OUTPUT_FILENAME
    deployed = output_path.is_file()
    output: dict[str, Any] = read_node_output(output_path) if deployed else {}
    log = read_apply_log(run_dir)
    error = log.error if log else ""
    instance = first_instance(output)

    def instance_text(*names: str) -> str:
        """Return the first value that is not empty."""
        return next((str(instance[name]) for name in names if instance.get(name)), "")

    address = instance_text("fqdn", "public_ip")
    private_ip = instance_text("private_ip")
    if not address and private_ip:
        address = f"{private_ip}[private]"

    if run_dir.name in clouds_without_regions(environ):
        cloud_path, region = run_dir, ""
    else:
        cloud_path, region = run_dir.parent, run_dir.name

    return NodeRecord(
        node_type=cloud_path.parent.name,
        cloud=cloud_path.name,
        region=region,
        address=address,
        state="unknown" if deployed else "failed" if error else "incomplete",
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
        deployed=deployed,
        error=error,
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
    records = [read_node(path, environ=environ) for path in find_run_dirs(workspace_root)]
    if not records:
        return []
    if state_fn is None:
        # Sign in one time for each cloud, before the parallel requests use the session.
        for cloud in {record.cloud for record in records if record.deployed}:
            # After an error here, get_node_state gives "unknown".
            with suppress(VpnNodeBuilderError):
                ensure_cloud_cli(cloud, session, environ)

    def with_state(record: NodeRecord) -> NodeRecord:
        if not record.deployed:
            return record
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
