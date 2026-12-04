"""Crash recovery: a process that dies mid-effect must never be silently re-run.

This is a real crash, not a simulated one. A child process claims an action (the broker
commits ``running`` in its own transaction), the tool starts an effect and then blocks.
The parent kills the child with SIGKILL while the effect is in flight, then reopens the
database and proves:

* the task is reconciled, not re-dispatched;
* dispatching the claimed action again is refused as ``already_claimed`` and recorded as
  uncertain;
* no result row is invented for work whose outcome is unknown;
* the audit chain is still intact;
* the marker the tool wrote proves an effect really did start.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.core.errors import InvalidState
from jarvis.tasks.models import TaskStatus

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CHILD = '''
import sys
import time
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from jarvis.app import App
from jarvis.tasks.models import RiskLevel
from jarvis.tools.base import Tool, ToolOutcome, ToolSpec


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SlowTool(Tool):
    spec = ToolSpec(
        tool_id="test.slow",
        version="1.0.0",
        title="slow test tool",
        risk=RiskLevel.R0,
        effects=("test:slow",),
        args_model=Args,
    )

    def run(self, args, ctx):
        # The effect starts here and then the process is killed while it is in flight.
        Path(ctx.data_root, "claimed.marker").write_text("effect started", encoding="utf-8")
        time.sleep(120)
        return ToolOutcome(output={"ok": True})


root = Path(sys.argv[1])
with App.open(root) as app:
    app.registry.register(SlowTool())
    task = app.orchestrator.submit_typed_action(tool_id="test.slow", typed_args={}, source="cli")
    Path(root, "task_id.txt").write_text(task["task"]["task_id"], encoding="utf-8")
    app.orchestrator.run(task["task"]["task_id"])
'''


def _wait_for(path: Path, *, timeout: float = 60.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return
        time.sleep(0.05)
    raise AssertionError(f'{path} never appeared')


@pytest.mark.skipif(os.name == 'nt', reason='POSIX signal semantics')
def test_a_process_killed_mid_effect_is_reconciled_and_never_re_dispatched(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    script = tmp_path / 'child.py'
    script.write_text(CHILD, encoding='utf-8')

    env = dict(os.environ)
    env['PYTHONPATH'] = str(PROJECT_ROOT / 'src')
    child = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
        [sys.executable, str(script), str(root)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        _wait_for(root / 'claimed.marker')
        os.killpg(os.getpgid(child.pid), signal.SIGKILL)
        child.wait(timeout=30)
    finally:
        if child.poll() is None:  # pragma: no cover - defensive
            os.killpg(os.getpgid(child.pid), signal.SIGKILL)
            child.wait(timeout=30)

    assert child.returncode != 0, 'the child was expected to die'
    assert (root / 'claimed.marker').read_text(encoding='utf-8') == 'effect started'
    task_id = (root / 'task_id.txt').read_text(encoding='utf-8').strip()

    with App.open(root) as app:
        action = app.repos.actions_for_task(task_id)[0]
        action_id = action['action_id']
        # The claim survived the crash: the action is still marked running.
        assert action['status'] == 'running'
        # Nothing invented a result for work whose outcome is unknown.
        assert app.repos.get_result(action_id) is None

        recovery = app.orchestrator.recover()
        assert task_id in recovery['reconciled']
        assert app.repos.get_task(task_id)['status'] == TaskStatus.NEEDS_RECONCILIATION.value

        # Re-dispatching the claimed action is refused and recorded as uncertain.
        marker = root / 'claimed.marker'
        before = marker.stat().st_mtime_ns
        result = app.broker.dispatch(action_id=action_id, deadline_seconds=5)
        assert result['status'] == 'uncertain'
        assert result['error_code'] == 'already_claimed'

        # The uncertainty is recorded, never reported as a success ...
        stored = app.repos.get_result(action_id)
        assert stored is not None
        assert stored['status'] == 'uncertain'
        assert stored['error_code'] == 'already_claimed'
        # ... and the effect was not applied a second time.
        assert marker.stat().st_mtime_ns == before
        assert marker.read_text(encoding='utf-8') == 'effect started'

        # The task cannot simply be run again.
        with pytest.raises(InvalidState):
            app.orchestrator.run(task_id)

        # The record of what happened is intact.
        assert app.audit.verify_chain()['intact'] is True
        events = {event['event'] for event in app.audit.for_task(task_id)}
        assert 'recovery_scan' in {event['event'] for event in app.audit.recent(200)}
        assert 'dispatch_result' in events or 'dispatch_started' in events


@pytest.mark.skipif(os.name == 'nt', reason='POSIX signal semantics')
def test_a_queued_task_survives_a_crash_and_is_still_resumable(tmp_path: Path) -> None:
    """A task with no effect yet must not be reconciled away by a restart."""
    root = tmp_path / 'data'
    with App.open(root) as app:
        from support import REPORT_GOAL

        task = app.orchestrator.submit(REPORT_GOAL)
        task_id = task['task']['task_id']

    with App.open(root) as app:
        recovery = app.orchestrator.recover()
        assert task_id in recovery['resumable']
        assert recovery['reconciled'] == []
        assert app.repos.get_task(task_id)['status'] != TaskStatus.NEEDS_RECONCILIATION.value
