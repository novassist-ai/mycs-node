"""Terraform init / plan / apply / destroy helpers."""

from __future__ import annotations

import json
import re
import time
from collections.abc import MutableMapping, Sequence
from pathlib import Path

from vpn_node_builder.cloud.credentials import CloudSession
from vpn_node_builder.core.apply_log import APPLY_LOG_FILENAME
from vpn_node_builder.core.debug import debug_detail, debug_step
from vpn_node_builder.core.node_output import (
    OUTPUT_FILENAME,
    first_instance,
    output_value,
    read_node_output,
)
from vpn_node_builder.core.output import emit
from vpn_node_builder.terraform.backend import (
    build_backend_config,
    ensure_backend_resources,
)
from vpn_node_builder.terraform.filters import (
    DropPlanOutNoteFilter,
    HideRandomStringFilter,
    compose_filters,
)
from vpn_node_builder.terraform.runner import run_terraform, run_terraform_tee

_INSTANCE_LIST_RE = re.compile(r"@resource_instance_list:\s*(\S*)")
_DATA_LIST_RE = re.compile(r"@resource_instance_data_list:\s*(\S*)")

_DEFAULT_INSTANCE_RESOURCES: dict[str, list[str]] = {
    "aws": ["module.bootstrap.aws_instance.bastion"],
    "azure": ["module.bootstrap.azurerm_linux_virtual_machine.bastion"],
    "google": ["module.bootstrap.google_compute_instance.bastion"],
}
_DEFAULT_DATA_RESOURCES: dict[str, list[str]] = {
    "aws": ["module.bootstrap.aws_ebs_volume.bastion-data"],
    "azure": ["module.bootstrap.azurerm_managed_disk.bastion-data"],
    "google": ["module.bootstrap.google_compute_disk.bastion-data"],
}


_LOCK_RE = re.compile(r'^provider "([^"]+)" \{\s*version\s*=\s*"([^"]+)"', re.MULTILINE)


def has_remote_modules(tf_dir: Path) -> bool:
    """Return True when ``tf_dir`` holds modules from a remote source.

    Earlier releases got the modules from GitHub. The recipes now use the
    modules in the CLI release, and Terraform must initialize again for that.
    """
    manifest = tf_dir / "modules" / "modules.json"
    try:
        modules = json.loads(manifest.read_text(encoding="utf-8")).get("Modules") or []
    except (OSError, ValueError):
        return False
    return any(
        source and not source.startswith(("./", "../"))
        for source in (module.get("Source") for module in modules)
    )


def has_other_providers(template_dir: Path, tf_dir: Path) -> bool:
    """Return True when ``tf_dir`` does not hold the locked provider versions.

    Each CLI release has a lock file for each recipe. After an update of the CLI,
    the providers in the workspace can be different from the lock file.
    """
    try:
        lock = (template_dir / ".terraform.lock.hcl").read_text(encoding="utf-8")
    except OSError:
        return False
    return any(
        not (tf_dir / "providers" / address / version).is_dir()
        for address, version in _LOCK_RE.findall(lock)
    )


def terraform_init(
    *,
    node_type: str,
    region: str | None,
    base_name: str,
    template_dir: Path,
    work_dir: Path,
    backend: str | None,
    session: CloudSession,
    environ: MutableMapping[str, str],
) -> None:
    """Initialize Terraform. Make the remote state storage if it does not exist."""
    backend_name = backend or ""
    debug_step(
        f"terraform init (backend={backend_name or 'none'}, "
        f"node_type={node_type}, region={region or '-'})"
    )
    if backend_name in {"s3", "azurerm", "gcs"}:
        ensure_backend_resources(
            backend_name,
            region=region,
            base_name=base_name,
            environ=environ,
            session=session,
        )
    config = build_backend_config(
        backend_name,
        node_type=node_type,
        region=region,
        base_name=base_name,
        environ=environ,
    )
    debug_detail(f"backend args: {' '.join(config.args) or '(none)'}")
    args = ["init", "-reconfigure", *config.args] if config.args else ["init"]
    run_terraform(
        args,
        template_dir=template_dir,
        work_dir=work_dir,
        environ=environ,
        capture=False,
    )


def state_has_resources(
    *, template_dir: Path, work_dir: Path, environ: MutableMapping[str, str]
) -> bool:
    """Return True if the state contains resources. Call ``terraform_init`` first."""
    debug_step("terraform state pull")
    pulled = run_terraform(
        ["state", "pull"], template_dir=template_dir, work_dir=work_dir, environ=environ
    )
    # The output is empty if there is no state.
    state = json.loads(pulled.stdout) if pulled.stdout.strip() else {}
    return any(resource.get("mode") == "managed" for resource in state.get("resources", []))


def _replace_args(resources: Sequence[str]) -> list[str]:
    return [f"-replace={resource}" for resource in resources]


