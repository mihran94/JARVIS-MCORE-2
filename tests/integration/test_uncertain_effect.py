"""MIS-01: an uncertain effect is reconciled, and a restart never repeats it.

The hard case is a submission whose response was lost. The effect may already have
been applied, the client cannot tell, and the honest answer is "uncertain" - and an
uncertain effect must never be applied a second time.

These tests use a controlled local fixture: a submission sink on the loopback
interface that applies the effect and then loses the response, exactly as a network
would. The sink keeps a ledger, so the number of applied effects is a fact and not
an assertion.

Three things are proved:

* the action is recorded as uncertain and the task as needing reconciliation;
* a restart - including a restart while the submission is still in flight - does
  not apply the effect again, and the ledger still holds exactly one entry;
* a receipt turns the uncertainty into an answer: the effect landed exactly once,
  the receipt is written as evidence, and the action is settled without being
  repeated.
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
from jarvis.core.errors import InvalidState, NotFound
from jarvis.tasks.models import TaskStatus
from jarvis.verification.fixtures import (
    HANG,
    LOST_RESPONSE,
    SubmissionSink,
    build_submission_tool,
)
from jarvis.verification.reconciler import (
    EffectReceipt,
    EffectReconciler,
    ReconciliationOutcome,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

#: The payload of the submission. The destination key is the action's own
#: idempotency key, which the broker hands to the tool.
PAYLOAD = 'weekly report'

CHILD = """
import sys
from pathlib import Path

from jarvis.app import App
from jarvis.verification.fixtures import build_submission_tool

root = Path(sys.argv[1])
base_url = sys.argv[2]
with App.open(root) as app:
    app.registry.register(build_submission_tool(base_url, timeout=120))
    task = app.orchestrator.submit_typed_action(
        tool_id='fixture.submission',
        typed_args={'payload': 'weekly report'},
        source='cli',
    )
    action = task['actions'][0]
    app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    Path(root, 'task_id.txt').write_text(task['task']['task_id'], encoding='utf-8')
    Path(root, 'action_id.txt').write_text(action['action_id'], encoding='utf-8')
    Path(root, 'key.txt').write_text(action['idempotency_key'], encoding='utf-8')
    app.orchestrator.run(task['task']['task_id'])
