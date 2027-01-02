"""The main screen of the dashboard."""

from __future__ import annotations

import json
import signal
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Footer, Label, OptionList, Static
from textual.widgets.option_list import Option

from vpn_node_builder.cloud.nodes import NodeRecord
from vpn_node_builder.core.credentials import REQUIRED_CREDENTIALS, configured_clouds
from vpn_node_builder.core.debug import set_debug
from vpn_node_builder.core.environment import BUILD_VARS_FILENAME, CLOUD_CREDS_FILENAME
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.eula import (
    EULA_URL,
    eula_accepted_path,
    is_eula_accepted,
    should_skip_eula,
)
from vpn_node_builder.core.output import capture_output
from vpn_node_builder.core.version import resolve_version
from vpn_node_builder.core.workspace import (
    WorkspaceContext,
    clouds_enabled,
    clouds_with_regions,
    deployment_folder,
    find_working_dir,
    list_child_dirs,
    set_working_dir,
)
from vpn_node_builder.dashboard.actions import (
    NODE_ACTIONS,
    WORKSPACE_ACTIONS,
    node_actions,
    unavailable_reason,
)
from vpn_node_builder.dashboard.dialogs import (
    ChoiceDialog,
    ConfirmDialog,
    DeployChoices,
    DeployDialog,
    MessageDialog,
    VpnUserDialog,
)
from vpn_node_builder.dashboard.output_pane import OutputPane
from vpn_node_builder.operations import destroy, doctor, init, nodes, regions, tunnel, vpn_config
from vpn_node_builder.operations.context import load_soft_environ
from vpn_node_builder.operations.deploy import DeployRequest, deploy
from vpn_node_builder.operations.target import NodeTarget, command_line

_ACTIONS = {action.id: action for action in (*NODE_ACTIONS, *WORKSPACE_ACTIONS)}
_STATE_STYLES = {"running": "green", "stopped": "yellow", "unknown": "red"}


@contextmanager
def _ignore_interrupt() -> Iterator[None]:
    """Ctrl-C must stop only the command that uses the terminal, not vpnb."""
    previous = signal.signal(signal.SIGINT, lambda *_: None)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


