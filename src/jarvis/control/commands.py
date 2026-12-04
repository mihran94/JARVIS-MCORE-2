"""Restricted machine-inspection commands (CTRL-01).

The control engine does not offer a shell. It offers a fixed table of read-only
inspection commands, and a command only runs when every part of it is on that table:

* the program is named, never a path, and never anything outside the table;
* the arguments fit the shape the table declares for that program;
* no argument contains a shell metacharacter, an environment expansion, a UNC path,
  a reserved device name or a traversal;
* the working directory is always the approved workspace, never the owner's cwd.

There is no command string anywhere in this module, so nothing a model, a document or
a screen produces can become an arbitrary operation. Every command is consequential
(R2) and therefore always needs an exact, single-use owner approval: a control
session narrows what may be inspected, it never authorises the run.
"""

from __future__ import annotations

import contextlib
import os
import re
import signal
import stat
import subprocess
import time
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from ..core.errors import Refused, UnsafePath
from ..core.paths import (
    FILE_ATTRIBUTE_REPARSE_POINT,
    assert_within,
    checked_directory,
    is_reserved_device_name,
)

#: The scope id a control session must declare to allow machine inspection.
#:
#: It is not an application id, so it can never collide with an installed program
#: published by the inventory.
MACHINE_SCOPE_APP_ID = 'jarvis.machine'

#: Characters that are never accepted in an argument.
#:
#: The list is deliberately long and deliberately conservative: an argument that
#: needs a character from this set is refused rather than quoted, because quoting is
#: where a command-injection filter usually goes wrong.
FORBIDDEN_ARGUMENT_CHARACTERS: frozenset[str] = frozenset(
    '&|><;`$(){}[]!*?\'"%^~,=+@#\n\r\t'
)

#: The characters an argument may contain, after the forbidden set is applied.
ALLOWED_ARGUMENT_PATTERN = re.compile(r'^[A-Za-z0-9 ._:/\\-]+$')

#: A program name for ``where``: an executable name, never a path.
PROGRAM_NAME_PATTERN = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')

#: The most output a command may produce before it is truncated.
MAX_COMMAND_OUTPUT_BYTES = 65_536

#: The longest a command may run.
MAX_COMMAND_TIMEOUT_SECONDS = 60.0


class ArgumentPolicy(StrEnum):
    """How an allow-listed program's arguments are shaped."""

    NO_ARGUMENTS = 'none'
    PROGRAM_NAME = 'program_name'
    WORKSPACE_PATH = 'workspace_path'


@dataclass(frozen=True)
class AllowedCommand:
    """One entry of the command table."""

    program: str
    summary: str
    policy: ArgumentPolicy
    min_args: int = 0
    max_args: int = 0
    #: The argument must be an existing regular file.
    requires_file: bool = False
    #: The argument must be an existing directory.
    requires_directory: bool = False


#: The command table. Nothing outside it may ever be executed.
COMMAND_ALLOWLIST: tuple[AllowedCommand, ...] = (
    AllowedCommand('ipconfig', 'show the network configuration', ArgumentPolicy.NO_ARGUMENTS),
    AllowedCommand('systeminfo', 'show the machine configuration', ArgumentPolicy.NO_ARGUMENTS),
    AllowedCommand('tasklist', 'list the running processes', ArgumentPolicy.NO_ARGUMENTS),
    AllowedCommand('ver', 'show the operating system version', ArgumentPolicy.NO_ARGUMENTS),
    AllowedCommand('whoami', 'show the identity of the current user', ArgumentPolicy.NO_ARGUMENTS),
    AllowedCommand('hostname', 'show the machine name', ArgumentPolicy.NO_ARGUMENTS),
    AllowedCommand(
        'where',
        'locate an executable on the search path',
        ArgumentPolicy.PROGRAM_NAME,
        min_args=1,
        max_args=1,
    ),
    AllowedCommand(
        'dir',
        'list a directory inside the approved workspace',
        ArgumentPolicy.WORKSPACE_PATH,
        min_args=0,
        max_args=1,
        requires_directory=True,
    ),
    AllowedCommand(
        'type',
        'print a file inside the approved workspace',
        ArgumentPolicy.WORKSPACE_PATH,
        min_args=1,
        max_args=1,
        requires_file=True,
    ),
)

