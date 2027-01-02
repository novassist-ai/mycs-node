"""The settings in ``cloud-creds.sh`` and ``build-vars.sh`` that the user can change."""

from __future__ import annotations

import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from vpn_node_builder.cloud.nodes import find_run_dirs
from vpn_node_builder.core.control_files import write_exports
from vpn_node_builder.core.credentials import REQUIRED_CREDENTIALS, missing_credentials
from vpn_node_builder.core.environment import (
    BUILD_VARS_FILENAME,
    CLOUD_CREDS_FILENAME,
    CONTROL_FILENAMES,
    parse_shell_exports,
    source_shell_files,
)
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.vpn_type import SUPPORTED_VPN_TYPES, VPN_TYPE_VAR
from vpn_node_builder.core.workspace import WorkspaceContext
from vpn_node_builder.operations.node_address import (
    DOMAIN_PATTERN,
    STATIC_IP_VAR,
    USE_ZONE_VAR,
    ZONE_VARS,
)
from vpn_node_builder.terraform.backend import STATE_SUFFIX_ENV, state_suffix

_NUMBER = r"[0-9]+"
_VPN_USER = r"[a-zA-Z][-a-zA-Z0-9]*\|[^|,]+"
_YES_NO = ("yes", "no")
_TRUE_FALSE = ("true", "false")


@dataclass(frozen=True)
class Setting:
    """One variable. ``default`` is the value of the recipes when it is not set."""

    name: str
    label: str
    default: str = ""
    # The default of the vagrant-vbox recipe, if it is different.
    virtualbox_default: str = ""
    choices: tuple[str, ...] = ()
    # A regular expression for the full value.
    pattern: str = ""
    secret: bool = False
    # Shows the format in an empty field that has no default.
    example: str = ""


@dataclass(frozen=True)
class SettingGroup:
    title: str
    settings: tuple[Setting, ...]
    hint: str = ""
    # True for settings that most users do not change.
    advanced: bool = False


CREDENTIALS = (
    SettingGroup(
        "AWS",
        (
            Setting("AWS_ACCESS_KEY", "Access key"),
            Setting("AWS_SECRET_KEY", "Secret key", secret=True),
        ),
    ),
    SettingGroup(
        "Google",
        (
            Setting("GOOGLE_PROJECT", "Project ID"),
            Setting("GOOGLE_CREDENTIALS", "Key file"),
        ),
        hint="Put the key file in the project directory, and type its name.",
    ),
    SettingGroup(
        "Azure",
        (
            Setting("ARM_SUBSCRIPTION_ID", "Subscription ID"),
            Setting("ARM_TENANT_ID", "Tenant ID"),
            Setting("ARM_CLIENT_ID", "Client ID"),
            Setting("ARM_CLIENT_SECRET", "Client secret", secret=True),
        ),
    ),
)

DEPLOYMENT_SETTINGS = (
    SettingGroup(
        "VPN",
        (
            Setting(VPN_TYPE_VAR, "VPN type", "ipsec", choices=SUPPORTED_VPN_TYPES),
            Setting(
                "TF_VAR_vpn_users",
                "VPN users",
                pattern=f"{_VPN_USER}(,{_VPN_USER})*",
                example="name|password,name|password",
            ),
            Setting("TF_VAR_mask_vpn_traffic", "Hide OpenVPN traffic", "no", choices=_YES_NO),
            Setting("TF_VAR_idle_shutdown_time", "Idle minutes to stop", "10", pattern=_NUMBER),
        ),
        hint=(
            "VPN users: name|password,name|password. Set them before you deploy a node, "
            "because only a new or rebuilt node gets them."
        ),
    ),
    SettingGroup(
        "Node address",
        (
            Setting(STATIC_IP_VAR, "Static IP address", "false", choices=_TRUE_FALSE),
            Setting(USE_ZONE_VAR, "Use a DNS zone", "false", choices=_TRUE_FALSE),
            Setting("TF_VAR_certify_bastion", "Let's Encrypt", "false", choices=_TRUE_FALSE),
            Setting(ZONE_VARS["aws"], "AWS zone", pattern=DOMAIN_PATTERN),
            Setting(ZONE_VARS["google"], "Google zone", pattern=DOMAIN_PATTERN),
            Setting("TF_VAR_google_dns_managed_zone_name", "Google managed zone"),
            Setting("TF_VAR_azure_dns_zone", "Azure zone", pattern=DOMAIN_PATTERN),
            Setting("TF_VAR_azure_dns_zone_resource_group", "Azure resource group"),
        ),
        hint=(
            "AWS and Google nodes need a static IP address or a DNS zone. A static IP address "
            "also makes an internal network. A Let's Encrypt certificate needs a DNS zone."
        ),
    ),
    SettingGroup(
        "Self-signed certificate",
        (
            Setting("TF_VAR_company_name", "Company", "NovAssist, Inc."),
            Setting("TF_VAR_organization_name", "Organization", "My Cloud Space"),
            Setting("TF_VAR_locality", "City", "Home"),
            Setting("TF_VAR_province", "State or province", "Cloud"),
            Setting("TF_VAR_country", "Country code", "US", pattern="[A-Z]{2}"),
        ),
        advanced=True,
    ),
    SettingGroup(
        "Ports and VM",
        (
            Setting("TF_VAR_ovpn_protocol", "OpenVPN protocol", "udp", choices=("udp", "tcp")),
            Setting("TF_VAR_ovpn_service_port", "OpenVPN port", "4495", pattern=_NUMBER),
            Setting("TF_VAR_tunnel_vpn_port_start", "First tunnel port", "4496", pattern=_NUMBER),
            Setting("TF_VAR_tunnel_vpn_port_end", "Last tunnel port", "5596", pattern=_NUMBER),
            Setting("TF_VAR_bastion_admin_api_port", "HTTPS port", "443", "10443", pattern=_NUMBER),
            Setting("TF_VAR_bastion_admin_ssh_port", "SSH port", "22", "10022", pattern=_NUMBER),
            Setting("TF_VAR_bastion_instance_type", "VM size"),
        ),
        hint=(
            "A port applies to all nodes. VirtualBox nodes accept only 1024 to 65535.\n"
            "Each cloud has its own VM sizes. Set a size only if you use one cloud."
        ),
        advanced=True,
    ),
)