class Dashboard(App[None]):
    """Deployed nodes at the top, actions on the left, output on the right."""

    TITLE = "vpnb"
    CSS_PATH = "dashboard.tcss"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("n", "start('new')", "New node"),
        Binding("p", "start('plan')", "Plan"),
        Binding("d", "start('deploy')", "Deploy"),
        Binding("s", "start('ssh')", "SSH"),
        Binding("r", "start('refresh')", "Refresh"),
        Binding("f", "auto_scroll", "Auto-scroll"),
        Binding("z", "wide", "Wide output"),
        Binding("t", "trace", "Trace"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.cwd = Path.cwd()
        self.workspace: WorkspaceContext | None = None
        self.environ: dict[str, str] = {}
        self.records: dict[NodeTarget, NodeRecord] = {}
        self.busy = False
        self.trace_output = False
        self.last_result = ""
        self._refreshing = False
        self._planned: DeployRequest | None = None

    def compose(self) -> ComposeResult:
        yield Static(id="title", markup=False)
        yield DataTable(id="nodes", cursor_type="row")
        with Horizontal(id="body"):
            yield OptionList(id="actions")
            with Vertical(id="right"):
                yield OutputPane(id="output")
                with Horizontal(id="approval"):
                    yield Label(id="approval-text", markup=False)
                    yield Button("Deploy", id="approve", variant="warning", compact=True)
                    yield Button("Cancel", id="reject", compact=True)
        yield Footer()

    def on_mount(self) -> None:
        self.table = self.query_one("#nodes", DataTable)
        self.table.border_title = "Nodes deployed to the cloud"
        self.table.add_columns("Node", "Cloud", "Region", "Address", "Status", "Version")
        self.actions = self.query_one("#actions", OptionList)
        self.actions.border_title = "Actions"
        self.output = self.query_one("#output", OutputPane)
        self.approval = self.query_one("#approval")
        self.approval.display = False
        self._show_title()
        self._show_actions()
        self.table.focus()
        self._open_project()

    # --- Project ---

    def _open_project(self) -> None:
        """Ask before the first change to a directory that is not a project."""
        has_files = any(
            (self.cwd / name).is_file() for name in (CLOUD_CREDS_FILENAME, BUILD_VARS_FILENAME)
        )
        if find_working_dir(self.cwd) is None and not has_files:
            self.push_screen(
                ConfirmDialog(
                    f"This directory is not a vpnb project:\n\n  {self.cwd}\n\n"
                    "Do you want to make the configuration files here?",
                    yes="Create the files",
                    no="Quit",
                ),
                lambda yes: self._check_eula(create_files=True) if yes else self.exit(),
            )
        else:
            self._check_eula()

    def _check_eula(self, *, create_files: bool = False) -> None:
        self.workspace = set_working_dir(cwd=self.cwd)
        root = self.workspace.workspace_root

        def proceed() -> None:
            if create_files:
                self._do_init()
            elif not self._has_control_files():
                self._offer_init()
            else:
                self.refresh_nodes()

        def answer(yes: bool | None) -> None:
            if yes:
                eula_accepted_path(root).touch()
                proceed()
            else:
                self.last_result = "EULA was not accepted."
                self.exit()

        if should_skip_eula() or is_eula_accepted(root):
            proceed()
        else:
            self.push_screen(
                ConfirmDialog(
                    "Before you can deploy Cloud nodes you need to review and accept the "
                    "NovAssist Software End User Agreement. The terms are at:\n\n"
                    f"  {EULA_URL}\n\nDo you agree to the terms?",
                    yes="I agree",
                    no="Quit",
                ),
                answer,
            )

    def _has_control_files(self) -> bool:
        assert self.workspace is not None
        return all(
            (self.workspace.working_dir / name).is_file()
            for name in (CLOUD_CREDS_FILENAME, BUILD_VARS_FILENAME)
        )

    def _offer_init(self) -> None:
        self.push_screen(
            ConfirmDialog(
                "This project does not have all its configuration files. "
                "Do you want to make them?",
                yes="Create the files",
                no="Not now",
            ),
            lambda yes: self._do_init() if yes else None,
        )

    def _show_title(self) -> None:
        name = deployment_folder(self.workspace, self.environ) if self.workspace else "-"
        clouds = ", ".join(configured_clouds(self.environ)) or "no credentials"
        trace = "   trace output: on" if self.trace_output else ""
        self.query_one("#title", Static).update(
            f"vpnb {resolve_version()}   workspace: {name}   clouds: {clouds}{trace}"
        )

    # --- Nodes ---

    def refresh_nodes(self) -> None:
        if self.workspace is not None and not self._refreshing:
            self._refreshing = True
            self.table.border_subtitle = "reading the status..."
            self._read_nodes(self.workspace)

    @work(thread=True)
    def _read_nodes(self, workspace: WorkspaceContext) -> None:
        problem = ""
        with capture_output(lambda _: None):
            environ = load_soft_environ(workspace.working_dir)
            found = nodes.nodes_without_status(workspace.workspace_root, environ)
            self._from_thread(self._show_nodes, found, environ, "reading the status...")
            try:
                if found:
                    found = nodes.nodes_with_status()
            except VpnNodeBuilderError as exc:
                problem = str(exc).splitlines()[0]
                found = [replace(node, state="unknown") for node in found]
        self._from_thread(self._nodes_ready, found, environ, problem)

    def _from_thread(self, callback: Callable[..., Any], *args: Any) -> None:
        if self.is_running:
            self.call_from_thread(callback, *args)

    def _nodes_ready(
        self, found: list[NodeRecord], environ: dict[str, str], problem: str
    ) -> None:
        self._refreshing = False
        subtitle = "" if found else "No nodes have been deployed"
        self._show_nodes(found, environ, problem or subtitle)

    def _show_nodes(
        self, found: list[NodeRecord], environ: dict[str, str], subtitle: str
    ) -> None:
        selected = self.selected_target()
        self.environ = environ
        self.records = {nodes.target_of(node): node for node in found}
        self.table.clear()
        for node in found:
            state = Text(node.state, style=_STATE_STYLES.get(node.state, ""))
            address = node.address or "-"
            self.table.add_row(
                node.node_type, node.cloud, node.region or "-", address, state, node.version or "-"
            )
        if selected in self.records:
            self.table.move_cursor(row=list(self.records).index(selected))
        self.table.border_subtitle = subtitle
        self._show_title()
        self._show_actions()

    def selected_target(self) -> NodeTarget | None:
        targets = list(self.records)
        row = self.table.cursor_row
        return targets[row] if 0 <= row < len(targets) else None

    @on(DataTable.RowHighlighted, "#nodes")
    def _node_changed(self) -> None:
        self._show_actions()

    @on(DataTable.RowSelected, "#nodes")
    def _node_selected(self) -> None:
        self.actions.focus()

    def _reason(self, action_id: str, node: NodeRecord) -> str | None:
        masking = False
        if action_id == "tunnel":
            try:
                output = json.loads(node.output_path.read_text(encoding="utf-8"))
                masking = tunnel.has_masking(output)
            except (OSError, ValueError):
                masking = False
        return unavailable_reason(_ACTIONS[action_id], node, masking=masking)

    def _show_actions(self) -> None:
        options: list[Option] = []
        target = self.selected_target()
        if target:
            node = self.records[target]
            options.append(Option(Text(target.label, style="bold"), disabled=True))
            for action in node_actions(node):
                reason = self._reason(action.id, node)
                label = f"  {action.label}" + (f" ({reason})" if reason else "")
                options.append(Option(label, id=action.id, disabled=bool(reason)))
        options.append(Option(Text("Workspace", style="bold"), disabled=True))
        for action in WORKSPACE_ACTIONS:
            options.append(Option(f"  {action.label}", id=action.id))

        index = self.actions.highlighted
        old = self.actions.get_option_at_index(index).id if index is not None else None
        self.actions.set_options(options)
        ids = [option.id for option in options]
        if old in ids and not options[ids.index(old)].disabled:
            self.actions.highlighted = ids.index(old)

    # --- Actions ---

    @on(OptionList.OptionSelected, "#actions")
    def _action_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_id:
            self.action_start(event.option_id)

    def action_start(self, action_id: str) -> None:
        """Start the action, if the workspace and the node permit it."""
        if self.workspace is None:
            return
        if action_id == "refresh":
            self.refresh_nodes()
            return
        target = self.selected_target()
        if _ACTIONS[action_id] in NODE_ACTIONS:
            if target is None:
                self.notify("Select a node first.", severity="warning")
                return
            reason = self._reason(action_id, self.records[target])
            if reason:
                self.notify(f"Not possible: {reason}.", severity="warning")
                return
        if action_id == "password":
            assert target is not None
            node = self.records[target]
            self.push_screen(
                MessageDialog(
                    f"Administrator of {target.label}",
                    f"User:     {node.root_user}\nPassword: {node.root_passwd}",
                )
            )
            return
        if self.busy:
            self.notify("Wait until the operation is complete.", severity="warning")
            return
        if action_id not in {"init", "doctor"} and not self._has_control_files():
            self._offer_init()
            return
        handler = getattr(self, f"_do_{action_id}")
        if _ACTIONS[action_id] in NODE_ACTIONS:
            handler(target)
        else:
            handler()

    def _do_plan(self, target: NodeTarget) -> None:
        self._deploy(DeployRequest(target, show=True))

    def _do_deploy(self, target: NodeTarget) -> None:
        self._open_deploy_form("Apply configuration changes", DeployRequest(target))

    def _do_upgrade(self, target: NodeTarget) -> None:
        self._open_deploy_form(
            "Replace the VM, keep the data", DeployRequest(target, upgrade=True)
        )

    def _do_rebuild(self, target: NodeTarget) -> None:
        self._open_deploy_form(
            "Rebuild the VM, delete the data", DeployRequest(target, rebuild=True)
        )

    def _open_deploy_form(self, title: str, base: DeployRequest) -> None:
        dialog = DeployDialog(
            f"{title}: {base.target.label}", base=base, debug=self.trace_output
        )
        self.push_screen(dialog, self._deploy_form_closed)

    def _do_new(self) -> None:
        assert self.workspace is not None
        configured = configured_clouds(self.environ)
        enabled = clouds_enabled(self.environ)
        usable = [
            cloud
            for cloud in sorted(enabled)
            if cloud in configured or cloud not in REQUIRED_CREDENTIALS
        ]
        root = self.workspace.template_dir
        recipes = {
            name: [cloud for cloud in list_child_dirs(root / name) if cloud in usable]
            for name in list_child_dirs(root)
        }
        choices = DeployChoices(
            # Show a node type that the user can deploy first.
            recipes=dict(sorted(recipes.items(), key=lambda item: item[0] != "sandbox")),
            clouds=usable,
            clouds_with_regions=clouds_with_regions(self.environ),
            clouds_without_credentials=[c for c in REQUIRED_CREDENTIALS if c not in configured],
            existing=frozenset(self.records),
            regions_of=regions.regions_of,
        )
        self.push_screen(
            DeployDialog("Deploy a new node", choices=choices, debug=self.trace_output),
            self._deploy_form_closed,
        )

    def _deploy_form_closed(self, request: DeployRequest | None) -> None:
        if request is not None:
            self._confirm_deploy(request)

    def _confirm_deploy(self, request: DeployRequest) -> None:
        """Deploy. A rebuild deletes data, so ask the user to type the region."""
        if request.rebuild and not request.show:
            self._confirm_typed(
                f"This replaces the VM of {request.target.label} and DELETES its data volume.",
                request.target,
                "Rebuild",
                lambda: self._deploy(request),
            )
        else:
            self._deploy(request)

    def _confirm_typed(
        self, text: str, target: NodeTarget, yes: str, proceed: Callable[[], None]
    ) -> None:
        self.push_screen(
            ConfirmDialog(text, yes=yes, expected=target.region or target.cloud),
            lambda accepted: proceed() if accepted else None,
        )

    def _deploy(self, request: DeployRequest) -> None:
        def planned() -> None:
            # The plan already did -c and -i. The deploy must not do them again.
            self._planned = replace(request, show=False, clean=False, init=False)
            self.query_one("#approval-text", Label).update(
                f"Deploy this plan to {request.target.label}?"
            )
            self.approval.display = True

        self._run(
            f"{'plan' if request.show else 'deploy'} {request.target.label}",
            request.command(debug=self.trace_output),
            lambda: deploy(request),
            log=self._log_path(request.target, "plan.log" if request.show else "apply.log"),
            done=planned if request.show else None,
        )

    @on(Button.Pressed, "#approve")
    def _approve_plan(self) -> None:
        request = self._planned
        if request and not self.busy:
            self._close_approval()
            self._confirm_deploy(request)

    @on(Button.Pressed, "#reject")
    def _close_approval(self) -> None:
        self._planned = None
        self.approval.display = False
        self.output.focus()

    def _do_download(self, target: NodeTarget) -> None:
        def closed(values: tuple[str, str] | None) -> None:
            if values is None:
                return
            user, password = values
            options = ["-u", user, "-p", "<password>"]
            self._run(
                f"download {target.label}",
                command_line("download-vpn-config", target, options, debug=self.trace_output),
                lambda: vpn_config.download_vpn_config(target, user=user, password=password),
            )

        self.push_screen(VpnUserDialog(), closed)

    def _do_ssh(self, target: NodeTarget) -> None:
        self._run_in_terminal(
            f"SSH {target.label}",
            command_line("ssh-node", target, debug=self.trace_output),
            lambda: nodes.ssh_command(target),
            "Use 'exit' to go back to the dashboard.",
        )

    def _do_tunnel(self, target: NodeTarget) -> None:
        def closed(tunnel_type: str | None) -> None:
            if tunnel_type is None:
                return
            self._run_in_terminal(
                f"tunnel {target.label}",
                command_line(
                    "start-tunnel", target, ["-t", tunnel_type], debug=self.trace_output
                ),
                lambda: tunnel.prepare_tunnel(target, tunnel_type),
                "Press Ctrl-C to stop the tunnel and go back to the dashboard.",
            )

        types = sorted(tunnel.TUNNEL_TYPES, key=lambda name: name != "udp_over_tcp")
        self.push_screen(ChoiceDialog("Tunnel type", types, yes="Start"), closed)

    def _do_stop(self, target: NodeTarget) -> None:
        self._run_simple("stop", "stop-node", target, lambda: nodes.stop(target))

    def _do_start(self, target: NodeTarget) -> None:
        self._run_simple("start", "start-node", target, lambda: nodes.start(target))

    def _do_reinit(self, target: NodeTarget) -> None:
        self._run_simple("initialize", "reinit-node", target, lambda: destroy.reinit(target))

    def _do_destroy(self, target: NodeTarget) -> None:
        self._confirm_typed(
            f"This destroys {target.label} and its data.",
            target,
            "Destroy",
            lambda: self._run_simple(
                "destroy", "destroy-node", target, lambda: destroy.destroy(target)
            ),
        )

    def _do_regions(self) -> None:
        clouds = configured_clouds(self.environ)
        if not clouds:
            self.notify("Set the credentials of a cloud in cloud-creds.sh.", severity="warning")
            return

        def closed(cloud: str | None) -> None:
            if cloud:
                self._run(
                    f"regions of {cloud}",
                    command_line("show-regions", options=[cloud]),
                    lambda: regions.show_regions(cloud),
                )

        self.push_screen(ChoiceDialog("Show the regions of a cloud", clouds, yes="Show"), closed)

    def _do_doctor(self) -> None:
        self._run("check", command_line("doctor"), doctor.doctor)

    def _do_init(self) -> None:
        self._run("create configuration files", command_line("init"), init.init)

    def _do_destroy_all(self) -> None:
        def confirm(plan: destroy.DestroyAllPlan) -> None:
            if not plan.nodes:
                self.notify("There are no nodes to destroy.")
                return
            self.push_screen(
                ConfirmDialog(
                    "The following will be destroyed:\n\n" + destroy.describe_destroy_all(plan),
                    yes="Destroy all",
                    expected=plan.base_name,
                ),
                lambda yes: self._run(
                    "destroy all",
                    command_line("destroy-all", debug=self.trace_output),
                    lambda: destroy.destroy_all(plan),
                )
                if yes
                else None,
            )

        command = command_line("destroy-all", debug=self.trace_output)
        self._run("find all nodes", command, destroy.plan_destroy_all, done=confirm)

    # --- Operations ---

    def _log_path(self, target: NodeTarget, name: str) -> Path:
        assert self.workspace is not None
        return self.workspace.workspace_root.joinpath(*target.label.split("/"), name)

    def _run_simple(
        self, title: str, command: str, target: NodeTarget, operation: Callable[[], None]
    ) -> None:
        self._run(
            f"{title} {target.label}",
            command_line(command, target, debug=self.trace_output),
            operation,
            log=self._log_path(target, "apply.log"),
        )

    def _run(
        self,
        title: str,
        command: str,
        operation: Callable[[], Any],
        *,
        log: Path | None = None,
        done: Callable[..., None] | None = None,
    ) -> None:
        """Run ``operation`` in a thread and show its output.

        ``done`` runs after success. It gets the result, if there is one.
        """
        self.busy = True
        self._planned = None
        self.approval.display = False
        self.output.start(f"{title}: running")
        self.output.add(Text(f"$ {command}\n", style="bold cyan"))
        self.output.focus()
        self._work(title, operation, log, done)

    @work(thread=True)
    def _work(
        self,
        title: str,
        operation: Callable[[], Any],
        log: Path | None,
        done: Callable[..., None] | None,
    ) -> None:
        started = time.time()
        result: Any = None
        error = ""
        set_debug(self.trace_output)
        with capture_output(lambda content: self._from_thread(self.output.add, content)):
            try:
                result = operation()
            except VpnNodeBuilderError as exc:
                error = str(exc)
            except Exception as exc:  # noqa: BLE001 - the dashboard must stay open
                error = f"{type(exc).__name__}: {exc}"
            finally:
                set_debug(False)
        try:
            new_log = log if log and log.stat().st_mtime >= started - 1 else None
        except OSError:
            new_log = None
        self._from_thread(self._finished, title, result, error, new_log, done)

    def _finished(
        self,
        title: str,
        result: Any,
        error: str,
        log: Path | None,
        done: Callable[..., None] | None,
    ) -> None:
        self.busy = False
        if error:
            self.output.add(Text(f"\nERROR! {error}", style="red"))
            self.notify("The operation failed. Read the output.", severity="error")
        state = "failed" if error else "complete"
        self.output.status = f"{title}: {state}"
        self.last_result = f"vpnb {title}: {state}"
        if log:
            assert self.workspace is not None
            path = log.relative_to(self.workspace.working_dir)
            self.output.add(Text(f"\nFull log: {path}", style="dim"))
            self.last_result += f" (log: {path})"
        self.refresh_nodes()
        if done and not error:
            done() if result is None else done(result)

    def _run_in_terminal(
        self, title: str, command: str, prepare: Callable[[], list[str]], hint: str
    ) -> None:
        """Give the terminal to the command that ``prepare`` returns."""

        def ready(args: list[str]) -> None:
            with self.suspend(), _ignore_interrupt():
                print(f"\n{title}. {hint}\n", flush=True)
                code = subprocess.run(args, check=False).returncode
            self.output.add(Text(f"{title}: ended (code {code})"))
            self.refresh_nodes()

        self._run(title, command, prepare, done=ready)

    # --- Keys ---

    def action_auto_scroll(self) -> None:
        self.output.set_auto_scroll(not self.output.auto_scroll)

    def action_wide(self) -> None:
        self.query_one("#body").toggle_class("wide")
        self.call_after_refresh(self.output.wrap_again)

    def action_trace(self) -> None:
        self.trace_output = not self.trace_output
        self._show_title()

    async def action_quit(self) -> None:
        if self.busy:
            self.notify("You can quit when the operation is complete.", severity="warning")
        else:
            self.exit()