"""


def _wait_for(predicate, *, timeout: float = 60.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError('the expected state never appeared')


def _receipt_probe(sink: SubmissionSink):
    """A probe that asks the sink whether the effect landed."""

    def probe(key: str) -> EffectReceipt:
        payload = sink.receipt(key)
        return EffectReceipt(
            effect_id=payload['effect_id'],
            idempotency_key=payload['idempotency_key'],
            applied=bool(payload['applied']),
            count=int(payload['count']),
            detail=str(payload['detail']),
            checked_at=time.time(),
        )

    return probe


def test_a_lost_response_is_uncertain_and_a_restart_does_not_repeat_the_effect(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    sink = SubmissionSink(ledger_path=tmp_path / 'ledger.jsonl', mode=LOST_RESPONSE)
    url = sink.start()
    try:
        with App.open(root) as app:
            app.registry.register(build_submission_tool(url, timeout=10))
            task = app.orchestrator.submit_typed_action(
                tool_id='fixture.submission',
                typed_args={'payload': PAYLOAD},
                source='cli',
            )
            task_id = task['task']['task_id']
            action = task['actions'][0]
            action_id = action['action_id']
            key = action['idempotency_key']
            app.orchestrator.approve_action(action_id, action['action_hash'])

            app.orchestrator.run(task_id)

            # The effect was applied and the answer was lost.
            stored = app.repos.get_result(action_id)
            assert stored is not None
            assert stored['status'] == 'uncertain'
            assert stored['error_code'] == 'uncertain_effect'
            assert app.repos.get_task(task_id)['status'] == TaskStatus.NEEDS_RECONCILIATION.value

            # The effect really was applied, exactly once.
            entries = sink.ledger_entries()
            assert len(entries) == 1
            assert entries[0]['idempotency_key'] == key

        # ---------------------------------------------------------------- restart
        with App.open(root) as app:
            recovery = app.orchestrator.recover()
            assert task_id not in recovery['reconciled']
            assert task_id not in recovery['resumable']
            assert app.repos.get_task(task_id)['status'] == TaskStatus.NEEDS_RECONCILIATION.value

            # Nothing was re-dispatched, so the effect is still there once only.
            assert len(sink.ledger_entries()) == 1

            # The task cannot simply be run again.
            with pytest.raises(InvalidState):
                app.orchestrator.run(task_id)

            # Dispatching the action again does not execute it either.
            replay = app.broker.dispatch(action_id=action_id, deadline_seconds=5)
            assert replay['status'] == 'uncertain'
            assert replay['replayed'] is True
            assert len(sink.ledger_entries()) == 1

            # A receipt settles it without repeating it.
            reconciler = EffectReconciler(app.repos, audit=app.audit)
            report = reconciler.reconcile(action_id, _receipt_probe(sink))
            assert report.outcome is ReconciliationOutcome.ALREADY_APPLIED
            assert report.receipt is not None
            assert report.receipt.count == 1
            assert report.safe_to_retry is False

            settled = app.repos.get_result(action_id)
            assert settled is not None
            assert settled['status'] == 'succeeded'
            assert app.repos.get_action(action_id)['status'] == 'succeeded'

            # The receipt is on the record as evidence.
            evidence = app.repos.evidence_for_action(action_id)
            assert any(item['kind'] == 'reconciliation' for item in evidence)

            # And the effect still happened exactly once.
            assert len(sink.ledger_entries()) == 1

            # The trail says what was found and is intact.
            events = {event['event'] for event in app.audit.recent(200)}
            assert 'effect_reconciled' in events
            assert app.audit.verify_chain()['intact'] is True
    finally:
        sink.stop()


@pytest.mark.skipif(os.name == 'nt', reason='POSIX signal semantics')
def test_a_restart_while_the_submission_is_in_flight_does_not_duplicate_it(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    ledger = tmp_path / 'ledger.jsonl'
    sink = SubmissionSink(ledger_path=ledger, mode=HANG)
    url = sink.start()
    script = tmp_path / 'child.py'
    script.write_text(CHILD, encoding='utf-8')
    try:
        env = dict(os.environ)
        env['PYTHONPATH'] = str(PROJECT_ROOT / 'src')
        child = subprocess.Popen(  # noqa: S603 - a fixed argv, no shell
            [sys.executable, str(script), str(root), url],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        try:
            # The sink applied the effect and the child is still waiting for the
            # answer that will never come.
            _wait_for(lambda: ledger.is_file() and len(sink.ledger_entries()) == 1)
            os.killpg(os.getpgid(child.pid), signal.SIGKILL)
            child.wait(timeout=30)
        finally:
            if child.poll() is None:  # pragma: no cover - defensive
                os.killpg(os.getpgid(child.pid), signal.SIGKILL)
                child.wait(timeout=30)

        assert child.returncode != 0, 'the child was expected to die'
        assert len(sink.ledger_entries()) == 1, 'the effect was applied before the crash'
        task_id = (root / 'task_id.txt').read_text(encoding='utf-8').strip()
        action_id = (root / 'action_id.txt').read_text(encoding='utf-8').strip()

        with App.open(root) as app:
            # The claim survived the crash, and no result was invented.
            assert app.repos.get_action(action_id)['status'] == 'running'
            assert app.repos.get_result(action_id) is None

            recovery = app.orchestrator.recover()
            assert task_id in recovery['reconciled']
            assert app.repos.get_task(task_id)['status'] == TaskStatus.NEEDS_RECONCILIATION.value

            # Re-dispatching the claimed action is refused and recorded as uncertain.
            replay = app.broker.dispatch(action_id=action_id, deadline_seconds=5)
            assert replay['status'] == 'uncertain'
            assert replay['error_code'] == 'already_claimed'

            # The effect was not applied a second time.
            assert len(sink.ledger_entries()) == 1

            # And the receipt says it landed exactly once.
            reconciler = EffectReconciler(app.repos, audit=app.audit)
            report = reconciler.reconcile(action_id, _receipt_probe(sink))
            assert report.outcome is ReconciliationOutcome.ALREADY_APPLIED
            assert report.receipt is not None and report.receipt.count == 1
            assert len(sink.ledger_entries()) == 1
            assert app.audit.verify_chain()['intact'] is True
    finally:
        sink.stop()


def test_the_reconciler_refuses_to_settle_an_action_that_is_not_uncertain(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        from support import REPORT_GOAL, approve_all

        task = app.orchestrator.submit(REPORT_GOAL)
        task = approve_all(app.orchestrator, task)
        app.orchestrator.run(task['task']['task_id'])
        action = app.orchestrator.get_task(task['task']['task_id'])['actions'][0]
        stored = app.repos.get_result(action['action_id'])
        assert stored is not None
        assert stored['status'] != 'uncertain'

        reconciler = EffectReconciler(app.repos, audit=app.audit)
        with pytest.raises(InvalidState):
            reconciler.reconcile(action['action_id'], lambda key: EffectReceipt(
                effect_id='r',
                idempotency_key=key,
                applied=True,
                count=1,
                detail='never used',
                checked_at=0.0,
            ))


def test_the_reconciler_refuses_an_action_with_no_recorded_result(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        from support import REPORT_GOAL

        task = app.orchestrator.submit(REPORT_GOAL)
        action = app.orchestrator.get_task(task['task']['task_id'])['actions'][0]
        reconciler = EffectReconciler(app.repos, audit=app.audit)
        with pytest.raises(NotFound):
            reconciler.reconcile(action['action_id'], lambda key: EffectReceipt(
                effect_id='r',
                idempotency_key=key,
                applied=True,
                count=1,
                detail='never used',
                checked_at=0.0,
            ))


def test_the_reconciler_reports_a_duplicate_instead_of_hiding_it(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    sink = SubmissionSink(ledger_path=tmp_path / 'ledger.jsonl', mode=LOST_RESPONSE)
    url = sink.start()
    try:
        with App.open(root) as app:
            app.registry.register(build_submission_tool(url, timeout=10))
            task = app.orchestrator.submit_typed_action(
                tool_id='fixture.submission',
                typed_args={'payload': PAYLOAD},
                source='cli',
            )
            action = task['actions'][0]
            action_id = action['action_id']
            app.orchestrator.approve_action(action_id, action['action_hash'])
            app.orchestrator.run(task['task']['task_id'])

            reconciler = EffectReconciler(app.repos, audit=app.audit)
            report = reconciler.reconcile(
                action_id,
                lambda key: EffectReceipt(
                    effect_id='receipt-duplicate',
                    idempotency_key=key,
                    applied=True,
                    count=2,
                    detail='the effect is present twice',
                    checked_at=time.time(),
                ),
            )
            assert report.outcome is ReconciliationOutcome.DUPLICATED
            assert report.safe_to_retry is False
            stored = app.repos.get_result(action_id)
            assert stored is not None
            assert stored['status'] == 'failed'
            assert stored['error_code'] == 'duplicated_effect'
    finally:
        sink.stop()
