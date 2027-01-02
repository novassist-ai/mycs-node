"""Identify one node, and describe an operation as a direct command."""

from __future__ import annotations

import shlex
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class NodeTarget:
    node_type: str
    cloud: str
    region: str | None = None

    @property
    def label(self) -> str:
        return "/".join(part for part in (self.node_type, self.cloud, self.region) if part)

    def args(self) -> list[str]:
        region = ["-r", self.region] if self.region else []
        return [self.node_type, self.cloud, *region]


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
