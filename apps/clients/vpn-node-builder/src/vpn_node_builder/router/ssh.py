"""Run ``router.sh`` on the router with SSH."""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import shlex
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from vpn_node_builder.core.debug import debug_step
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit_line
from vpn_node_builder.router.config import RouterFiles, RouterSettings

CONNECT_SECONDS = 6
_PASSWORD_ENV = "VPNB_ROUTER_PASSWORD"
_ERROR_PREFIX = "ERROR: "

# One function of router.sh and its arguments.
Call = Sequence[str]


class RouterNotReachable(VpnNodeBuilderError):
    """The router does not answer."""


class RouterSignInFailed(VpnNodeBuilderError):
    """The router does not accept the key or the password, or its host key is different."""


def router_script() -> str:
    return resources.files(__package__).joinpath("router.sh").read_text(encoding="utf-8").strip()


@dataclass(frozen=True)
class HostKey:
    """The keys that identify the router, in the format of ``known_hosts``."""

    lines: tuple[str, ...]

    @property
    def keys(self) -> frozenset[str]:
        return frozenset(line.split(None, 1)[1] for line in self.lines)

    @property
    def fingerprint(self) -> str:
        """The fingerprint as ``ssh`` shows it. ED25519 is the key that ssh prefers."""
        line = min(self.lines, key=lambda line: "ssh-ed25519" not in line)
        _, kind, data = line.split()[:3]
        digest = hashlib.sha256(base64.b64decode(data)).digest()
        return f"SHA256:{base64.b64encode(digest).decode().rstrip('=')} ({kind})"


def _run(args: list[str], **options: object) -> subprocess.CompletedProcess[bytes]:
    debug_step(shlex.join(args))
    try:
        return subprocess.run(args, check=False, capture_output=True, **options)  # type: ignore[call-overload]
    except FileNotFoundError as exc:
        raise VpnNodeBuilderError(f'The program "{args[0]}" is not installed.') from exc


def read_host_key(settings: RouterSettings) -> HostKey:
    """Ask the router for its host key. This needs no password."""
    settings.check()
    result = _run(
        ["ssh-keyscan", "-T", str(CONNECT_SECONDS), "-p", str(settings.port), settings.address],
        stdin=subprocess.DEVNULL,
    )
    lines = []
    for line in result.stdout.decode(errors="replace").splitlines():
        parts = line.split()
        if line.startswith("#") or len(parts) != 3:
            continue
        try:
            base64.b64decode(parts[2], validate=True)
        except binascii.Error:
            continue
        lines.append(line)
    if not lines:
        raise RouterNotReachable(
            f"There is no SSH server at {settings.address}, port {settings.port}. Make sure that "
            "this computer is on the network of the router and that SSH is on. On a Mac, also "
            "permit Docker in System Settings > Privacy & Security > Local Network."
        )
    return HostKey(tuple(sorted(lines)))


def saved_host_key(files: RouterFiles) -> HostKey | None:
    """Return the host key that the user approved."""
    if not files.known_hosts.is_file():
        return None
    lines = files.known_hosts.read_text(encoding="utf-8").splitlines()
    return HostKey(tuple(lines)) if lines else None


def make_key(files: RouterFiles, comment: str) -> None:
    """Make the SSH key of the project, if it does not exist."""
    files.make()
    if files.key.is_file() and files.public_key.is_file():
        return
    files.key.unlink(missing_ok=True)
    result = _run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", comment, "-f", str(files.key)],
        stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        raise VpnNodeBuilderError(
            f"Could not make an SSH key: {result.stderr.decode(errors='replace').strip()}"
        )


