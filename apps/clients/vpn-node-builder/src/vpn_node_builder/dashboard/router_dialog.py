"""The dialog that sets up the router."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Collapsible, Input, Label, Static

from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.dashboard.dialogs import Dialog
from vpn_node_builder.operations.router import RouterStatus
from vpn_node_builder.router.config import RouterSettings


class RouterDialog(Dialog[tuple[RouterSettings, str]]):
    """Ask for the address and the root password of the router."""

    WIDE = True

    def __init__(self, settings: RouterSettings | None, status: RouterStatus | None) -> None:
        super().__init__(
            "Router",
            "vpnb can connect the LAN of an OpenWrt router to your IPsec nodes. It installs "
            "the VPN packages that are missing and changes the network settings. Wi-Fi can stop "
            "for a short time.",
        )
        self._settings = settings
        self._status = status

    def compose_form(self) -> ComposeResult:
        settings = self._settings or RouterSettings("")
        if self._status:
            yield Label(f"Status: {self._status.summary}", markup=False, id="status")
            if self._status.problem:
                yield Label(self._status.problem, markup=False, classes="hint")
        yield self._field("Router address", Input(settings.address, id="address", compact=True))
        yield self._field("Root password", Input(password=True, id="password", compact=True))
        yield Label(
            "vpnb uses the password only one time, to install an SSH key. It does not save it."
            + (" It can be empty if the router has the key." if self._settings else ""),
            classes="hint",
        )
        yield Collapsible(
            self._field("SSH port", Input(str(settings.port), id="port", compact=True)),
            self._field("LAN network", Input(settings.lan, id="lan", compact=True)),
            title="Advanced options",
        )

    @staticmethod
    def _field(label: str, field: Input) -> Horizontal:
        return Horizontal(Label(label), field, classes="setting")

    def compose_status(self) -> ComposeResult:
        yield Static(id="problem", markup=False)

    def compose_buttons(self) -> ComposeResult:
        yield Button("Configure", id="yes", variant="primary")
        yield from super().compose_buttons()

    def on_mount(self) -> None:
        self.query_one("#password" if self._settings else "#address").focus()

    def _value(self, name: str) -> str:
        return self.query_one(f"#{name}", Input).value.strip()

    @on(Input.Submitted)
    @on(Button.Pressed, "#yes")
    def _accept(self) -> None:
        port = self._value("port")
        settings = RouterSettings(
            self._value("address"), int(port) if port.isdecimal() else 0, self._value("lan")
        )
        try:
            settings.check()
            password = self.query_one("#password", Input).value
            if not password and self._settings is None:
                raise VpnNodeBuilderError("Type the root password of the router.")
        except VpnNodeBuilderError as exc:
            self.query_one("#problem", Static).update(str(exc))
        else:
            self.dismiss((settings, password))