COMMANDS_BY_NAME: dict[str, AllowedCommand] = {item.program: item for item in COMMAND_ALLOWLIST}


@dataclass
class CommandResult:
    """What one command produced."""

    argv: tuple[str, ...]
    exit_code: int | None = None
    stdout: str = ''
    stderr: str = ''
    timed_out: bool = False
    truncated: bool = False
    duration_seconds: float = 0.0
    runner_id: str = 'unknown'


class CommandRunner(Protocol):
    """Runs one already-validated argument vector."""

    runner_id: str

    def available(self) -> bool:
        """True when this runner may execute anything at all."""
        ...

    def run(self, argv: tuple[str, ...], *, cwd: Path, timeout_seconds: float) -> CommandResult:
        """Execute ``argv`` without a shell, bounded by a timeout."""
        ...


@dataclass
class SimulatedCommandRunner:
    """A deterministic runner: it never starts a process.

    The suite runs against this, so no test can ever execute a real command. The
    canned answers are explicitly labelled, because a simulated answer must never be
    mistaken for a fact about the owner's machine.
    """

    runner_id: str = 'simulated'
    outputs: dict[str, str] = field(default_factory=dict)
    exit_codes: dict[str, int] = field(default_factory=dict)
    failing_programs: frozenset[str] = frozenset()
    hanging_programs: frozenset[str] = frozenset()
    calls: list[tuple[str, ...]] = field(default_factory=list)
    working_directories: list[str] = field(default_factory=list)

    def available(self) -> bool:
        return True

    def run(self, argv: tuple[str, ...], *, cwd: Path, timeout_seconds: float) -> CommandResult:
        self.calls.append(tuple(argv))
        self.working_directories.append(str(cwd))
        program = argv[0]
        if program in self.hanging_programs:
            return CommandResult(
                argv=tuple(argv),
                exit_code=None,
                stdout='',
                stderr='',
                timed_out=True,
                duration_seconds=timeout_seconds,
                runner_id=self.runner_id,
            )
        exit_code = self.exit_codes.get(program, 0)
        if program in self.failing_programs:
            exit_code = exit_code or 1
        stdout = self.outputs.get(program, f'[simulated] {program} produced no output')
        return CommandResult(
            argv=tuple(argv),
            exit_code=exit_code,
            stdout=stdout,
            stderr='',
            timed_out=False,
            duration_seconds=0.0,
            runner_id=self.runner_id,
        )


