"""Fail-closed execution boundary for untrusted generated code.

A linked Git worktree is not an operating-system sandbox. Until a reviewed
executor can enforce filesystem, process, and network isolation, generated
tests must not execute on the host. Normal developer/CI tests are unaffected.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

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


def run_in_sandbox(
    worktree: Path,
    *,
    command: str,
    timeout: float = 120.0,
    extra_env: dict[str, str] | None = None,
) -> SandboxResult:
    """Refuse execution until a genuine isolation backend is implemented.

    Preserve the executor contract for callers; neither the requested timeout
    nor additional environment variables can enable host execution.
    """
    worktree = Path(worktree)
    started = time.monotonic()
    isolation = {
        'linked_worktree_marker': (worktree / '.git').is_file(),
        'worktree_isolated': False,
        'credentials_scrubbed': False,
        'timeout_enforced': False,
        'command_allowed': command_allowed(command),
        'network_blocked': False,
        'filesystem_isolated': False,
        'process_isolated': False,
        'execution_started': False,
        'network_note': 'no reviewed OS-level isolation backend is configured',
    }

    if not isolation['command_allowed']:
        reason = f'command is not allowlisted: {command!r}'
    elif not isolation['linked_worktree_marker']:
        reason = 'the working directory is not an isolated worktree'
    else:
        reason = 'execution refused: verified OS-level filesystem, process and network isolation is unavailable'

    return SandboxResult(
        command=command,
        exit_code=1,
        stderr=reason,
        duration_seconds=time.monotonic() - started,
        isolation=isolation,
        isolation_ok=False,
    )
