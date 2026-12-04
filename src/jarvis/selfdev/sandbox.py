"""Bounded, isolated test execution for generated code.

Generated code is untrusted. It is executed only inside the disposable worktree, with a
scrubbed environment, an allowlisted command, a wall-clock ceiling, and no credential.

If the environment cannot provide that isolation the result says so and
``isolation_ok`` is false, and the pipeline refuses to treat the run as evidence.
"""

from __future__ import annotations

import os
import subprocess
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
        env.update(extra)
    return env


def command_allowed(command: str) -> bool:
    normalised = ' '.join(command.split())
    return any(normalised.startswith(prefix) for prefix in ALLOWED_COMMAND_PREFIXES)


def run_in_sandbox(
    worktree: Path,
    *,
    command: str,
    timeout: float = 120.0,
    extra_env: dict[str, str] | None = None,
) -> SandboxResult:
    """Run an allowlisted test command inside the isolated worktree."""
    worktree = Path(worktree)
    started = time.monotonic()
    isolation = {
        'worktree_isolated': (worktree / '.git').exists(),
        'credentials_scrubbed': True,
        'timeout_enforced': True,
        'command_allowed': command_allowed(command),
        'network_blocked': False,
        'network_note': 'no OS-level network isolation is enforced on this platform',
    }

    if not isolation['command_allowed']:
        return SandboxResult(
            command=command,
            exit_code=1,
            stderr=f'command is not allowlisted: {command!r}',
            isolation=isolation,
            isolation_ok=False,
        )
    if not isolation['worktree_isolated']:
        return SandboxResult(
            command=command,
            exit_code=1,
            stderr='the working directory is not an isolated worktree',
            isolation=isolation,
            isolation_ok=False,
        )

    env = _scrubbed_env(extra_env)
    try:
        completed = subprocess.run(
            command,
            shell=False,
            cwd=str(worktree),
            env=env,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return SandboxResult(
            command=command,
            exit_code=124,
            stderr=f'the run exceeded its {timeout} second budget',
            duration_seconds=time.monotonic() - started,
            timed_out=True,
            isolation=isolation,
            isolation_ok=True,
        )
    except OSError as exc:
        return SandboxResult(
            command=command,
            exit_code=1,
            stderr=f'{type(exc).__name__}: {exc}',
            duration_seconds=time.monotonic() - started,
            isolation=isolation,
            isolation_ok=False,
        )

    isolation_ok = all(
        isolation[key] for key in ('worktree_isolated', 'credentials_scrubbed', 'timeout_enforced', 'command_allowed')
    )
    return SandboxResult(
        command=command,
        exit_code=completed.returncode,
        stdout=(completed.stdout or '')[:MAX_OUTPUT_CHARS],
        stderr=(completed.stderr or '')[:MAX_OUTPUT_CHARS],
        duration_seconds=time.monotonic() - started,
        timed_out=False,
        isolation=isolation,
        isolation_ok=isolation_ok,
    )
