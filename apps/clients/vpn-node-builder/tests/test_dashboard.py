from __future__ import annotations

import asyncio
import contextlib
import os
import pty
import select
import signal
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest
from rich.text import Text
from textual import events
from textual.pilot import Pilot
from textual.widgets import Button, Checkbox, Input, Label, Select, Static
from typer.main import get_command

from tests.fake_tools import make_project
from vpn_node_builder.cli import app as cli
from vpn_node_builder.core import clipboard
from vpn_node_builder.core.credentials import REQUIRED_CREDENTIALS
from vpn_node_builder.dashboard.actions import (
    ACTIONS,
    EXCLUDED_OPTIONS,
)
from vpn_node_builder.dashboard.app import Dashboard
from vpn_node_builder.dashboard.dialogs import ConfirmDialog, DeployDialog, MessageDialog
from vpn_node_builder.dashboard.settings_dialogs import CredentialsDialog, SettingsDialog
from vpn_node_builder.operations.target import NodeTarget

COOKBOOK = Path(__file__).resolve().parents[4] / "cloud" / "cookbook"
NODE = NodeTarget("sandbox", "aws", "us-east-1")
# These are gray in a project that has no router.
ROUTER_ACTIONS = {"router_status", "router_disconnect", "router_remove"}


class Session:
    """A dashboard in a project with fake tools."""

    def __init__(self, project: Path, home: Path) -> None:
        self.project = project
        self.home = home
        self.app = Dashboard()
        self.pilot: Pilot[None]

    async def until(self, condition: Callable[[], object]) -> None:
        for _ in range(500):
            if condition():
                return
            await self.pilot.pause(0.02)
        raise AssertionError("The condition did not become true.\n" + self.text())

    async def ready(self) -> None:
        """Wait until there is no operation and no status request."""
        await self.until(lambda: not self.app.busy and not self.app._refreshing)
        await self.pilot.pause()

    def text(self) -> str:
        return "\n".join(line.text for line in self.app.output.lines)

    def calls(self, tool: str = "terraform") -> list[str]:
        lines = (self.home / "calls").read_text().splitlines()
        return [line for line in lines if line.startswith(tool)]

    def status(self) -> str:
        return str(self.app.table.get_row_at(0)[4])


def dashboard_test(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    steps: Callable[[Session], Awaitable[None]],
    *,
    node: bool = True,
    prepare: Callable[[Path], None] = lambda project: None,
) -> None:
    # Do not change the clipboard of the computer that runs the tests.
    monkeypatch.setattr(clipboard, "_has_pbcopy", lambda: False)
    project, environ = make_project(tmp_path, COOKBOOK, node=node)
    prepare(project)
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(project)

    async def run() -> None:
        session = Session(project, tmp_path / "home")
        async with session.app.run_test(size=(120, 40)) as session.pilot:
            await session.pilot.pause()
            await steps(session)

    asyncio.run(run())


def _make_empty(project: Path) -> None:
    for path in list(project.iterdir()):
        path.unlink()


def test_each_command_and_option_is_in_the_dashboard() -> None:
    """Add a new command or option to ``dashboard/actions.py`` too."""
    offered: dict[str, set[str]] = {}
    for action in ACTIONS.values():
        assert hasattr(Dashboard, f"_do_{action.id}")
        if action.command:
            offered.setdefault(action.command, set()).update(action.options)
    # The node comes from the table or the form. The "t" key sets debug.
    common = {"node_type", "cloud", "region", "debug"}
    commands = get_command(cli).commands
    assert set(commands) == set(offered)
    for name, command in commands.items():
        options = {param.name for param in command.params} - common
        assert options - EXCLUDED_OPTIONS.get(name, set()) == offered[name], name


