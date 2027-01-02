"""Typer application entrypoint for the ``vpnb`` CLI."""

from __future__ import annotations

import typer

from vpn_node_builder.commands import register_commands
from vpn_node_builder.commands.nodes import has_terminal, open_dashboard
from vpn_node_builder.core.version import resolve_version

app = typer.Typer(
    name="vpnb",
    help=(
        "Manage personal cloud VPN nodes across multiple cloud regions. "
        "Run vpnb with no command to open the dashboard, or use a command such as "
        "init, show-regions, deploy-node, or show-nodes."
    ),
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"vpnb {resolve_version()}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show version and exit.",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    """Open the dashboard when there is no command. Without a terminal, show the help."""
    if ctx.invoked_subcommand is not None:
        return
    if has_terminal():
        open_dashboard()
    else:
        typer.echo(ctx.get_help())
        raise typer.Exit(code=2)


register_commands(app)


def run() -> None:
    """Console-script entrypoint."""
    app()


if __name__ == "__main__":
    run()
