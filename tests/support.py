"""Test support helpers.

Kept separate from ``conftest.py`` so test modules can import them explicitly.
Several helpers deliberately corrupt the database the way a hostile local process or a
buggy component might, then prove the execution-time gate still refuses.
"""

from __future__ import annotations

import errno
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from jarvis.app import App
from jarvis.core.hashing import digest
from jarvis.storage.mapping import row_to_proposal
from jarvis.tasks.models import ActionProposal

REPORT_GOAL = 'Jarvis, check my PC and create a system report in the approved workspace'
STATS_GOAL = 'check my pc status'
CREATE_FILE_GOAL = 'create a file named notes with content "hello jarvis"'


def pending_actions(task: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in task['actions'] if a['status'] == 'proposed']


def approve_all(orchestrator, task: dict[str, Any]) -> dict[str, Any]:
    for action in pending_actions(task):
        task = orchestrator.approve_action(action['action_id'], action['action_hash'])
    return task


def action_by_tool(task: dict[str, Any], tool_id: str) -> dict[str, Any]:
    for action in task['actions']:
        if action['tool_id'] == tool_id:
            return action
    raise AssertionError(f'no action with tool_id {tool_id!r}')


def make_file_symlink_or_skip(link: Path, target: Path) -> None:
    """Keep real link coverage wherever supported; do not hide unrelated IO errors."""
    try:
        link.symlink_to(target)
    except OSError as error:
        if getattr(error, 'winerror', None) == 1314:
            pytest.skip('file symlink creation unavailable: Windows privilege not held (WinError 1314)')
        if error.errno in {errno.ENOSYS, errno.EOPNOTSUPP}:
            pytest.skip(f'file symlink creation unsupported by this filesystem: errno {error.errno}')
        raise