def terraform_plan(
    *,
    template_dir: Path,
    work_dir: Path,
    environ: MutableMapping[str, str],
    replace: Sequence[str] = (),
) -> None:
    """Show the plan. ``replace`` lists resources that a deploy must replace."""
    debug_step("terraform plan")
    run_terraform_tee(
        ["plan", *_replace_args(replace)],
        template_dir=template_dir,
        work_dir=work_dir,
        environ=environ,
        log_path=work_dir / "plan.log",
        console_filter=compose_filters(HideRandomStringFilter(), DropPlanOutNoteFilter()),
    )


def terraform_apply(
    *,
    template_dir: Path,
    work_dir: Path,
    environ: MutableMapping[str, str],
    replace: Sequence[str] = (),
) -> None:
    """Deploy, and write the outputs and the SSH keys of the node."""
    start = time.time()
    debug_step("terraform apply")
    # Stream full apply output (including Outputs:). Secrets must be marked
    # ``sensitive = true`` in cookbook / module outputs so Terraform redacts them.
    run_terraform_tee(
        ["apply", "-auto-approve", *_replace_args(replace)],
        template_dir=template_dir,
        work_dir=work_dir,
        environ=environ,
        log_path=work_dir / APPLY_LOG_FILENAME,
        console_filter=compose_filters(HideRandomStringFilter()),
    )

    output = run_terraform(
        ["output", "-json"],
        template_dir=template_dir,
        work_dir=work_dir,
        environ=environ,
        capture=True,
    )
    output_path = work_dir / OUTPUT_FILENAME
    # The dashboard can read the file at this moment. Replace it in one step.
    new_path = output_path.with_suffix(".new")
    new_path.write_text(output.stdout, encoding="utf-8")
    new_path.replace(output_path)
    _write_ssh_keys(output_path, work_dir)

    elapsed = int(time.time() - start)
    minutes, seconds = divmod(elapsed, 60)
    emit(
        f"[green]Deploy operation completed in {minutes}m and {seconds}s.[/green]"
    )


def _write_ssh_keys(output_path: Path, work_dir: Path) -> None:
    """Write the SSH keys of the node, so that only the user can read them."""
    output = read_node_output(output_path)
    instance = first_instance(output)
    keys = {
        f"{instance.get('name') or 'instance'}-ssh-key.pem": instance.get("ssh_key"),
        "default-ssh-key.pem": output_value(output, "cb_default_ssh_private_key")
        or output_value(output, "cb_default_openssh_private_key"),
    }
    for name, key in keys.items():
        if key:
            path = work_dir / name
            path.touch(mode=0o600)
            path.chmod(0o600)
            path.write_text(str(key), encoding="utf-8")


def terraform_destroy(
    *,
    template_dir: Path,
    work_dir: Path,
    environ: MutableMapping[str, str],
) -> None:
    debug_step("terraform destroy")
    run_terraform_tee(
        ["destroy", "-auto-approve"],
        template_dir=template_dir,
        work_dir=work_dir,
        environ=environ,
        log_path=work_dir / APPLY_LOG_FILENAME,
        console_filter=compose_filters(HideRandomStringFilter()),
    )
    (work_dir / OUTPUT_FILENAME).unlink(missing_ok=True)


def _split_resource_list(raw: str) -> list[str]:
    return [part for part in raw.split(",") if part]


def _annotated_resources(
    template_dir: Path,
    cloud: str,
    *,
    annotation_re: re.Pattern[str],
    defaults: dict[str, list[str]],
) -> list[str]:
    input_tpl = template_dir / f"{cloud}-input.tf"
    if input_tpl.is_file():
        text = input_tpl.read_text(encoding="utf-8")
        match = annotation_re.search(text)
        if match is not None:
            return _split_resource_list(match.group(1))
    return list(defaults.get(cloud, []))


def resources_to_replace(
    template_dir: Path,
    cloud: str,
    *,
    include_data_store: bool = False,
) -> list[str]:
    """Resources to replace for ``--upgrade`` / ``--rebuild``.

    The caller gives them to ``terraform plan`` and ``apply`` as ``-replace``
    options. ``terraform taint`` would change the state during a plan.

    Reads ``@resource_instance_list`` (VM) and, when ``include_data_store`` is
    true, also ``@resource_instance_data_list`` (persistent data volume).
    """
    resources = _annotated_resources(
        template_dir,
        cloud,
        annotation_re=_INSTANCE_LIST_RE,
        defaults=_DEFAULT_INSTANCE_RESOURCES,
    )
    if include_data_store:
        resources.extend(
            _annotated_resources(
                template_dir,
                cloud,
                annotation_re=_DATA_LIST_RE,
                defaults=_DEFAULT_DATA_RESOURCES,
            )
        )
    return list(dict.fromkeys(resources))  # Remove duplicates, but keep the order.