class SubprocessCommandRunner:
    """Runs an allow-listed command with no shell, bounded by a timeout.

    The runner is disabled unless it is explicitly authorised, so the default wiring
    of the control engine cannot execute anything. Even when authorised it only ever
    receives an argument vector that passed the allow-list, it never uses a shell,
    and it kills the whole process tree when the command overruns its timeout.
    """

    runner_id = 'subprocess'

    def __init__(
        self,
        *,
        authorised: bool = False,
        popen_factory: Any = subprocess.Popen,
        killer: Any = None,
        max_output_bytes: int = MAX_COMMAND_OUTPUT_BYTES,
    ) -> None:
        self.authorised = bool(authorised)
        self._popen_factory = popen_factory
        self._killer = killer
        self.max_output_bytes = int(max_output_bytes)

    def available(self) -> bool:
        return self.authorised

    def run(self, argv: tuple[str, ...], *, cwd: Path, timeout_seconds: float) -> CommandResult:
        if not self.authorised:
            raise Refused(
                'Command execution is not authorised; no process was started',
                code='command_execution_not_authorised',
            )
        started = time.monotonic()
        creation_kwargs: dict[str, Any] = {}
        if os.name == 'nt':
            creation_kwargs['creationflags'] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            creation_kwargs['start_new_session'] = True
        try:
            process = self._popen_factory(
                list(argv),
                shell=False,
                cwd=str(cwd),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                **creation_kwargs,
            )
        except OSError as exc:
            raise Refused(
                f'The allow-listed command could not be started: {exc}',
                code='command_start_failed',
            ) from exc

        try:
            stdout, stderr = process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            self.kill_tree(process)
            stdout, stderr = process.communicate()
            return CommandResult(
                argv=tuple(argv),
                exit_code=None,
                stdout=_decode(stdout),
                stderr=_decode(stderr),
                timed_out=True,
                truncated=True,
                duration_seconds=time.monotonic() - started,
                runner_id=self.runner_id,
            )

        out = _decode(stdout)
        err = _decode(stderr)
        truncated = False
        if len(out) > self.max_output_bytes:
            out = out[: self.max_output_bytes]
            truncated = True
        if len(err) > self.max_output_bytes:
            err = err[: self.max_output_bytes]
            truncated = True
        return CommandResult(
            argv=tuple(argv),
            exit_code=process.returncode,
            stdout=out,
            stderr=err,
            timed_out=False,
            truncated=truncated,
            duration_seconds=time.monotonic() - started,
            runner_id=self.runner_id,
        )

    def kill_tree(self, process: Any) -> None:
        """Kill the command and everything it started.

        A command that overruns its timeout must not leave children behind, so the
        whole tree is killed rather than the direct child alone.
        """
        pid = getattr(process, 'pid', None)
        if pid is None:
            return
        if self._killer is not None:
            self._killer(pid)
            return
        if os.name == 'nt':
            with contextlib.suppress(Exception):
                subprocess.run(
                    ['taskkill', '/F', '/T', '/PID', str(pid)],
                    check=False,
                    capture_output=True,
                    timeout=10,
                )
            return
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            with contextlib.suppress(Exception):
                process.kill()


def _decode(raw: bytes | None) -> str:
    if not raw:
        return ''
    return raw.decode('utf-8', errors='replace')


def _has_device_component(value: str) -> bool:
    """True when any path component is a reserved Windows device name."""
    return any(part and is_reserved_device_name(part) for part in re.split(r'[\\/]', value))


def _reject_unsafe_argument(value: str) -> None:
    """Refuse an argument that could mean something other than itself."""
    if not value:
        raise Refused('An empty argument is never accepted', code='command_argument_rejected')
    for character in FORBIDDEN_ARGUMENT_CHARACTERS:
        if character in value:
            raise Refused(
                f'The argument contains {character!r}, which is a shell metacharacter or an expansion',
                code='command_argument_rejected',
            )
    if not ALLOWED_ARGUMENT_PATTERN.fullmatch(value):
        raise Refused(
            'The argument contains characters that are never accepted in a command argument',
            code='command_argument_rejected',
        )
    if value.startswith('\\\\') or value.startswith('//'):
        raise Refused('A UNC path is never accepted', code='command_argument_rejected')
    if '..' in value:
        raise Refused('A path traversal is never accepted', code='command_argument_rejected')
    if _has_device_component(value):
        raise Refused('A reserved device name is never accepted', code='command_argument_rejected')


def _resolve_workspace_path(workspace: Path, value: str) -> Path:
    """Resolve an argument to a path inside the approved workspace."""
    candidate = Path(value)
    if value.startswith('-') or (value.startswith('/') and not candidate.is_absolute()):
        raise Refused(
            'A switch is never accepted; only a path inside the approved workspace is',
            code='command_argument_rejected',
        )
    if not candidate.is_absolute():
        candidate = workspace / candidate
    try:
        resolved = Path(os.path.abspath(candidate))
    except OSError as exc:
        raise Refused(f'The path could not be resolved: {exc}', code='command_argument_rejected') from exc
    try:
        return assert_within(workspace, resolved)
    except UnsafePath as exc:
        raise Refused(
            'The path is outside the approved workspace',
            code='path_outside_workspace',
        ) from exc


