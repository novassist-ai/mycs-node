"""Identify one node, and describe an operation as a direct command."""

from __future__ import annotations

import shlex
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class NodeTarget:
    """The arguments that select one node: ``<NODE_TYPE> <CLOUD> -r <REGION>``."""

    node_type: str
    cloud: str
    region: str | None = None

    @property
    def label(self) -> str:
        """The name of the node in messages, and its path in the workspace."""
        return path_label(self.node_type, self.cloud, self.region)

    def args(self) -> list[str]:
        region = ["-r", self.region] if self.region else []
        return [self.node_type, self.cloud, *region]


def path_label(*parts: str | None) -> str:
    """Join the parts that exist, for example ``aws/us-east-1``."""
    return "/".join(part for part in parts if part)


def command_line(
    command: str,
    target: NodeTarget | None = None,
    options: Sequence[str] = (),
    *,
    debug: bool = False,
) -> str:
    """Return the ``vpnb`` command that does the same operation."""
    args = [command, *(target.args() if target else ()), *options]
    return shlex.join(["vpnb", *args, *(["-d"] if debug else [])])