def load_values(workspace: WorkspaceContext) -> dict[str, str]:
    """Return the variables of the two files. Raise if bash finds an error in them."""
    return source_shell_files([workspace.working_dir / name for name in CONTROL_FILENAMES])


def deployment_settings(
    workspace: WorkspaceContext, environ: Mapping[str, str]
) -> tuple[SettingGroup, ...]:
    """Return the known settings, and the other variables of ``build-vars.sh``.

    ``environ`` has the values of the files. It does not have a variable that
    the file sets without ``export``, and thus the user cannot change it here.
    """
    known = {setting.name for group in DEPLOYMENT_SETTINGS for setting in group.settings}
    # vpnb makes the name itself. The credentials dialog sets the suffix.
    known |= {"TF_VAR_name", STATE_SUFFIX_ENV}
    text = (workspace.working_dir / BUILD_VARS_FILENAME).read_text(encoding="utf-8")
    others = tuple(
        Setting(name, name)
        for name in parse_shell_exports(text)
        if name in environ and name not in known
    )
    if not others:
        return DEPLOYMENT_SETTINGS
    group = SettingGroup(f"Other variables in {BUILD_VARS_FILENAME}", others, advanced=True)
    return (*DEPLOYMENT_SETTINGS, group)


def save_deployment_settings(workspace: WorkspaceContext, changes: Mapping[str, str]) -> None:
    """Write the new values to ``build-vars.sh``. An empty value selects the default."""
    invalid = [
        setting.label
        for group in DEPLOYMENT_SETTINGS
        for setting in group.settings
        if setting.pattern
        and changes.get(setting.name)
        and not re.fullmatch(setting.pattern, changes[setting.name])
    ]
    if invalid:
        raise VpnNodeBuilderError(f"These values are not correct: {', '.join(invalid)}.")
    _write_build_vars(workspace, {name: value or None for name, value in changes.items()})


def save_credentials(
    workspace: WorkspaceContext,
    environ: Mapping[str, str],
    changes: Mapping[str, str],
    *,
    unique_bucket: bool,
) -> None:
    """Write the new credentials, and set or remove the suffix of the state storage.

    ``environ`` has the values of the files before the changes.
    """
    for cloud, required in REQUIRED_CREDENTIALS.items():
        missing = missing_credentials(cloud, {**environ, **changes})
        if missing and len(missing) < len(required):
            raise VpnNodeBuilderError(f"Set all values of {cloud}, or none: {', '.join(missing)}.")
    change_bucket = unique_bucket != bool(state_suffix(environ))
    if change_bucket and not can_change_bucket(workspace):
        raise VpnNodeBuilderError("Destroy all nodes before you change the bucket name.")

    changes = dict(changes)
    if changes.get("GOOGLE_CREDENTIALS"):
        changes["GOOGLE_CREDENTIALS"] = _key_file_path(workspace, changes["GOOGLE_CREDENTIALS"])
    write_exports(workspace.working_dir / CLOUD_CREDS_FILENAME, changes)
    # Do this last. If it fails, the user can save again with the same result.
    if change_bucket:
        suffix = secrets.token_hex(3) if unique_bucket else None
        _write_build_vars(workspace, {STATE_SUFFIX_ENV: suffix})


def _key_file_path(workspace: WorkspaceContext, name: str) -> str:
    """Return the full path, because Terraform runs in a different directory."""
    path = workspace.working_dir / Path(name).expanduser()
    if not path.is_file():
        raise VpnNodeBuilderError(
            f'There is no Google key file "{name}". Put the file in the project directory, '
            "and type only its name."
        )
    return str(path)


def can_change_bucket(workspace: WorkspaceContext) -> bool:
    """False when there are nodes, because vpnb would not find their state."""
    return not find_run_dirs(workspace.workspace_root)


def _write_build_vars(workspace: WorkspaceContext, values: Mapping[str, str | None]) -> None:
    directory = workspace.working_dir
    write_exports(
        directory / BUILD_VARS_FILENAME, values, sources=(directory / CLOUD_CREDS_FILENAME,)
    )
