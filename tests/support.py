"""Test support helpers.

Kept separate from ``conftest.py`` so test modules can import them explicitly.
Several helpers deliberately corrupt the database the way a hostile local process or a
buggy component might, then prove the execution-time gate still refuses.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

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


def run_python(code: str, *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run a snippet in a fresh interpreter of the same Python.

    A child interpreter is not always startable: a hosted Windows runner can refuse to
    create the process, and the reason is not obvious. Every attempt is recorded, so a
    failure names exactly what was tried and what each attempt said, and a runner that
    needs a different route to the same interpreter still gets one.

    The test that uses this helper is about what the *child* imports, not about how the
    child was started, so a working route proves the same thing.
    """
    attempts: list[str] = []
    interpreters: list[str] = [sys.executable]
    on_path = shutil.which('python')
    if on_path and os.path.normcase(on_path) != os.path.normcase(sys.executable):
        interpreters.append(on_path)
    minimal = {
        name: os.environ[name]
        for name in ('PATH', 'SYSTEMROOT', 'WINDIR', 'SystemDrive', 'COMSPEC', 'PATHEXT', 'TEMP', 'TMP')
        if name in os.environ
    }
    for interpreter in interpreters:
        for label, environment in (('inherited', None), ('minimal', minimal)):
            try:
                return subprocess.run(  # noqa: S603 - fixed argv, no shell, test-only
                    [interpreter, '-c', code],
                    capture_output=True,
                    text=True,
                    check=False,
                    cwd=cwd,
                    env=environment,
                )
            except OSError as exc:
                attempts.append(f'{interpreter} ({label}): {type(exc).__name__}: {exc}')
    raise AssertionError('no interpreter could be started: ' + ' | '.join(attempts))
