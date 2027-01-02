"""Read ``output.json``, the Terraform outputs of a deployed node."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from vpn_node_builder.core.errors import VpnNodeBuilderError

OUTPUT_FILENAME = "output.json"


def read_node_output(path: Path) -> dict[str, Any]:
    """Return all outputs of the node."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise VpnNodeBuilderError(f"{path.name} not found for this deployment.") from exc
    except (OSError, ValueError) as exc:
        raise VpnNodeBuilderError(f"Could not read {path}: {exc}") from exc


def output_value(output: dict[str, Any], name: str) -> Any:
    """Return the value of one output. Return None for no value and for "null"."""
    value = (output.get(name) or {}).get("value")
    return None if value == "null" else value


def output_text(output: dict[str, Any], name: str) -> str:
    """Return the value of one output as text. Return "" when there is no value."""
    value = output_value(output, name)
    return "" if value is None else str(value)


def first_instance(output: dict[str, Any]) -> dict[str, Any]:
    """Return the VM of the node, or an empty dictionary."""
    instances = output_value(output, "cb_managed_instances") or [{}]
    return instances[0]


def has_masking(output: dict[str, Any]) -> bool:
    """True when the node can hide VPN traffic. The recipes use "true" and "yes"."""
    return output_text(output, "cb_vpn_masking_available").lower() in {"true", "yes"}