def _assert_real_file(path: Path) -> None:
    """Refuse a path that is a link, or that hides one in its directory chain.

    Containment is lexical, so a link inside the workspace could otherwise point at a
    file outside it. The chain and the file itself are therefore checked for real.
    """
    try:
        checked_directory(path.parent)
    except UnsafePath as exc:
        raise Refused(
            f'The directory chain is not a real directory: {exc}',
            code='command_argument_rejected',
        ) from exc
    try:
        info = path.lstat()
    except OSError as exc:
        raise Refused(
            f'The path could not be inspected: {exc}',
            code='command_argument_rejected',
        ) from exc
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        raise Refused(
            'A link is never accepted as a command argument',
            code='command_argument_rejected',
        )
    if not stat.S_ISREG(info.st_mode):
        raise Refused(
            'The path is not a regular file inside the approved workspace',
            code='command_path_not_a_file',
        )


def _assert_real_directory(path: Path) -> None:
    """Refuse a directory that is a link, or that hides one in its chain."""
    try:
        info = path.lstat()
    except OSError as exc:
        raise Refused(
            f'The path could not be inspected: {exc}',
            code='command_argument_rejected',
        ) from exc
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        raise Refused(
            'A link is never accepted as a command argument',
            code='command_argument_rejected',
        )
    if not stat.S_ISDIR(info.st_mode):
        raise Refused(
            'The path is not a directory inside the approved workspace',
            code='command_path_not_a_directory',
        )
    try:
        checked_directory(path)
    except UnsafePath as exc:
        raise Refused(
            f'The directory chain is not a real directory: {exc}',
            code='command_argument_rejected',
        ) from exc


def validate_command(program: str, args: tuple[str, ...], workspace: Path) -> tuple[str, ...]:
    """Validate a request against the command table and return the argument vector.

    Raises :class:`Refused` with a stable code for every rejection. Nothing is
    executed here, so a rejected request has no effect at all.
    """
    name = (program or '').strip().lower()
    command = COMMANDS_BY_NAME.get(name)
    if command is None:
        raise Refused(
            f'{program!r} is not an allow-listed command; allowed: '
            f'{", ".join(sorted(COMMANDS_BY_NAME))}',
            code='command_not_allowlisted',
        )
    if len(args) < command.min_args or len(args) > command.max_args:
        raise Refused(
            f'{name} accepts between {command.min_args} and {command.max_args} arguments',
            code='command_argument_count',
        )

    validated: list[str] = []
    for value in args:
        _reject_unsafe_argument(value)
        validated.append(value)

    if command.policy is ArgumentPolicy.PROGRAM_NAME:
        for value in validated:
            if not PROGRAM_NAME_PATTERN.fullmatch(value):
                raise Refused(
                    'Only an executable name is accepted, never a path',
                    code='command_argument_rejected',
                )
    elif command.policy is ArgumentPolicy.WORKSPACE_PATH:
        for index, value in enumerate(validated):
            resolved = _resolve_workspace_path(workspace, value)
            if not resolved.exists():
                raise Refused(
                    'The path does not exist inside the approved workspace',
                    code='command_path_missing',
                )
            if command.requires_file:
                _assert_real_file(resolved)
            if command.requires_directory:
                _assert_real_directory(resolved)
            validated[index] = str(resolved)
    return (command.program, *validated)


class CommandBroker:
    """Validates a command against the table and runs it."""

    def __init__(self, *, runner: CommandRunner | None = None) -> None:
        self._runner: CommandRunner = runner or SubprocessCommandRunner(authorised=False)

    @property
    def runner(self) -> CommandRunner:
        return self._runner

    def set_runner(self, runner: CommandRunner) -> None:
        self._runner = runner

    def available(self) -> bool:
        return bool(self._runner.available())

    def allowed_commands(self) -> tuple[AllowedCommand, ...]:
        return COMMAND_ALLOWLIST

    def validate(self, *, program: str, args: tuple[str, ...], workspace: Path) -> tuple[str, ...]:
        return validate_command(program, args, workspace)

    def execute(self, *, argv: tuple[str, ...], workspace: Path, timeout_seconds: float) -> CommandResult:
        timeout = max(0.5, min(float(timeout_seconds), MAX_COMMAND_TIMEOUT_SECONDS))
        return self._runner.run(argv, cwd=workspace, timeout_seconds=timeout)