def test_start_shows_nodes_and_their_status(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        assert s.app.table.selected == NODE
        assert s.status() == "running"
        title = str(s.app.query_one("#title", Static).content)
        assert "workspace: my-nodes" in title
        assert "clouds: aws" in title
        labels = {o.id: o for o in s.app.actions.options}
        assert "start" not in labels
        assert not labels["ssh"].disabled
        assert labels["tunnel"].disabled
        assert str(labels["tunnel"].prompt).strip() == "Start a tunnel"
        # The administrator password appears only after the user asks for it.
        await s.pilot.press("t")
        s.app.action_start("password")
        await s.pilot.pause()
        assert isinstance(s.app.screen, MessageDialog)
        copied: list[str] = []
        monkeypatch.setattr(s.app, "copy_to_clipboard", copied.append)
        await s.pilot.click("#copy")
        assert copied == ["s3cret-admin"]
        # With the macOS launcher, the copy does not need the terminal.
        monkeypatch.setenv(clipboard.CLIPBOARD_REQUEST_ENV, "request")
        sent: list[str] = []
        monkeypatch.setattr(clipboard, "copy", lambda text: not sent.append(text))
        # A button ignores a click immediately after a click.
        await s.until(lambda: not s.app.screen.query_one("#copy").has_class("-active"))
        await s.pilot.click("#copy")
        await s.until(lambda: sent == ["s3cret-admin"])
        assert s.calls() == []

    dashboard_test(tmp_path, monkeypatch, steps)


def test_each_action_has_one_line_and_a_tooltip_tells_why_it_is_gray(
    tmp_path, monkeypatch
) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        actions = s.app.actions

        def rows() -> list[str]:
            return [actions.render_line(row).text.strip() for row in range(actions.size.height)]

        numbers = {option.id: number for number, option in enumerate(actions.options)}
        await s.pilot.hover(actions, offset=(8, numbers["tunnel"] + 1))
        assert actions.tooltip == "Not possible: no traffic masking."
        await s.pilot.hover(actions, offset=(8, numbers["ssh"] + 1))
        assert actions.tooltip == "SSH to the node to troubleshoot it."
        await s.pilot.hover(actions, offset=(8, numbers["plan"] + 1))
        assert actions.tooltip is None

        # A small terminal adds a scrollbar, and a narrow list cuts the long lines.
        await s.pilot.resize_terminal(80, 24)
        actions.styles.width = 24
        await s.pilot.pause()
        names = [str(option.prompt).strip() for option in actions.options]
        for name, row in zip(names, rows(), strict=False):
            assert row == name or (row.endswith("…") and name.startswith(row[:-1].rstrip()))
        assert any(row.endswith("…") for row in rows())

    dashboard_test(tmp_path, monkeypatch, steps)


def test_plan_then_deploy(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        await s.pilot.press("p")
        await s.until(lambda: s.app.approval.display)
        await s.ready()
        assert "$ vpnb deploy-node sandbox aws -r us-east-1 -s" in s.text()
        assert "successfully initialized" in s.text()
        assert "plan line 59" in s.text()
        assert "Full log: .workspace/run/sandbox/aws/us-east-1/plan.log" in s.text()
        assert not any("apply" in call for call in s.calls())
        # The question is in the border of the output pane, and stays there when the plan scrolls.
        pane = s.app.query_one("#right")
        assert "plan sandbox/aws/us-east-1: complete" in str(pane.border_title)
        for key in ("end", "home"):
            await s.pilot.press(key)
            await s.pilot.pause()
            assert pane.content_region.contains_region(s.app.approval.region)
            assert s.app.approval.region.y >= s.app.output.region.bottom
        # The buttons must also be fully visible in a small terminal.
        await s.pilot.resize_terminal(80, 24)
        await s.pilot.pause()
        for name in ("#approve", "#reject"):
            button = s.app.query_one(name)
            assert s.app.approval.content_region.contains_region(button.region)
        await s.pilot.click("#approve")
        await s.until(lambda: "apply line 59" in s.text())
        await s.ready()
        assert s.app.last_result.startswith("vpnb deploy sandbox/aws/us-east-1: complete")
        assert not s.app.approval.display

    dashboard_test(tmp_path, monkeypatch, steps)


def test_rebuild_preview_changes_nothing_and_deploy_needs_the_region(
    tmp_path, monkeypatch
) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        s.app.action_start("rebuild")
        await s.pilot.pause()
        assert isinstance(s.app.screen, DeployDialog)
        command = str(s.app.screen.query_one("#command", Static).content)
        assert command == "Command: vpnb deploy-node sandbox aws -r us-east-1 -b"
        await s.pilot.click("#plan")
        await s.until(lambda: s.app.approval.display)
        plan = s.calls()[-1]
        assert plan.startswith("terraform plan -replace=module.bootstrap.aws_instance.bastion")
        assert "-replace=module.bootstrap.aws_ebs_volume.bastion-data" in plan

        await s.pilot.click("#approve")
        await s.pilot.pause()
        dialog = s.app.screen
        assert isinstance(dialog, ConfirmDialog)
        assert dialog.query_one("#yes", Button).disabled
        await s.pilot.press(*"us-east-2")
        assert dialog.query_one("#yes", Button).disabled
        await s.pilot.press("backspace", "1")
        await s.pilot.click("#yes")
        await s.until(lambda: any("apply" in call for call in s.calls()))
        await s.ready()
        apply = next(call for call in s.calls() if "apply" in call)
        assert "-replace=module.bootstrap.aws_ebs_volume.bastion-data" in apply
        assert not any("taint" in call for call in s.calls())

    dashboard_test(tmp_path, monkeypatch, steps)


def test_scroll_up_pauses_and_bottom_resumes(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        output = s.app.output
        output.focus()

        async def add_lines() -> None:
            for number in range(50):
                output.add(Text(f"line {number}"))
            await s.pilot.pause()

        async def wheel(event: type[events.MouseEvent], times: int) -> None:
            for _ in range(times):
                output.post_message(event(output, 1, 1, 0, 0, 0, False, False, False))
            await s.pilot.pause()

        await add_lines()
        assert output.auto_scroll
        assert output.scroll_y == output.max_scroll_y > 0

        for scroll_up in (
            lambda: s.pilot.press("pageup"),
            lambda: s.pilot.press("up"),
            lambda: wheel(events.MouseScrollUp, 1),
        ):
            await scroll_up()
            await s.pilot.pause(0.3)
            position = output.scroll_y
            assert position < output.max_scroll_y
            await add_lines()
            assert output.scroll_y == position
            assert "paused" in str(output.parent.border_subtitle)
            await s.pilot.press("f")
            await s.pilot.pause()
            assert output.scroll_y == output.max_scroll_y

        await wheel(events.MouseScrollUp, 1)
        assert not output.auto_scroll
        await wheel(events.MouseScrollDown, 3)
        assert output.auto_scroll

        lines = len(output.lines)
        await s.pilot.press("z")
        await s.pilot.pause()
        assert len(output.lines) == lines

    dashboard_test(tmp_path, monkeypatch, steps)


def test_one_operation_at_a_time_and_no_exit_before_its_end(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        (s.home / "wait").touch()
        await s.pilot.press("p")
        await s.until(lambda: "plan line 59" in s.text())
        await s.pilot.press("p", "q")
        await s.pilot.pause()
        assert s.app.busy
        assert s.app.is_running
        (s.home / "wait").unlink()
        await s.ready()
        assert len([call for call in s.calls() if " plan" in call]) == 1

    dashboard_test(tmp_path, monkeypatch, steps)


def test_failed_operation_keeps_the_dashboard_open(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        (s.home / "fail").touch()
        await s.ready()
        await s.pilot.press("p")
        await s.until(lambda: "failed" in s.app.output.status)
        assert "the cloud said no [red]" in s.text()
        assert "ERROR!" in s.text()
        assert not s.app.approval.display

    dashboard_test(tmp_path, monkeypatch, steps)


def test_failed_first_deployment_can_be_deployed_again_or_destroyed(
    tmp_path, monkeypatch
) -> None:
    async def steps(s: Session) -> None:
        async def deploy_again() -> None:
            s.app.action_start("deploy")
            await s.pilot.pause()
            assert s.app.screen.query_one("#idle", Checkbox).value
            s.app.screen.query_one("#deploy", Button).press()
            await s.pilot.pause()
            await s.ready()

        await s.ready()
        (s.home / "fail").touch()
        await s.pilot.press("n")
        await s.pilot.pause()
        region = s.app.screen.query_one("#region", Select)
        await s.until(lambda: not region.disabled)
        region.value = "us-east-1"
        await s.pilot.pause()
        s.app.screen.query_one("#deploy", Button).press()
        await s.until(lambda: s.app.table.selected == NODE)
        await s.ready()
        assert s.status() == "failed"
        labels = {o.id: str(o.prompt) for o in s.app.actions.options if o.id}
        assert "Deploy again" in labels["deploy"]
        assert {"error", "destroy"} < labels.keys()
        assert not {"ssh", "stop", "start", "password", "rebuild"} & labels.keys()
        await s.pilot.press("s")
        assert not isinstance(s.app.screen, MessageDialog)

        s.app.action_start("error")
        await s.pilot.pause()
        assert isinstance(s.app.screen, MessageDialog)
        shown = " ".join(str(label.content) for label in s.app.screen.query(Label))
        assert "Error: the cloud said no [red]" in shown
        assert "us-east-1/apply.log" in shown
        await s.pilot.press("escape")

        await deploy_again()
        assert s.status() == "failed"
        s.app.action_start("destroy")
        await s.pilot.pause()
        await s.pilot.press("escape")
        (s.home / "fail").unlink()
        await deploy_again()
        assert s.status() == "running"
        assert "error" not in {o.id for o in s.app.actions.options}

        # A failed change of a deployed node keeps its state and its actions.
        (s.home / "fail").touch()
        s.app.action_start("deploy")
        await s.pilot.pause()
        assert not s.app.screen.query_one("#idle", Checkbox).value
        s.app.screen.query_one("#deploy", Button).press()
        await s.pilot.pause()
        await s.ready()
        assert s.status() == "running (last change failed)"
        assert {"error", "ssh"} < {o.id for o in s.app.actions.options}

    dashboard_test(tmp_path, monkeypatch, steps, node=False)


def test_destroy_removes_a_failed_deployment(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        assert s.status() == "failed"
        s.app.action_start("destroy")
        await s.pilot.pause()
        await s.pilot.press(*"us-east-1")
        await s.pilot.click("#yes")
        await s.until(lambda: not s.app.table.records)
        await s.ready()
        assert any("destroy" in call for call in s.calls())

    def failed(project: Path) -> None:
        run_dir = project / ".workspace/run/sandbox/aws/us-east-1"
        (run_dir / "output.json").unlink()
        (run_dir / "apply.log").write_text("Error: no quota")

    dashboard_test(tmp_path, monkeypatch, steps, prepare=failed)


def test_stop_and_destroy(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        s.app.action_start("stop")
        await s.until(lambda: s.status() == "stopped")
        await s.ready()
        assert "start" in {o.id for o in s.app.actions.options}
        s.app.action_start("destroy")
        await s.pilot.pause()
        await s.pilot.press(*"us-east-1")
        await s.pilot.click("#yes")
        await s.until(lambda: any("destroy" in call for call in s.calls()))
        await s.until(lambda: not s.app.table.records)
        assert s.app.table.border_subtitle

    dashboard_test(tmp_path, monkeypatch, steps)


def test_destroy_all_needs_the_workspace_name(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        s.app.action_start("destroy_all")
        await s.until(lambda: isinstance(s.app.screen, ConfirmDialog))
        await s.pilot.pause()
        assert s.app.screen.query_one("#yes", Button).disabled
        await s.pilot.press(*"my-nodes")
        assert not s.app.screen.query_one("#yes", Button).disabled
        await s.pilot.press("escape")
        await s.pilot.pause()
        assert not any("destroy" in call for call in s.calls())

    dashboard_test(tmp_path, monkeypatch, steps)


def test_deploy_form_for_a_new_node(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        await s.pilot.press("n")
        await s.pilot.pause()
        dialog = s.app.screen
        assert isinstance(dialog, DeployDialog)
        region = dialog.query_one("#region", Select)
        await s.until(lambda: not region.disabled)
        assert dialog.query_one("#deploy", Button).disabled
        assert ("us-east-1   (has a node)", "us-east-1") in region._options
        region.value = "eu-west-1"
        dialog.query_one("#idle", Checkbox).value = False
        await s.pilot.pause()
        command = str(dialog.query_one("#command", Static).content)
        assert command == "Command: vpnb deploy-node sandbox aws -r eu-west-1 -a"
        dialog.query_one("#deploy", Button).press()
        await s.until(lambda: len(s.app.table.records) == 2)
        await s.ready()

    dashboard_test(tmp_path, monkeypatch, steps)


def _remove_address(project: Path) -> None:
    (project / "build-vars.sh").write_text("export TF_VAR_vpn_type=ipsec\n")


def _disabled(s: Session) -> set[str]:
    return {o.id for o in s.app.actions.options if o.id and o.disabled}


def test_a_new_node_needs_a_permanent_address(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        assert {"new", "rebuild"} <= _disabled(s)
        # A node that exists can still change.
        assert not {"plan", "deploy", "upgrade"} & _disabled(s)
        await s.pilot.press("n")
        await s.pilot.pause()
        assert not isinstance(s.app.screen, DeployDialog)

        # The actions are available as soon as the settings are correct.
        await s.pilot.press("v")
        await s.pilot.pause()
        dialog = s.app.screen
        dialog.query_one("#TF_VAR_attach_dns_zone", Select).value = "true"
        dialog.query_one("#TF_VAR_aws_dns_zone", Input).value = "example.com"
        dialog.query_one("#save", Button).press()
        await s.pilot.pause()
        await s.ready()
        assert not {"new", "rebuild"} & _disabled(s)

    dashboard_test(tmp_path, monkeypatch, steps, prepare=_remove_address)


def test_a_failed_deployment_needs_a_permanent_address(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        assert _disabled(s) - ROUTER_ACTIONS == {"new", "plan", "deploy"}

    def prepare(project: Path) -> None:
        _remove_address(project)
        run_dir = project / ".workspace/run/sandbox/aws/us-east-1"
        (run_dir / "output.json").unlink()
        (run_dir / "apply.log").write_text("Error: no quota")

    dashboard_test(tmp_path, monkeypatch, steps, prepare=prepare)


def test_deploy_form_refuses_a_cloud_without_a_permanent_address(tmp_path, monkeypatch) -> None:
    """Azure needs no address settings, so the form opens, but AWS is not possible."""

    async def steps(s: Session) -> None:
        await s.ready()
        assert "new" not in _disabled(s)
        await s.pilot.press("n")
        await s.pilot.pause()
        form = s.app.screen
        form.query_one("#cloud", Select).value = "aws"
        region = form.query_one("#region", Select)
        await s.pilot.pause()  # The form reads the regions again.
        await s.until(lambda: not region.disabled)
        region.value = "eu-west-1"
        await s.pilot.pause()
        command = form.query_one("#command", Static)
        assert str(command.content).startswith("Not possible: the deployment settings have no")
        assert form.query_one("#deploy", Button).disabled
        assert form.query_one("#plan", Button).disabled
        # A recipe that uses a different node has no address of its own.
        form.query_one("#type", Select).value = "Other (node:cookbook:recipe)"
        await s.pilot.pause()
        form.query_one("#other", Input).value = "sandbox:book:app"
        form.query_one("#cloud", Select).value = "aws"
        await s.pilot.pause()
        await s.until(lambda: not region.disabled)
        region.value = "eu-west-1"
        await s.pilot.pause()
        assert str(command.content).startswith("Command: vpnb")
        assert not form.query_one("#deploy", Button).disabled

    def prepare(project: Path) -> None:
        _remove_address(project)
        with (project / "cloud-creds.sh").open("a") as creds:
            creds.writelines(f"export {name}=x\n" for name in REQUIRED_CREDENTIALS["azure"])

    dashboard_test(tmp_path, monkeypatch, steps, prepare=prepare)


def test_a_click_outside_an_open_list_closes_it(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        await s.pilot.press("n")
        await s.pilot.pause()
        form = s.app.screen
        region = form.query_one("#region", Select)
        await s.until(lambda: not region.disabled)
        node_type = form.query_one("#type", Select)
        for target, offset in (
            (".heading", (1, 0)),  # A text in the dialog.
            (None, (0, 0)),  # The area around the dialog.
            ("#region", (5, 1)),  # A different list.
            ("#type", (5, 1)),  # The list itself.
        ):
            await s.pilot.click("#type")
            await s.pilot.pause()
            assert node_type.expanded
            await s.pilot.mouse_down(target, offset=offset)
            await s.pilot.pause(0.1)  # A user does not release the button immediately.
            await s.pilot.mouse_up(target, offset=offset)
            await s.pilot.pause()
            assert not node_type.expanded
            assert s.app.screen is form
            if region.expanded:
                await s.pilot.press("escape")
                await s.pilot.pause()

        # A click in the list must still select a value.
        await s.pilot.click("#type")
        await s.pilot.pause()
        overlay = node_type.query_one("SelectOverlay")
        last = len(node_type._options) - 1
        await s.pilot.click(overlay, offset=(5, overlay.region.height - 2))
        await s.pilot.pause()
        assert not node_type.expanded
        assert node_type.value == node_type._options[last][1]

    dashboard_test(tmp_path, monkeypatch, steps)


def test_download_does_not_show_the_password(tmp_path, monkeypatch) -> None:
    seen: list[tuple[NodeTarget, str, str]] = []
    monkeypatch.setattr(
        "vpn_node_builder.operations.vpn_config.download_vpn_config",
        lambda target, *, user, password: seen.append((target, user, password)),
    )

    async def steps(s: Session) -> None:
        await s.ready()
        s.app.action_start("download")
        await s.pilot.pause()
        s.app.screen.query_one("#user", Input).value = "user1"
        s.app.screen.query_one("#password", Input).value = "pa55"
        await s.pilot.pause()
        await s.pilot.click("#yes")
        await s.until(lambda: seen)
        await s.ready()
        assert seen == [(NODE, "user1", "pa55")]
        assert "-p '<password>'" in s.text()
        assert "pa55" not in s.text()

    dashboard_test(tmp_path, monkeypatch, steps)


def test_cloud_problem_gives_unknown_status(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        assert s.status() == "unknown"

    def no_credentials(project: Path) -> None:
        (project / "cloud-creds.sh").write_text("")

    dashboard_test(tmp_path, monkeypatch, steps, prepare=no_credentials)


def test_damaged_output_file_does_not_close_the_dashboard(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        output = s.project / ".workspace/run/sandbox/aws/us-east-1/output.json"
        output.write_text("{")
        await s.pilot.press("r")
        await s.pilot.pause(0.2)
        await s.ready()
        assert s.app.is_running
        assert "output.json" in str(s.app.table.border_subtitle)
        # The last known nodes stay in the table.
        assert s.app.table.selected == NODE

    dashboard_test(tmp_path, monkeypatch, steps)


def test_refresh_during_a_refresh_reads_the_status_again(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        before = len(s.calls("aws"))
        s.app.refresh_nodes()
        s.app.refresh_nodes()
        s.app.refresh_nodes()
        await s.ready()
        assert len(s.calls("aws")) == before + 2

    dashboard_test(tmp_path, monkeypatch, steps)


def test_cancel_of_the_region_question_keeps_the_plan(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        s.app.action_start("rebuild")
        await s.pilot.pause()
        await s.pilot.click("#plan")
        await s.until(lambda: s.app.approval.display)
        await s.pilot.click("#approve")
        await s.pilot.pause()
        await s.pilot.press("escape")
        await s.pilot.pause()
        assert s.app.approval.display
        assert not any("apply" in call for call in s.calls())

    dashboard_test(tmp_path, monkeypatch, steps)


def test_ssh_that_is_not_installed_keeps_the_dashboard_open(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        monkeypatch.setattr(s.app, "suspend", contextlib.nullcontext)
        monkeypatch.setattr(
            "vpn_node_builder.operations.nodes.ssh_command", lambda target: ["no-such-tool"]
        )
        await s.pilot.press("s")
        await s.until(lambda: "Could not run no-such-tool" in s.text())
        assert s.app.is_running
        assert "failed" in s.app.last_result

    dashboard_test(tmp_path, monkeypatch, steps)


@pytest.mark.parametrize("accept", [True, False])
def test_a_new_directory_changes_only_after_a_yes(tmp_path, monkeypatch, accept: bool) -> None:
    async def steps(s: Session) -> None:
        assert isinstance(s.app.screen, ConfirmDialog)
        assert list(s.project.iterdir()) == []
        await s.pilot.click("#yes" if accept else "#cancel")
        if accept:
            await s.until(lambda: isinstance(s.app.screen, CredentialsDialog))
            s.app.screen.query_one("#AWS_ACCESS_KEY", Input).value = "new key"
            s.app.screen.query_one("#save", Button).press()
            await s.pilot.pause()
            assert "aws" in str(s.app.screen.query_one("#problem", Static).content)
            s.app.screen.query_one("#AWS_SECRET_KEY", Input).value = "it's $ecret"
            s.app.screen.query_one("#unique", Checkbox).value = True
            s.app.screen.query_one("#save", Button).press()
            await s.until(lambda: "clouds: aws" in str(s.app.query_one("#title", Static).content))
            await s.ready()
            creds = (s.project / "cloud-creds.sh").read_text()
            assert "export AWS_ACCESS_KEY='new key'\n" in creds
            assert "# Azure IaaS credentials for Terraform" in creds
            assert s.app.environ["AWS_SECRET_KEY"] == "it's $ecret"
            assert len(s.app.environ["VPNB_STATE_SUFFIX"]) == 6
            assert "ecret" not in s.text()
        else:
            await s.pilot.pause()
            assert list(s.project.iterdir()) == []

    dashboard_test(tmp_path, monkeypatch, steps, node=False, prepare=_make_empty)


@pytest.mark.parametrize("in_docker", [True, False])
def test_a_new_directory_has_the_name_that_the_user_knows(
    tmp_path, monkeypatch, in_docker: bool
) -> None:
    monkeypatch.setattr("vpn_node_builder.dashboard.app.running_in_docker", lambda: in_docker)

    async def steps(s: Session) -> None:
        text = " ".join(str(label.content) for label in s.app.screen.query(Static))
        # In Docker the path is /work, which the user does not know.
        assert (str(s.project) in text) != in_docker
        assert "my-nodes" in text

    dashboard_test(tmp_path, monkeypatch, steps, node=False, prepare=_make_empty)


def test_selected_output_is_copied(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        copied: list[str] = []
        monkeypatch.setattr(s.app, "copy_to_clipboard", copied.append)
        output = s.app.output

        async def drag(start: tuple[int, int], end: tuple[int, int]) -> str:
            await s.pilot.mouse_down(output, offset=start)
            await s.pilot.hover(output, offset=end)
            await s.pilot.pause()
            await s.pilot.mouse_up(output, offset=end)
            await s.pilot.pause()
            return copied[-1]

        long_line = " ".join(f"word{number}" for number in range(30))
        output.start("test")
        for content in ("first line", "", Text(f"  {long_line}"), "last line"):
            output.add(content)
        await s.pilot.pause()
        rows = len(output.lines)
        assert rows > 4  # The pane wrapped the long line.
        assert await drag((6, 0), (4, rows - 1)) == f"line\n\n  {long_line}\nlast"
        # Also from the end to the start, and with the pointer out of the pane.
        assert await drag((4, rows - 1), (-5, 1)) == f"\n  {long_line}\nlast"
        assert await drag((0, 0), (5, 0)) == "first"
        selected, other = (seg for seg in output.render_line(0) if seg.text.strip())
        assert (selected.text, other.text.strip()) == ("first", "line")
        assert selected.style.bgcolor != other.style.bgcolor
        assert selected.style.color == other.style.color
        # A click only removes the selection.
        await s.pilot.click(output, offset=(2, 0))
        await s.pilot.pause()
        assert len(copied) == 3
        assert output.text_selection is None

        # A selection continues above the pane, and stays when old rows are removed.
        output.start("test")
        for number in range(200):
            output.add(f"row {number}")
        await s.pilot.pause()
        await s.pilot.mouse_down(output, offset=(7, 0))
        await s.pilot.hover(output, offset=(0, -1))
        first = output.scroll_offset.y
        await s.until(lambda: output.scroll_offset.y < first - 5)
        await s.pilot.mouse_up(output, offset=(0, -1))
        await s.pilot.pause()
        assert len(copied[-1].splitlines()) > 5
        output.max_lines = 200
        output.add("one more row")
        selection = output.text_selection
        assert selection is not None
        assert output.get_selection(selection)[0] == copied[-1]

    dashboard_test(tmp_path, monkeypatch, steps)


def test_deploy_form_prints_inputs_only_for_a_recipe_that_has_them(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        await s.pilot.press("d")
        await s.pilot.pause()
        assert not s.app.screen.query_one("#dev").display
        await s.pilot.press("escape", "n")
        await s.pilot.pause()
        form = s.app.screen
        dev = form.query_one("#dev", Checkbox)
        command = form.query_one("#command", Static)
        assert not dev.display
        form.query_one("#type", Select).value = "Other (node:cookbook:recipe)"
        await s.pilot.pause()  # The form reads the regions again.
        form.query_one("#other", Input).value = "sandbox:book:app"
        dev.value = True
        await s.until(lambda: not form.query_one("#region", Select).disabled)
        form.query_one("#region", Select).value = "us-east-1"
        await s.pilot.pause()
        assert dev.display
        assert "sandbox:book:app aws -r us-east-1 --dev" in str(command.content)
        # A hidden option must have no effect.
        form.query_one("#type", Select).value = "sandbox"
        await s.pilot.pause()  # The form reads the regions again.
        await s.until(lambda: not form.query_one("#region", Select).disabled)
        form.query_one("#region", Select).value = "us-east-1"
        await s.pilot.pause()
        assert not dev.display
        assert "sandbox aws -r us-east-1" in str(command.content)
        assert "--dev" not in str(command.content)

    dashboard_test(tmp_path, monkeypatch, steps)


def test_only_the_form_of_a_dialog_scrolls(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        long_text = "line\n" * 60
        dialogs = (
            "c",
            "v",
            "n",
            "d",
            ConfirmDialog(long_text, yes="Destroy", expected="us-east-1"),
            MessageDialog("Last error", long_text),
        )
        for dialog in dialogs:
            await s.pilot.resize_terminal(120, 40)
            if isinstance(dialog, str):
                await s.pilot.press(dialog)
            else:
                s.app.push_screen(dialog)
            await s.pilot.pause()
            # The user can also make the window smaller while the dialog is open.
            await s.pilot.resize_terminal(80, 24)
            await s.pilot.pause()
            screen = s.app.screen
            box = screen.query_one(".dialog")
            assert box.max_scroll_y == 0
            buttons = screen.query(".buttons Button")
            assert all(box.content_region.contains_region(button.region) for button in buttons)
            if dialog != "d":  # This form is short.
                form = screen.query_one(".form")
                assert form.max_scroll_y > 0
                before = [button.region for button in buttons]
                form.scroll_end(animate=False)
                await s.pilot.pause()
                assert [button.region for button in buttons] == before
            await s.pilot.press("escape")

    dashboard_test(tmp_path, monkeypatch, steps)


def test_credentials_dialog_for_a_project_with_nodes(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        await s.pilot.press("c")
        await s.pilot.pause()
        dialog = s.app.screen
        assert isinstance(dialog, CredentialsDialog)
        assert dialog.query_one("#AWS_ACCESS_KEY", Input).value == "a"
        assert dialog.query_one("#AWS_SECRET_KEY", Input).password
        # A different bucket would lose the state of the node.
        assert dialog.query_one("#unique", Checkbox).disabled
        before = (s.project / "cloud-creds.sh").read_text()
        await s.pilot.press("escape")
        assert (s.project / "cloud-creds.sh").read_text() == before

    dashboard_test(tmp_path, monkeypatch, steps)


def test_settings_dialog_changes_build_vars(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        await s.ready()
        await s.pilot.press("v")
        await s.pilot.pause()
        dialog = s.app.screen
        assert isinstance(dialog, SettingsDialog)
        assert dialog.query_one("#MY_OWN", Input).value == "my-nodes"
        port = dialog.query_one("#TF_VAR_bastion_admin_api_port", Input)
        assert port.placeholder == "default: 443 (VirtualBox: 10443)"
        users = dialog.query_one("#TF_VAR_vpn_users", Input)
        assert (users.value, users.placeholder) == ("", "name|password,name|password")
        dialog.query_one("#TF_VAR_vpn_type", Select).value = "ovpn"
        idle = dialog.query_one("#TF_VAR_idle_shutdown_time", Input)
        idle.value = "soon"
        dialog.query_one("#save", Button).press()
        await s.pilot.pause()
        assert "Idle minutes" in str(dialog.query_one("#problem", Static).content)
        idle.value = ""
        dialog.query_one("#save", Button).press()
        await s.pilot.pause()
        await s.ready()
        assert s.app.screen is not dialog
        assert (s.project / "build-vars.sh").read_text() == (
            "# My file\n"
            "export TF_VAR_vpn_type=ovpn\n"
            "#export TF_VAR_idle_shutdown_time=60\n"
            'export MY_OWN="$VPNB_WORKSPACE_NAME"\n'
        )

    def prepare(project: Path) -> None:
        (project / "build-vars.sh").write_text(
            "# My file\n"
            "export TF_VAR_vpn_type=ipsec\n"
            "export TF_VAR_idle_shutdown_time=60\n"
            'export MY_OWN="$VPNB_WORKSPACE_NAME"\n'
        )

    dashboard_test(tmp_path, monkeypatch, steps, prepare=prepare)


def test_settings_dialog_ignores_spaces_that_the_fields_remove(tmp_path, monkeypatch) -> None:
    text = "export KEY='two\nlines\n'\nexport SPACE=' a '\nLOCAL=1\n"

    async def steps(s: Session) -> None:
        await s.ready()
        await s.pilot.press("v")
        await s.pilot.pause()
        dialog = s.app.screen
        # The file does not export this variable, so its value is not known.
        assert not dialog.query("#LOCAL")
        dialog.query_one("#save", Button).press()
        await s.pilot.pause()
        assert s.app.screen is not dialog
        assert (s.project / "build-vars.sh").read_text() == text

    def prepare(project: Path) -> None:
        (project / "build-vars.sh").write_text(text)

    dashboard_test(tmp_path, monkeypatch, steps, prepare=prepare)


@pytest.mark.parametrize(
    ("line", "message"),
    [("export VPNB_STATE_SUFFIX=No_Good\n", "maximum of 8"), ("if\n", "syntax error")],
)
def test_an_error_in_a_file_does_not_close_the_dashboard(
    tmp_path, monkeypatch, line: str, message: str
) -> None:
    async def steps(s: Session) -> None:
        # The dashboard opens the credentials automatically.
        await s.until(lambda: isinstance(s.app.screen, MessageDialog))
        text = " ".join(str(label.content) for label in s.app.screen.query(Static))
        assert message in text

    def prepare(project: Path) -> None:
        (project / "cloud-creds.sh").write_text("")
        (project / "build-vars.sh").write_text(line)

    dashboard_test(tmp_path, monkeypatch, steps, node=False, prepare=prepare)


def test_eula_dialog(tmp_path, monkeypatch) -> None:
    async def steps(s: Session) -> None:
        monkeypatch.delenv("VPNB_SKIP_EULA")
        s.app._check_eula()
        await s.pilot.pause()
        assert isinstance(s.app.screen, ConfirmDialog)
        accepted = s.project / ".workspace" / "run" / "eula_accepted"
        assert not accepted.exists()
        await s.pilot.click("#yes")
        await s.ready()
        assert accepted.exists()

    dashboard_test(tmp_path, monkeypatch, steps)


class Terminal:
    """A real terminal that runs ``vpnb``."""

    def __init__(self, project: Path, environ: dict[str, str]) -> None:
        self.screen = b""  # The output after the last text that was found.
        self.output = b""  # All output.
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(project)
            source = str(Path(__file__).resolve().parents[1] / "src")
            size = {"COLUMNS": "120", "LINES": "40", "TERM": "xterm-256color"}
            os.environ.update({**environ, **size, "PYTHONPATH": source})
            os.execv(sys.executable, [sys.executable, "-m", "vpn_node_builder"])

    def wait_for(self, text: str, timeout: float = 20) -> None:
        """Read until ``text`` appears after the last text that was found."""
        end = time.monotonic() + timeout
        while text.encode() not in self.screen:
            assert time.monotonic() < end, f"no {text!r} in {self.screen[-2000:]!r}"
            if select.select([self.fd], [], [], 0.1)[0]:
                try:
                    new = os.read(self.fd, 65536)
                except OSError:
                    break
                self.screen += new
                self.output += new
        assert text.encode() in self.screen
        self.screen = self.screen.split(text.encode(), 1)[1]

    def send(self, keys: str) -> None:
        os.write(self.fd, keys.encode())

    def close(self) -> None:
        os.close(self.fd)
        if self.pid:
            os.kill(self.pid, signal.SIGKILL)
            os.waitpid(self.pid, 0)


def test_mouse_works_in_a_terminal_with_incorrect_pixel_positions(tmp_path) -> None:
    """iTerm2 tells that it can send pixels, but vpnb in Docker must not use them."""
    project, environ = make_project(tmp_path, COOKBOOK, node=False)
    _make_empty(project)
    terminal = Terminal(project, environ)
    try:
        # The application asks if the terminal can report its size. The answer is yes.
        terminal.wait_for("\x1b[?2048$p")
        terminal.send("\x1b[?2048;2$y")
        terminal.wait_for("Create the files")
        time.sleep(0.5)
        for row in range(14, 30):  # Click on each row, to find the button.
            terminal.send(f"\x1b[<0;34;{row}M\x1b[<0;34;{row}m")
        terminal.wait_for("Set only the clouds that you use")
        # After these requests, the terminal reports the mouse position in a different unit.
        assert b"\x1b[?2048h" not in terminal.output
        assert b"\x1b[?1016h" not in terminal.output
    finally:
        terminal.close()


def test_ssh_uses_the_terminal_and_returns(tmp_path) -> None:
    project, environ = make_project(tmp_path, COOKBOOK)
    terminal = Terminal(project, environ)
    try:
        terminal.wait_for("running")
        time.sleep(0.5)
        terminal.send("s")
        terminal.wait_for("ssh to admin@192.0.2.1")
        terminal.send("hello\n")
        terminal.wait_for("got hello")
        terminal.wait_for("ended (code 0)")
        time.sleep(0.5)

        # Ctrl-C stops the command, but not the dashboard.
        terminal.send("s")
        terminal.wait_for("ssh to admin@192.0.2.1")
        time.sleep(0.2)
        terminal.send("\x03")
        terminal.wait_for("ssh interrupted")
        terminal.wait_for("ended (code 0)")
        time.sleep(0.5)

        terminal.send("q")
        terminal.wait_for("vpnb SSH sandbox/aws/us-east-1: complete")
        _, status = os.waitpid(terminal.pid, 0)
        terminal.pid = 0
        assert os.waitstatus_to_exitcode(status) == 0
    finally:
        terminal.close()
