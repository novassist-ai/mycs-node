"""Stub templates for workspace control files created by ``vpnb init``."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from vpn_node_builder.core.environment import BUILD_VARS_FILENAME, CLOUD_CREDS_FILENAME

CLOUD_CREDS_STUB = """\
# AWS IaaS credentials for Terraform
export AWS_ACCESS_KEY=
export AWS_SECRET_KEY=

# GCP IaaS credentials for Terraform
export GOOGLE_CREDENTIALS=
export GOOGLE_PROJECT=

# Azure IaaS credentials for Terraform
export ARM_USE_MSI=true
export ARM_SUBSCRIPTION_ID=
export ARM_TENANT_ID=
export ARM_CLIENT_ID=
export ARM_CLIENT_SECRET=
"""

BUILD_VARS_STUB = """\
# The deployment name (TF_VAR_name) is derived automatically as
# <folder>-<cloud>-<region> (region omitted for region-less clouds), where
# <folder> is this workspace directory's name. Do not set it here.

# The address of the node. AWS and Google nodes need one of these two, because
# the VPN profiles of the users contain the address:
# - A static IP address. This also makes an internal network for applications.
export TF_VAR_configure_admin_network=false
# - A name in a DNS zone that you own
export TF_VAR_attach_dns_zone=false

# Uncomment only if attaching to a DNS zone
# - AWS DNS configuration
#export TF_VAR_aws_dns_zone=
# - Azure DNS configuration
#export TF_VAR_azure_dns_zone=
#export TF_VAR_azure_dns_zone_resource_group=
# - Google DNS configuration
#export TF_VAR_google_dns_managed_zone_name=
#export TF_VAR_google_dns_zone=

# Values used for creating self-signed X509 certs
export TF_VAR_company_name="novassist"
export TF_VAR_organization_name="novassist dev"
export TF_VAR_locality="Boston"
export TF_VAR_province="MA"
export TF_VAR_country="US"

export TF_VAR_idle_shutdown_time=60

# The VPN type. Use one of these values:
#   ipsec - IPsec/IKEv2
#   ovpn  - OpenVPN
# vpnb does not support WireGuard (wg).
export TF_VAR_vpn_type=ipsec

# The VPN users. Set them before you deploy a node. The format is:
#   name|password,name|password
# A name has only letters, numbers and "-". A password cannot have "|" or ",".
export TF_VAR_vpn_users=""

# Bastion appliance image (public cloud sandbox recipes).
# Docker image `ghcr.io/novassist-ai/vpn-node-builder` sets these at build time:
#   TF_VAR_bastion_image_name
#   TF_VAR_bastion_image_owner                  (AWS AMI account)
#   TF_VAR_bastion_image_bucket_prefix          (GCP GCS prefix)
#   TF_VAR_bastion_image_storage_account_prefix (Azure SA prefix)
#   TF_VAR_bastion_image_container              (Azure blob container)
# Override here for native development, e.g.:
#export TF_VAR_bastion_image_name=mycs-node-image_dev
#export TF_VAR_bastion_image_owner=244289018343
#export TF_VAR_bastion_image_bucket_prefix=mycsimages
#export TF_VAR_bastion_image_storage_account_prefix=mycs
#export TF_VAR_bastion_image_container=nodeimage
"""


@dataclass(frozen=True)
class InitResult:
    working_dir: Path
    created: tuple[str, ...]
    skipped: tuple[str, ...]


def write_stub_if_missing(path: Path, content: str) -> bool:
    """Write ``content`` when ``path`` does not exist. Returns True if created."""
    if path.exists():
        return False
    path.write_text(content, encoding="utf-8")
    return True


def initialize_control_files(working_dir: Path) -> InitResult:
    """Create ``cloud-creds.sh`` and ``build-vars.sh`` stubs if missing."""
    working_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    skipped: list[str] = []

    creds = working_dir / CLOUD_CREDS_FILENAME
    if write_stub_if_missing(creds, CLOUD_CREDS_STUB):
        created.append(CLOUD_CREDS_FILENAME)
    else:
        skipped.append(CLOUD_CREDS_FILENAME)

    build_vars = working_dir / BUILD_VARS_FILENAME
    if write_stub_if_missing(build_vars, BUILD_VARS_STUB):
        created.append(BUILD_VARS_FILENAME)
    else:
        skipped.append(BUILD_VARS_FILENAME)

    return InitResult(
        working_dir=working_dir.resolve(),
        created=tuple(created),
        skipped=tuple(skipped),
    )
