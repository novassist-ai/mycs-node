"""The full-screen dashboard. This is the only part of vpnb that uses Textual.

- ``app``: the screen, the keys, and the thread that runs an operation.
- ``actions``: the actions, and the command that each action matches.
- ``node_table``, ``action_list``, ``output_pane``: the three parts of the screen.
- ``dialogs``: the questions and the deploy options.
- ``settings_dialogs``: the cloud credentials and the deployment settings.
"""

from __future__ import annotations


def run_dashboard() -> None:
    """Show the dashboard until the user quits."""
    from vpn_node_builder.core.output import emit_line
    from vpn_node_builder.dashboard.app import Dashboard

    app = Dashboard()
    app.run()
    # The full screen is gone. Leave the last result in the terminal.
    if app.last_result:
        emit_line(app.last_result)
