"""The dialogs of the dashboard."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from rich.markup import escape
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Collapsible, Input, Label, Select, Static

from vpn_node_builder.core.errors import error_text
from vpn_node_builder.core.output import capture_output
from vpn_node_builder.operations.deploy import DeployRequest
from vpn_node_builder.operations.target import NodeTarget


class Dialog[Result](ModalScreen[Result | None]):
    """A dialog that returns None when the user cancels it."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def action_cancel(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#cancel")
    def _cancel(self) -> None:
        self.dismiss(None)


class ConfirmDialog(Dialog[bool]):
    """Ask for a yes. With ``expected``, the user must also type that text."""

    def __init__(self, text: str, *, yes: str, no: str = "Cancel", expected: str = "") -> None:
        super().__init__()
        self._text = text
        self._yes = yes
        self._no = no
        self._expected = expected

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="dialog"):
            yield Label(self._text, markup=False)
            if self._expected:
                yield Label(f"To continue, type: {self._expected}", markup=False, classes="hint")
                yield Input(id="typed")
            with Horizontal(classes="buttons"):
                yield Button(
                    self._yes,
                    id="yes",
                    variant="error" if self._expected else "primary",
                    disabled=bool(self._expected),
                )
                yield Button(self._no, id="cancel")

    def on_mount(self) -> None:
        self.query_one("#typed" if self._expected else "#cancel").focus()

    @on(Input.Changed, "#typed")
    def _check(self, event: Input.Changed) -> None:
        self.query_one("#yes", Button).disabled = event.value.strip() != self._expected

    @on(Button.Pressed, "#yes")
    def _accept(self) -> None:
        self.dismiss(True)


class MessageDialog(Dialog[bool]):
    """Show a text until the user closes it."""

    def __init__(self, title: str, text: str) -> None:
        super().__init__()
        self._title = title
        self._text = text

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="dialog"):
            yield Label(f"[b]{escape(self._title)}[/b]")
            yield Label(self._text, markup=False)
            with Horizontal(classes="buttons"):
                yield Button("Close", id="cancel", variant="primary")


class ChoiceDialog(Dialog[str]):
    """Select one value from a list."""

    def __init__(self, title: str, choices: Iterable[str], *, yes: str) -> None:
        super().__init__()
        self._title = title
        self._choices = list(choices)
        self._yes = yes

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(f"[b]{escape(self._title)}[/b]")
            yield Select(
                [(choice, choice) for choice in self._choices],
                value=self._choices[0],
                allow_blank=False,
                id="choice",
            )
            with Horizontal(classes="buttons"):
                yield Button(self._yes, id="yes", variant="primary")
                yield Button("Cancel", id="cancel")

    @on(Button.Pressed, "#yes")
    def _accept(self) -> None:
        self.dismiss(self.query_one("#choice", Select).value)


