"""Subprocess helpers shared by terraform and cloud modules."""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

from vpn_node_builder.core.debug import debug_detail, is_debug
from vpn_node_builder.core.errors import VpnNodeBuilderError
from vpn_node_builder.core.output import emit_line, emit_trace, is_captured

# The maximum number of characters of command output in an error message.
MAX_ERROR_DETAIL = 1200


@dataclass(frozen=True)
class CommandResult:
    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


class ConsoleFilter(Protocol):
    def feed(self, line: str) -> Sequence[str]: ...

    def flush(self) -> Sequence[str]: ...


def _shown(args: Sequence[str]) -> str:
    """Return the command for a message. Hide the value of ``--password``."""
    shown = list(args)
    for index, arg in enumerate(args[:-1]):
        if arg == "--password":
            shown[index + 1] = "***"
    return " ".join(shown)


def _s3_bucket_from_args(args: Sequence[str]) -> str | None:
    for arg in args:
        if arg.startswith("s3://"):
            return arg.removeprefix("s3://").split("/", 1)[0]
    return None


def friendly_command_error(
    args: Sequence[str],
    *,
    returncode: int,
    detail: str,
) -> str:
    """Map known cloud/CLI failures to concise, actionable messages."""
    joined = _shown(args)
    text = detail or ""
    lower = text.lower()
    bucket = _s3_bucket_from_args(args)

    # AWS S3 create-bucket races after a recent delete (global name reuse delay).
    if (
        "operationaborted" in lower
        or "conflicting conditional operation" in lower
    ) and (
        "s3" in args
        and ("mb" in args or "create-bucket" in joined)
    ):
        name = bucket or "the requested bucket"
        return (
            f"Could not create S3 bucket {name!r}: AWS reports a conflicting "
            "operation in progress. This usually means the bucket was deleted "
            "recently and the name is not reusable yet. Wait a few minutes and "
            "retry."
        )

    if "bucketalreadyexists" in lower.replace(" ", ""):
        name = bucket or "the requested bucket"
        return (
            f"S3 bucket {name!r} already exists in another AWS account "
            "(bucket names are globally unique). Choose a different workspace "
            "name (VPNB_WORKSPACE_NAME), or select a unique bucket name in "
            "\"Cloud credentials\" of the dashboard. If you just deleted a "
            "bucket with this name, wait."
        )

    if "bucket names must be globally unique" in lower or "storageaccountalreadytaken" in lower:
        return (
            "A different customer already uses the name of the state storage. Select "
            "a unique bucket name in \"Cloud credentials\" of the dashboard, or set a "
            "different workspace name (VPNB_WORKSPACE_NAME)."
        )

    if "bucketalreadyownedbyyou" in lower.replace(" ", ""):
        name = bucket or "the requested bucket"
        return (
            f"S3 bucket {name!r} already exists in this account. "
            "Re-run with -i/--init if Terraform needs to reconfigure the backend."
        )

    if "nosuchbucket" in lower.replace(" ", ""):
        name = bucket or "the requested bucket"
        return (
            f"S3 bucket {name!r} does not exist. It may have been deleted; "
            "re-run with -i/--init to recreate state storage."
        )

    if "invalidaccesskeyid" in lower.replace(" ", "") or (
        "authfailure" in lower.replace(" ", "") and "aws" in args
    ):
        return (
            "AWS authentication failed. Check AWS_ACCESS_KEY / AWS_SECRET_KEY "
            "in cloud-creds.sh."
        )

    if "accessdenied" in lower.replace(" ", "") and "aws" in args:
        return (
            "AWS AccessDenied for this operation. The credentials in "
            "cloud-creds.sh may lack permission to manage S3 or EC2 resources."
        )

    if "az" in args and (
        "aadsts" in lower or "authentication failed" in lower or "login failed" in lower
    ):
        return (
            "Azure authentication failed. Check ARM_CLIENT_ID, "
            "ARM_CLIENT_SECRET, and ARM_TENANT_ID in cloud-creds.sh."
        )

    if "gcloud" in args and (
        "could not read json" in lower
        or "not authenticated" in lower
        or "reauthentication failed" in lower
    ):
        return (
            "Google Cloud authentication failed. Check GOOGLE_CREDENTIALS and "
            "GOOGLE_PROJECT in cloud-creds.sh."
        )

    # Default: show the command and the end of its output, which contains the cause.
    cleaned = re.sub(r"\x1b\[[0-9;]*m", "", text).strip()
    if cleaned and len(cleaned) > MAX_ERROR_DETAIL:
        cleaned = (
            "… (truncated; re-run with -d/--debug for full output)\n"
            + cleaned[-MAX_ERROR_DETAIL:].lstrip()
        )
    return (
        f"Command failed ({returncode}): {joined}"
        + (f"\n{cleaned}" if cleaned else "")
    )


