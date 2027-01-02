"""The dialogs that change ``cloud-creds.sh`` and ``build-vars.sh``."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widget import Widget
from textual.widgets import Button, Checkbox, Collapsible, Input, Label, Select, Static

from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.dashboard.dialogs import Dialog
from vpn_node_builder.operations.settings import Setting, SettingGroup


class SettingsDialog(Dialog[bool]):
    """Show one line for each setting. Return True after a change.

    ``save`` gets only the values that the user changed. The dialog stays open
    if it raises an error, so that the user does not lose the input.
    """

    def __init__(
        self,
        title: str,
        hint: str,
        groups: tuple[SettingGroup, ...],
        values: Mapping[str, str],
        save: Callable[[dict[str, str]], None],
    ) -> None:
        super().__init__()
        self._title = title
        self._hint = hint
        self._groups = groups
        self._save = save
        self._old = {
            setting.name: values.get(setting.name, "")
            for group in groups
            for setting in group.settings
        }

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog wide settings"):
            yield Label(self._title, markup=False, classes="heading")
            yield Label(self._hint, markup=False, classes="hint")
            with VerticalScroll(can_focus=False):
                for group in self._groups:
                    if group.advanced:
                        yield Collapsible(*self._group_widgets(group), title=group.title)
                    else:
                        yield Label(group.title, markup=False, classes="heading")
                        yield from self._group_widgets(group)
                yield from self.compose_options()
            # These stay visible below the scrolled settings.
            yield Static(id="problem", markup=False)
            with Horizontal(classes="buttons"):
                yield Button("Save", id="save", variant="primary")
                yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        self.query(".setting Input, .setting Select").first().focus()

    def compose_options(self) -> ComposeResult:
        """Add more widgets after the settings."""
        yield from ()

    def _group_widgets(self, group: SettingGroup) -> Iterator[Widget]:
        if group.hint:
            yield Label(group.hint, markup=False, classes="hint")
        for setting in group.settings:
            label = Label(setting.label, markup=False)
            yield Horizontal(label, self._field(setting), classes="setting")

    def _field(self, setting: Setting) -> Input | Select[str]:
        value = self._old[setting.name]
        default = f"default: {setting.default}" if setting.default else ""
        if setting.virtualbox_default:
            default += f" (VirtualBox: {setting.virtualbox_default})"
        if not setting.choices:
            return Input(
                value, placeholder=default, password=setting.secret, id=setting.name, compact=True
            )
        # Also show a value that is not correct, so that the user can change it.
        choices = dict.fromkeys((*setting.choices, *([value] if value else [])))
        return Select(
            [(choice, choice) for choice in choices],
            value=value or Select.NULL,
            prompt=default,
            id=setting.name,
            compact=True,
        )

    def _value(self, name: str) -> str:
        field = self.query_one(f"#{name}")
        if isinstance(field, Select):
            return "" if field.is_blank() else str(field.value)
        assert isinstance(field, Input)
        return field.value.strip()

    @on(Input.Submitted)
    @on(Button.Pressed, "#save")
    def _save_changes(self) -> None:
        new = {name: self._value(name) for name in self._old}
        # The fields remove spaces at the ends. That alone is not a change.
        changes = {name: value for name, value in new.items() if value != self._old[name].strip()}
        try:
            self._save(changes)
        except (VpnNodeBuilderError, OSError, UnicodeError) as exc:
            self.query_one("#problem", Static).update(str(exc))
        else:
            self.dismiss(True)


class CredentialsDialog(SettingsDialog):
    """Change the cloud credentials and the name of the state storage."""

    def __init__(
        self,
        groups: tuple[SettingGroup, ...],
        values: Mapping[str, str],
        save: Callable[[dict[str, str], bool], None],
        *,
        bucket: str,
        unique: bool,
        can_change: bool,
    ) -> None:
        super().__init__(
            "Cloud credentials",
            "Set only the clouds that you use. vpnb writes the values to cloud-creds.sh.",
            groups,
            values,
            lambda changes: save(changes, self.query_one("#unique", Checkbox).value),
        )
        self._bucket = bucket
        self._unique = unique
        self._can_change = can_change

    def compose_options(self) -> ComposeResult:
        yield Label("Terraform state", classes="heading")
        yield Checkbox(
            "Add a unique ending to the bucket name",
            value=self._unique,
            disabled=not self._can_change,
            id="unique",
        )
        hint = (
            "Use this if a different AWS, Google or Azure customer has the same name."
            if self._can_change
            else "You cannot change the name while there are nodes. vpnb would lose their state."
        )
        yield Label(f"Name now: {self._bucket}\n{hint}", markup=False, classes="hint")
