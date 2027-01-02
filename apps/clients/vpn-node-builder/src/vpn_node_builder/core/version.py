"""The version that vpnb shows."""

from __future__ import annotations

import os

from vpn_node_builder import __version__


def resolve_version() -> str:
    """Prefer image build version (Docker ENV ``version``) over package default."""
    return os.environ.get("version") or os.environ.get("VPNB_VERSION") or __version__
