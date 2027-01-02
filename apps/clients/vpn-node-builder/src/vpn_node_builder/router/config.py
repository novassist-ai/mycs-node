"""The files of the router in ``.workspace/router``: its address, SSH key and host key."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from vpn_node_builder.core.errors import VpnNodeBuilderError

DEFAULT_SSH_PORT = 22
DEFAULT_LAN = "lan"

_ADDRESS = re.compile(r"[a-zA-Z0-9]([a-zA-Z0-9.-]*[a-zA-Z0-9])?")
_NETWORK = re.compile(r"[a-zA-Z0-9_]+")


@dataclass(frozen=True)
class RouterSettings:
    """What the user gives, and the work that vpnb could not complete."""

    address: str
    port: int = DEFAULT_SSH_PORT
    lan: str = DEFAULT_LAN
    # Configurations to remove when the router answers again.
    pending_removal: tuple[str, ...] = field(default=())

    def check(self) -> None:
        """Raise if a value is not correct. The values go into commands."""
        if not _ADDRESS.fullmatch(self.address):
            raise VpnNodeBuilderError("The router address must be an IPv4 address or a host name.")
        if not 0 < self.port < 65536:
            raise VpnNodeBuilderError("The SSH port must be a number from 1 to 65535.")
        if not _NETWORK.fullmatch(self.lan):
            raise VpnNodeBuilderError("The LAN network must be the name of an OpenWrt network.")


@dataclass(frozen=True)
class RouterFiles:
    """The directory of the router. Only the user can read it."""

    directory: Path

    @property
    def key(self) -> Path:
        return self.directory / "id_ed25519"

    @property
    def public_key(self) -> Path:
        return self.directory / "id_ed25519.pub"

    @property
    def known_hosts(self) -> Path:
        return self.directory / "known_hosts"

    @property
    def _settings(self) -> Path:
        return self.directory / "router.json"

    def make(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        self.directory.chmod(0o700)

    def load(self) -> RouterSettings | None:
        """Return the settings, or None if the project has no router."""
        try:
            values = json.loads(self._settings.read_text(encoding="utf-8"))
            values["pending_removal"] = tuple(values.get("pending_removal", ()))
            settings = RouterSettings(**values)
        except FileNotFoundError:
            return None
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            raise VpnNodeBuilderError(f"Could not read {self._settings}: {exc}") from exc
        settings.check()
        return settings

    def save(self, settings: RouterSettings) -> None:
        self.make()
        incomplete = self._settings.with_suffix(".tmp")
        incomplete.write_text(json.dumps(asdict(settings), indent=2) + "\n", encoding="utf-8")
        incomplete.replace(self._settings)

    def add_pending(self, name: str) -> None:
        settings = self.load()
        if settings and name not in settings.pending_removal:
            pending = (*settings.pending_removal, name)
            self.save(replace(settings, pending_removal=pending))

    def remove_pending(self, *names: str) -> None:
        settings = self.load()
        if settings and set(names) & set(settings.pending_removal):
            pending = tuple(name for name in settings.pending_removal if name not in names)
            self.save(replace(settings, pending_removal=pending))

    def delete(self) -> None:
        """Forget the router. Keep the backups, which the user can need later."""
        for path in (self.key, self.public_key, self.known_hosts, self._settings):
            path.unlink(missing_ok=True)
        if self.directory.is_dir() and not any(self.directory.iterdir()):
            shutil.rmtree(self.directory)
