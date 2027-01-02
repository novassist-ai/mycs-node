"""Make the configuration files of a project."""

from __future__ import annotations

from pathlib import Path

from vpn_node_builder.core.eula import check_eula
from vpn_node_builder.core.init_files import initialize_control_files
from vpn_node_builder.core.output import emit
from vpn_node_builder.core.workspace import set_working_dir


def init() -> None:
    """Make the configuration files that do not exist."""
    workspace = set_working_dir(cwd=Path.cwd())
    check_eula(workspace.workspace_root)
    result = initialize_control_files(workspace.working_dir)

    emit("\n[green]Creating control files in current folder...[/green]")
    for name in result.created:
        emit(f"  [green]created[/green]  {name}")
    for name in result.skipped:
        emit(f"  [dim]skipped[/dim]  {name} (already exists)")

    if not result.created:
        emit("\n[dim]Nothing to do — control files already present.[/dim]")
    else:
        emit(
            "\n[green]Edit the new files, or use the dashboard, to set your cloud credentials and "
            "deployment settings before running deploy commands.[/green]"
        )