def make_dir_link(link: Path, target: Path) -> bool:
    """Create a directory junction (Windows, no administrator needed) or a symlink."""
    if os.name == 'nt':
        result = subprocess.run(  # noqa: S603 - fixed argv, no shell, test-only
            ['cmd', '/c', 'mklink', '/J', str(link), str(target)],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode == 0
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        return False
    return True


def tamper_action(app: App, action_id: str, **changes: Any) -> ActionProposal:
    """Rewrite an action row and recompute its hash, as a hostile local process could.

    Recomputing the hash means an approval the owner already gave still matches, so the
    test proves the execution-time policy gate rather than merely the hash comparison.
    """
    proposal = row_to_proposal(app.repos.get_action(action_id))
    data = proposal.model_dump()
    data.update(changes)
    if 'effects' in changes:
        data['effects'] = tuple(changes['effects'])
    rebuilt = ActionProposal(**{**data, 'action_hash': ''})
    rebuilt.action_hash = rebuilt.compute_hash()

    with app.db.tx() as cur:
        cur.execute(
            'UPDATE actions SET tool_id = ?, tool_version = ?, typed_args = ?, risk = ?, '
            'target = ?, effects = ?, estimated_cost = ?, action_hash = ?, expires_at = ? '
            'WHERE action_id = ?',
            (
                rebuilt.tool_id,
                rebuilt.tool_version,
                json.dumps(rebuilt.typed_args, sort_keys=True),
                rebuilt.risk.value,
                rebuilt.target,
                json.dumps(list(rebuilt.effects), sort_keys=True),
                rebuilt.estimated_cost,
                rebuilt.action_hash,
                rebuilt.expires_at,
                action_id,
            ),
        )
    return rebuilt


def set_expiry(app: App, action_id: str, expires_at: float) -> None:
    with app.db.tx() as cur:
        cur.execute('UPDATE actions SET expires_at = ? WHERE action_id = ?', (expires_at, action_id))


def set_approval_expiry(app: App, action_id: str, expires_at: float) -> None:
    with app.db.tx() as cur:
        cur.execute('UPDATE approvals SET expires_at = ? WHERE action_id = ?', (expires_at, action_id))


def recompute_plan_hash(app: App, task_id: str) -> str:
    actions = [row_to_proposal(row).hash_material() for row in app.repos.actions_for_task(task_id)]
    plan_hash = digest({'task_id': task_id, 'plan_version': 1, 'actions': actions})
    with app.db.tx() as cur:
        cur.execute('UPDATE tasks SET plan_hash = ? WHERE task_id = ?', (plan_hash, task_id))
    return plan_hash


def force_task_status(app: App, task_id: str, status: str) -> None:
    with app.db.tx() as cur:
        cur.execute('UPDATE tasks SET status = ? WHERE task_id = ?', (status, task_id))


def _python_version_probe() -> str:
    """A snippet that a real interpreter answers and a store alias stub does not."""
    return 'import sys; print(sys.version_info[0])'


def _interpreter_candidates() -> list[str]:
    """Every interpreter that could run a snippet on this host, best first."""
    candidates: list[str] = []
    for candidate in (sys.executable, getattr(sys, '_base_executable', '') or ''):
        if candidate and candidate not in candidates:
            candidates.append(candidate)
    for name in ('python', 'python3'):
        found = shutil.which(name)
        if found and found not in candidates:
            candidates.append(found)
    return candidates


def _child_environments() -> list[tuple[str, dict[str, str] | None]]:
    """The environments a child is tried with: inherited first, then a minimal one."""
    minimal = {
        name: os.environ[name]
        for name in ('PATH', 'SYSTEMROOT', 'WINDIR', 'SystemDrive', 'COMSPEC', 'PATHEXT', 'TEMP', 'TMP')
        if name in os.environ
    }
    return [('inherited', None), ('minimal', minimal)]


def find_interpreter() -> str:
    """Find an interpreter that really is Python on this host.

    A hosted Windows runner can refuse to create the process at all, and the python on the
    path can be the Microsoft Store alias, which is not Python. Every attempt is recorded,
    so a failure names exactly what was tried and what each attempt said.
    """
    attempts: list[str] = []
    for interpreter in _interpreter_candidates():
        for label, environment in _child_environments():
            try:
                completed = subprocess.run(  # noqa: S603 - fixed argv, no shell, test-only
                    [interpreter, '-c', _python_version_probe()],
                    capture_output=True,
                    text=True,
                    check=False,
                    env=environment,
                )
            except OSError as exc:
                attempts.append(f'{interpreter} ({label}): {type(exc).__name__}: {exc}')
                continue
            if completed.returncode == 0 and completed.stdout.strip() == '3':
                return interpreter
            attempts.append(
                f'{interpreter} ({label}): not a usable interpreter: '
                f'{(completed.stdout or "").strip()[:120]!r} {(completed.stderr or "").strip()[:120]!r}'
            )
    detail = ' | '.join(attempts)
    raise AssertionError(
        'no usable interpreter could be started. '
        f'sys.executable={sys.executable!r} exists={os.path.exists(sys.executable)} '
        f'PATH={os.environ.get("PATH", "")!r}. attempts: {detail}'
    )


def host_health() -> dict[str, Any]:
    """What this host can still do with its own interpreter.

    The Windows launcher rewrites the access-control list of the interpreter
    installation while a sandbox runs and takes it back afterwards. If that write or
    its restore is wrong, the host loses the ability to read or start its own
    Python, and every later test that starts a child fails with "Access is denied" -
    a failure that looks like anything but the sandbox that caused it. This records
    what still works, so the damage is caught where it happens instead of surfacing
    somewhere else entirely.
    """
    report: dict[str, Any] = {
        'executable': sys.executable,
        'exists': os.path.exists(sys.executable),
    }
    try:
        with open(sys.executable, 'rb') as handle:
            report['readable'] = bool(handle.read(16))
    except OSError as exc:
        report['readable'] = f'{type(exc).__name__}: {exc}'
    try:
        report['directory_entries'] = len(os.listdir(str(Path(sys.executable).parent)))
    except OSError as exc:
        report['directory_entries'] = f'{type(exc).__name__}: {exc}'
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [sys.executable, '-c', 'import sys; print(sys.version_info[0])'],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        report['start'] = f'exit {completed.returncode}: {((completed.stdout or completed.stderr or "").strip())[:160]}'
    except (OSError, subprocess.SubprocessError) as exc:
        report['start'] = f'{type(exc).__name__}: {exc}'
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ['cmd', '/c', 'echo ready'],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        report['any_process'] = f'exit {completed.returncode}'
    except (OSError, subprocess.SubprocessError) as exc:
        report['any_process'] = f'{type(exc).__name__}: {exc}'
    return report


#: The state of the host, as observed before and after the isolation work.
HOST_HEALTH: dict[str, Any] = {}


#: Evidence that a test wants to leave behind. The session publishes it as CI
#: annotations. A test that prints while pytest captures its output never reaches
#: the runner's log: the captured text is thrown away when the test passes, so a
#: passing test that proves something leaves no trace at all.
NOTES: list[tuple[str, str]] = []


def announce(title: str, text: str) -> None:
    """Leave a note for the job log, so a passing test still leaves evidence."""
    NOTES.append((str(title), str(text)))


def run_python(code: str, *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run a snippet in a fresh interpreter of the same Python.

    The test that uses this helper is about what the child imports, not about how the child
    was started, so a working route proves the same thing.
    """
    interpreter = find_interpreter()
    return subprocess.run(  # noqa: S603 - fixed argv, no shell, test-only
        [interpreter, '-c', code],
        capture_output=True,
        text=True,
        check=False,
        cwd=cwd,
    )
