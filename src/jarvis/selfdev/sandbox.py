"""Fail-closed execution boundary for untrusted generated code.

A linked Git worktree is not an operating-system sandbox, so this module refuses to
execute anything until a backend has **demonstrated** filesystem, network, process,
credential and resource isolation. The default backend is :class:`NullIsolation`, which
is never verified, so the shipped behaviour is unchanged: nothing runs.

When a verified backend is supplied (see :mod:`jarvis.selfdev.isolation`), the command
still has to pass the allowlist, still runs with a scrubbed environment, still runs with
no shell, and is still killed as a whole process group when the deadline passes.
"""

from __future__ import annotations

import contextlib
import os
import shlex
import signal
import subprocess
import time
from pathlib import Path

from .isolation import IsolationBackend, build_isolation
from .models import SandboxResult

#: Only these command shapes may be executed. No shell, no arbitrary executable.
ALLOWED_COMMAND_PREFIXES: tuple[str, ...] = (
    'python -m pytest',
    'python -m ruff',
    'npm run test',
    'npm run typecheck',
    'npm run build',
)

#: Environment variables a test run may see. Everything else, including every
#: credential, is removed.
ENV_ALLOWLIST: tuple[str, ...] = (
    'PATH',
    'SYSTEMROOT',
    'WINDIR',
    'COMSPEC',
    'TEMP',
    'TMP',
    'HOME',
    'USERPROFILE',
    'APPDATA',
    'LOCALAPPDATA',
    'PYTHONPATH',
    'PYTHONHASHSEED',
    'LANG',
    'LC_ALL',
)

#: Variable names that must never reach a generated test, even if allowlisted by accident.
FORBIDDEN_ENV_MARKERS: tuple[str, ...] = ('KEY', 'TOKEN', 'SECRET', 'PASSWORD', 'CREDENTIAL', 'COOKIE')

MAX_OUTPUT_CHARS = 40_000


def _scrubbed_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env: dict[str, str] = {}
    for name in ENV_ALLOWLIST:
        value = os.environ.get(name)
        if value is None:
            continue
        if any(marker in name.upper() for marker in FORBIDDEN_ENV_MARKERS):
            continue
        env[name] = value
    # Reduce accidental network use; this is a deterrent, not a firewall.
    env.setdefault('NO_PROXY', '*')
    env.setdefault('PIP_NO_INDEX', '1')
    env.setdefault('PYTHONDONTWRITEBYTECODE', '1')
    if extra:
        for name, value in extra.items():
            if name in ENV_ALLOWLIST and not any(marker in name.upper() for marker in FORBIDDEN_ENV_MARKERS):
                env[name] = value
    return env


def command_allowed(command: str) -> bool:
    normalised = ' '.join(command.split())
    return any(normalised == prefix or normalised.startswith(prefix + ' ') for prefix in ALLOWED_COMMAND_PREFIXES)


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + f'\n... [truncated {len(text) - MAX_OUTPUT_CHARS} characters]'


def run_in_sandbox(
    worktree: Path,
    *,
    command: str,
    timeout: float = 120.0,
    extra_env: dict[str, str] | None = None,
    isolation: IsolationBackend | None = None,
) -> SandboxResult:
    """Run one allowlisted command, but only inside a backend that proved its isolation.

    Preserve the executor contract for callers; neither the requested timeout nor
    additional environment variables can enable host execution on their own.
    """
    worktree = Path(worktree)
    started = time.monotonic()
    backend = isolation if isolation is not None else build_isolation('null')
    report = backend.probe(worktree)

    isolation_facts = {
        'backend': report.backend_id,
        'linked_worktree_marker': (worktree / '.git').is_file(),
        'worktree_isolated': report.filesystem_isolated,
        'credentials_scrubbed': report.credentials_scrubbed,
        'timeout_enforced': report.verified,
        'command_allowed': command_allowed(command),
        'network_blocked': report.network_isolated,
        'filesystem_isolated': report.filesystem_isolated,
        'process_isolated': report.process_isolated,
        'resource_limits': report.resource_limits,
        'isolation_verified': report.verified,
        'isolation_reason': report.reason,
        'execution_started': False,
    }

    if not isolation_facts['command_allowed']:
        reason = f'command is not allowlisted: {command!r}'
    elif not isolation_facts['linked_worktree_marker']:
        reason = 'the working directory is not an isolated worktree'
    elif not report.verified:
        reason = (
            'execution refused: verified OS-level filesystem, process and network '
            f'isolation is unavailable ({report.reason})'
        )
    else:
        reason = ''

    if reason:
        return SandboxResult(
            command=command,
            exit_code=1,
            stderr=reason,
            duration_seconds=time.monotonic() - started,
            isolation=isolation_facts,
            isolation_ok=False,
        )

    try:
        argv = shlex.split(command)
    except ValueError as exc:
        return SandboxResult(
            command=command,
            exit_code=1,
            stderr=f'command could not be parsed: {exc}',
            duration_seconds=time.monotonic() - started,
            isolation=isolation_facts,
            isolation_ok=False,
        )

    env = _scrubbed_env(extra_env)
    plan = backend.plan(argv, worktree=worktree, env=env, timeout=timeout)

    process = subprocess.Popen(  # noqa: S603 - allowlisted argv, no shell
        plan.argv,
        cwd=str(plan.cwd),
        env=plan.env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    isolation_facts['execution_started'] = True
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        exit_code = process.returncode
    except subprocess.TimeoutExpired:
        _terminate_process_group(process)
        stdout, stderr = process.communicate()
        exit_code = 124
        stderr = f'{stderr}\n[timeout after {timeout}s; the process group was terminated]'

    return SandboxResult(
        command=command,
        exit_code=exit_code,
        stdout=_truncate(stdout or ''),
        stderr=_truncate(stderr or ''),
        duration_seconds=time.monotonic() - started,
        isolation=isolation_facts,
        isolation_ok=True,
    )


def _terminate_process_group(process: subprocess.Popen[str]) -> None:
    """Kill the whole process tree, so a spawned tree cannot outlive the deadline.

    POSIX has process groups; Windows does not, and ``os.getpgid`` does not exist there.
    The Windows isolation backends kill the tree themselves through their job object, so
    this only has to terminate the direct child there.
    """
    if hasattr(os, 'killpg') and hasattr(os, 'getpgid'):
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            return
        except (ProcessLookupError, PermissionError, OSError):  # pragma: no cover - race
            pass
    with contextlib.suppress(OSError):  # pragma: no cover - already gone
        process.kill()