@dataclass(frozen=True)
class RouterShell:
    """Run functions of ``router.sh`` on the router, as the user root."""

    files: RouterFiles
    settings: RouterSettings

    def _options(self) -> list[str]:
        # "-F /dev/null": the SSH settings of the user must not change the connection.
        options = ["ssh", "-F", "/dev/null", "-T", "-p", str(self.settings.port)]
        for option in (
            f"UserKnownHostsFile={shlex.quote(str(self.files.known_hosts))}",
            "GlobalKnownHostsFile=/dev/null",
            "StrictHostKeyChecking=yes",
            f"ConnectTimeout={CONNECT_SECONDS}",
            "ServerAliveInterval=10",
            "ServerAliveCountMax=6",
            "LogLevel=ERROR",
        ):
            options += ["-o", option]
        return options

    def run(self, *calls: Call, show: bool = False) -> str:
        """Run the functions in one SSH session, and return their output.

        With ``show``, also show each line immediately. The functions get no
        input, because the script itself comes from the input.
        """
        options = ["-i", str(self.files.key), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes"]
        args = [*self._options(), *options, f"root@{self.settings.address}", "sh -s"]
        debug_step(f"router: {', '.join(call[0] for call in calls)}")
        # A file, and not a pipe: ssh can write much text before it reads the full script.
        with tempfile.TemporaryFile() as script, tempfile.TemporaryFile() as errors:
            script.write(_program(calls))
            script.seek(0)
            lines: list[str] = []
            try:
                process = subprocess.Popen(
                    args, stdin=script, stdout=subprocess.PIPE, stderr=errors
                )
            except FileNotFoundError as exc:
                raise VpnNodeBuilderError('The program "ssh" is not installed.') from exc
            with process:
                assert process.stdout is not None
                for raw in process.stdout:
                    line = raw.decode(errors="replace").rstrip("\r\n")
                    lines.append(line)
                    if show and not line.startswith(_ERROR_PREFIX):
                        emit_line(f"  {line}")
            errors.seek(0)
            self._check(process.returncode, lines, errors.read().decode(errors="replace"))
        return "\n".join(lines)

    def read_file(self, call: Call) -> bytes:
        """Run one function that prints a binary file."""
        args = [*self._options(), "-i", str(self.files.key), "-o", "BatchMode=yes"]
        result = _run([*args, f"root@{self.settings.address}", "sh -s"], input=_program([call]))
        self._check(result.returncode, [], result.stderr.decode(errors="replace"))
        return result.stdout

    def run_with_password(self, call: Call, password: str) -> None:
        """Sign in with the root password. Use this only to install the key.

        ssh gets the password from a small program, which reads it from the
        environment. Thus, the password is not in a file or in a command line.
        """
        with tempfile.TemporaryDirectory() as directory:
            askpass = Path(directory) / "askpass"
            askpass.write_text(f"#!/bin/sh\nprintf '%s\\n' \"${_PASSWORD_ENV}\"\n")
            askpass.chmod(0o700)
            environ = {
                **os.environ,
                _PASSWORD_ENV: password,
                "SSH_ASKPASS": str(askpass),
                "SSH_ASKPASS_REQUIRE": "force",
                "DISPLAY": os.environ.get("DISPLAY") or ":0",
            }
            result = _run(
                [
                    *self._options(),
                    "-o", "PubkeyAuthentication=no",
                    "-o", "PreferredAuthentications=password,keyboard-interactive",
                    "-o", "NumberOfPasswordPrompts=1",
                    f"root@{self.settings.address}",
                    "sh -s",
                ],
                input=_program([call]),
                env=environ,
            )
        text = result.stdout.decode(errors="replace").splitlines()
        self._check(
            result.returncode, text, result.stderr.decode(errors="replace"), with_password=True
        )

    def _check(
        self, code: int, lines: list[str], errors: str, *, with_password: bool = False
    ) -> None:
        if code == 0:
            return
        found = [line.removeprefix(_ERROR_PREFIX) for line in lines if _ERROR_PREFIX in line[:7]]
        if found:
            raise VpnNodeBuilderError(found[-1])
        detail = errors.strip()
        if code != 255:  # ssh uses 255 for its own errors.
            raise VpnNodeBuilderError(
                f"The command on the router failed ({code}). {detail or ' '.join(lines[-3:])}"
            )
        address = self.settings.address
        if "verification failed" in detail or "IDENTIFICATION HAS CHANGED" in detail:
            raise RouterSignInFailed(
                f"The host key of {address} is not the key that you approved. Possibly this is a "
                "different router, or the router was reset. If you know why the key changed, "
                "remove the router from vpnb and set it up again."
            )
        if "Permission denied" in detail:
            raise RouterSignInFailed(
                f"{address} did not accept the root password."
                if with_password
                else f"{address} did not accept the SSH key of this project. Set up the router "
                "again, and type its root password."
            )
        raise RouterNotReachable(f"The router {address} does not answer. {detail}".strip())


def _program(calls: Sequence[Call]) -> bytes:
    """Return ``router.sh`` with the calls at its end."""
    commands = " && ".join(shlex.join(call) for call in calls)
    return f"{router_script()}\n{{ {commands}; }} </dev/null\n".encode()
