"""The Typer commands. Each command calls one operation."""

from __future__ import annotations

import typer

from vpn_node_builder.commands import deploy, nodes, project


def register_commands(app: typer.Typer) -> None:
    """Attach subcommands to the root Typer application."""
    app.command("init")(project.init)
    app.command("show-regions")(project.show_regions)
    app.command("deploy-node")(deploy.deploy_node)
    app.command("reinit-node")(deploy.reinit_node)
    app.command("destroy-node")(deploy.destroy_node)
    app.command("destroy-all")(deploy.destroy_all)
    app.command("download-vpn-config")(nodes.download_vpn_config)
    app.command("start-tunnel")(nodes.start_tunnel)
    app.command("show-nodes")(nodes.show_nodes)
    app.command("start-node")(nodes.start_node)
    app.command("stop-node")(nodes.stop_node)
    app.command("ssh-node")(nodes.ssh_node)
    app.command("doctor")(project.doctor)
