"""The full-screen dashboard. This is the only part of vpnb that uses Textual.

- ``app``: the screen, the keys, and the thread that runs an operation.
- ``actions``: the actions, and the command that each action matches.
- ``node_table``, ``action_list``, ``output_pane``: the three parts of the screen.
- ``dialogs``: the questions and the deploy options.
- ``settings_dialogs``: the cloud credentials and the deployment settings.
"""

from __future__ import annotations

import os


def run_dashboard() -> None:
    """Show the dashboard until the user quits."""
    # For smooth scrolling, Textual asks the terminal for the mouse position in
    # pixels. iTerm2 does not do this correctly, and then the clicks go to the wrong
    # position. Textual cannot recognize iTerm2 from a Docker container. Textual
    # reads this variable when Python imports it.
    os.environ.setdefault("TEXTUAL_SMOOTH_SCROLL", "0")

    from vpn_node_builder.core.output import emit_line
    from vpn_node_builder.dashboard.app import Dashboard

    app = Dashboard()
    app.run()
    # The full screen is gone. Leave the last result in the terminal.
    if app.last_result:
        emit_line(app.last_result)