class VpnUserDialog(Dialog[tuple[str, str]]):
    """Ask for the name and the password of a VPN user."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label("[b]Download VPN configuration[/b]")
            yield Input(placeholder="VPN user name", id="user")
            yield Input(placeholder="VPN password", password=True, id="password")
            with Horizontal(classes="buttons"):
                yield Button("Download", id="yes", variant="primary", disabled=True)
                yield Button("Cancel", id="cancel")

    def _values(self) -> tuple[str, str]:
        user = self.query_one("#user", Input).value.strip()
        return user, self.query_one("#password", Input).value

    @on(Input.Changed)
    def _check(self) -> None:
        self.query_one("#yes", Button).disabled = not all(self._values())

    @on(Input.Submitted)
    @on(Button.Pressed, "#yes")
    def _accept(self) -> None:
        if all(self._values()):
            self.dismiss(self._values())


@dataclass(frozen=True)
class DeployChoices:
    """What the form can offer for a new node."""

    # Node type -> clouds that have a recipe and credentials.
    recipes: dict[str, list[str]]
    # Clouds for a recipe that uses the outputs of a different node.
    clouds: list[str]
    clouds_with_regions: frozenset[str]
    clouds_without_credentials: list[str]
    existing: frozenset[NodeTarget]
    regions_of: Callable[[str], list[str]]


_OTHER = "Other (node:cookbook:recipe)"


class DeployDialog(Dialog[DeployRequest]):
    """The options of ``deploy-node``.

    ``choices`` are for a new node, and ``base`` is for one that exists. With
    ``keep_idle``, the node has an idle setting that the deploy can keep.
    """

    def __init__(
        self,
        title: str,
        *,
        debug: bool,
        base: DeployRequest | None = None,
        keep_idle: bool = False,
        choices: DeployChoices | None = None,
    ) -> None:
        super().__init__()
        self._title = title
        self._debug = debug
        self._base = base
        self._keep_idle = keep_idle
        self._choices = choices

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="dialog wide"):
            yield Label(f"[b]{escape(self._title)}[/b]")
            if self._choices:
                types = [*self._choices.recipes, _OTHER]
                yield Label("Node type")
                yield Select([(name, name) for name in types], id="type", prompt="Select")
                yield Input(placeholder="node[@cloud]:cookbook:recipe", id="other")
                yield Label("Cloud")
                yield Select([], id="cloud", prompt="Select")
                missing = ", ".join(self._choices.clouds_without_credentials)
                if missing:
                    yield Label(f"No credentials in cloud-creds.sh: {missing}", classes="hint")
                yield Label("Region (open the list and type to search)", id="region-label")
                yield Select([], id="region", prompt="Select a cloud first", disabled=True)
            if self._keep_idle:
                yield Checkbox("Never stop when idle (off: keep the current setting)", id="idle")
            else:
                yield Checkbox("Stop the node when it has no clients", value=True, id="idle")
            with Collapsible(title="Advanced options"):
                yield Checkbox("Delete the local Terraform files first (-c)", id="clean")
                yield Checkbox("Initialize Terraform again (-i)", id="init")
                yield Checkbox("Show the inputs from a different node (--dev)", id="dev")
            yield Static(id="command", markup=False)
            with Horizontal(classes="buttons"):
                yield Button("Show the plan first", id="plan", variant="primary")
                yield Button("Deploy now", id="deploy", variant="warning")
                yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        if self._choices:
            self.query_one("#other").display = False
            types = list(self._choices.recipes)
            if types:
                self.query_one("#type", Select).value = types[0]
        self._update()

    def _selected(self, name: str) -> str | None:
        select = self.query_one(f"#{name}", Select)
        return None if select.is_blank() else str(select.value)

    def _target(self) -> NodeTarget | None:
        if self._base:
            return self._base.target
        assert self._choices is not None
        node_type = self._selected("type")
        if node_type == _OTHER:
            node_type = self.query_one("#other", Input).value.strip()
        cloud = self._selected("cloud")
        region = self._selected("region")
        if not node_type or not cloud:
            return None
        if cloud in self._choices.clouds_with_regions and not region:
            return None
        return NodeTarget(node_type, cloud, region)

    def _request(self, *, show: bool) -> DeployRequest | None:
        """Return what the user selected, or None when a value is missing."""
        target = self._target()
        if target is None:
            return None
        idle = self.query_one("#idle", Checkbox).value
        return DeployRequest(
            target=target,
            clean=self.query_one("#clean", Checkbox).value,
            init=self.query_one("#init", Checkbox).value,
            dev=self.query_one("#dev", Checkbox).value,
            no_idle_shutdown=idle if self._keep_idle else not idle,
            upgrade=bool(self._base and self._base.upgrade),
            rebuild=bool(self._base and self._base.rebuild),
            show=show,
        )

    def _update(self) -> None:
        """Show the direct command, and permit the buttons when it is complete."""
        request = self._request(show=False)
        for name in ("plan", "deploy"):
            self.query_one(f"#{name}", Button).disabled = request is None
        text = request.command(debug=self._debug) if request else "(select the values above)"
        self.query_one("#command", Static).update(f"Command: {text}")

    @on(Checkbox.Changed)
    @on(Input.Changed, "#other")
    def _option_changed(self) -> None:
        self._update()

    @on(Select.Changed, "#type")
    def _type_changed(self) -> None:
        assert self._choices is not None
        node_type = self._selected("type")
        self.query_one("#other").display = node_type == _OTHER
        clouds = self._choices.recipes.get(node_type or "", [])
        if node_type == _OTHER:
            clouds = self._choices.clouds
        select = self.query_one("#cloud", Select)
        select.set_options([(name, name) for name in clouds])
        if clouds:
            select.value = clouds[0]
        self._update()

    @on(Select.Changed, "#cloud")
    def _cloud_changed(self) -> None:
        assert self._choices is not None
        cloud = self._selected("cloud")
        region = self.query_one("#region", Select)
        region.set_options([])
        region.disabled = True
        if cloud in self._choices.clouds_with_regions:
            region.prompt = "Reading the regions..."
            self._load_regions(cloud)
        else:
            region.prompt = "No region necessary" if cloud else "Select a cloud first"
        self._update()

    @on(Select.Changed, "#region")
    def _region_changed(self) -> None:
        self._update()

    @work(thread=True, exclusive=True)
    def _load_regions(self, cloud: str) -> None:
        assert self._choices is not None
        regions: list[str] = []
        problem = "Select"
        with capture_output(lambda _: None):
            try:
                regions = self._choices.regions_of(cloud)
            except Exception as exc:  # noqa: BLE001 - the dashboard must stay open
                problem = error_text(exc).splitlines()[0]
        if self.app.is_running:
            self.app.call_from_thread(self._show_regions, cloud, regions, problem)

    def _show_regions(self, cloud: str, regions: list[str], prompt: str) -> None:
        if not self.is_mounted or self._selected("cloud") != cloud:
            return
        assert self._choices is not None
        node_type = self._selected("type") or ""
        select = self.query_one("#region", Select)
        select.prompt = prompt
        select.set_options(
            (
                f"{name}   (has a node)"
                if NodeTarget(node_type, cloud, name) in self._choices.existing
                else name,
                name,
            )
            for name in regions
        )
        select.disabled = not regions

    @on(Button.Pressed, "#plan")
    def _plan(self) -> None:
        self.dismiss(self._request(show=True))

    @on(Button.Pressed, "#deploy")
    def _deploy(self) -> None:
        self.dismiss(self._request(show=False))