def _raise_command_failed(result: CommandResult) -> None:
    detail = (result.stderr or result.stdout).strip()
    message = friendly_command_error(
        result.args, returncode=result.returncode, detail=detail
    )
    if is_debug() and detail:
        # Always attach raw output under --debug when we replaced it with a
        # friendlier summary (or when truncated).
        raw = re.sub(r"\x1b\[[0-9;]*m", "", detail).strip()
        if raw and raw not in message:
            message = f"{message}\n\n[debug] raw output:\n{raw}"
            debug_detail(f"command exit {result.returncode}")
    raise VpnNodeBuilderError(message)


def run_cmd(
    args: Sequence[str],
    *,
    environ: Mapping[str, str] | None = None,
    cwd: str | None = None,
    check: bool = True,
    capture: bool = True,
) -> CommandResult:
    """Run an external command.

    When ``capture`` is false, stdout/stderr are inherited (streaming). In the
    dashboard, the command cannot use the terminal: its output goes to the
    dashboard, and it gets no input.
    """
    if not capture and is_captured():
        return _stream_cmd(args, environ=environ, cwd=cwd, check=check)
    if is_debug():
        emit_trace(f"+ {_shown(args)}")

    completed = subprocess.run(
        list(args),
        cwd=cwd,
        env=dict(environ) if environ is not None else None,
        check=False,
        text=True,
        stdin=subprocess.DEVNULL if is_captured() else None,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )
    result = CommandResult(
        args=tuple(args),
        returncode=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
    )
    if check and result.returncode != 0:
        _raise_command_failed(result)
    elif is_debug() and result.returncode == 0 and capture:
        out = (result.stdout or result.stderr).strip()
        if out and len(out) <= 200:
            debug_detail(out.splitlines()[0])
    return result


def _stream_cmd(
    args: Sequence[str],
    *,
    environ: Mapping[str, str] | None,
    cwd: str | None,
    check: bool,
) -> CommandResult:
    """Run a command and send each line of its output to the dashboard."""
    return run_cmd_tee(
        args, log_path=Path(os.devnull), environ=environ, cwd=cwd, check=check
    )


def run_cmd_tee(
    args: Sequence[str],
    *,
    log_path: Path,
    environ: Mapping[str, str] | None = None,
    cwd: str | None = None,
    check: bool = True,
    console_filter: ConsoleFilter | None = None,
) -> CommandResult:
    """Run a command, tee combined stdout/stderr to ``log_path``, print filtered lines.

    ``console_filter`` only affects the console; the log always stores the raw
    stream. Filters may buffer lines and must be flushed at EOF. The error message
    of a failed command contains only the filtered lines.
    """
    if is_debug():
        emit_trace(f"+ {_shown(args)}")

    env = dict(environ) if environ is not None else None
    log_path.parent.mkdir(parents=True, exist_ok=True)
    recorded: list[str] = []
    shown: list[str] = []

    with (
        log_path.open("w", encoding="utf-8") as log_file,
        subprocess.Popen(
            list(args),
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL if is_captured() else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        ) as proc,
    ):
        assert proc.stdout is not None
        for raw in proc.stdout:
            log_file.write(raw)
            recorded.append(raw)
            line = raw.rstrip("\n")
            for kept in (line,) if console_filter is None else console_filter.feed(line):
                shown.append(kept)
                emit_line(kept)
        if console_filter is not None:
            for kept in console_filter.flush():
                shown.append(kept)
                emit_line(kept)
        returncode = proc.wait()

    result = CommandResult(
        args=tuple(args),
        returncode=returncode,
        stdout="".join(recorded),
        stderr="",
    )
    if check and result.returncode != 0:
        _raise_command_failed(replace(result, stdout="\n".join(shown)))
    return result


def run_interactive(args: Sequence[str]) -> int:
    """Give the terminal to a command, and wait for its end. Return its exit code."""
    try:
        return subprocess.run(list(args), check=False).returncode
    except OSError as exc:
        raise VpnNodeBuilderError(f"Could not run {args[0]}: {exc.strerror}.") from exc
