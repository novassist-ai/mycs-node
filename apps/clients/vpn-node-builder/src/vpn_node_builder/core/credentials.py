"""Load and validate cloud credential variables."""

from __future__ import annotations

from vpn_node_builder.core.errors import VpnNodeBuilderError

REQUIRED_CREDENTIALS: dict[str, tuple[str, ...]] = {
    "aws": ("AWS_ACCESS_KEY", "AWS_SECRET_KEY"),
    "azure": ("ARM_CLIENT_ID", "ARM_CLIENT_SECRET", "ARM_TENANT_ID"),
    "google": ("GOOGLE_CREDENTIALS", "GOOGLE_PROJECT"),
}


def missing_credentials(cloud: str, environ: dict[str, str]) -> list[str]:
    """Return the required variables of ``cloud`` that have no value."""
    required = REQUIRED_CREDENTIALS.get(cloud, ())
    return [name for name in required if not (environ.get(name) or "").strip()]


def configured_clouds(environ: dict[str, str]) -> list[str]:
    """Return the clouds that have all their credentials."""
    return [cloud for cloud in REQUIRED_CREDENTIALS if not missing_credentials(cloud, environ)]


def validate_cloud_credentials(cloud: str, environ: dict[str, str]) -> None:
    """Raise if required credential env vars are missing for ``cloud``."""
    if missing_credentials(cloud, environ):
        joined = ", ".join(f'"{name}"' for name in REQUIRED_CREDENTIALS[cloud])
        raise VpnNodeBuilderError(
            f"The environment variables {joined} must be set in the "
            f'"cloud-creds.sh" file for cloud "{cloud}".'
        )
