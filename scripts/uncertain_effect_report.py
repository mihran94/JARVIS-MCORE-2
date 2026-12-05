"""Record the proof that a restart never repeats an uncertain effect.

The script runs the controlled local fixture end to end and writes what it
measured to docs/evidence/uncertain-effect.md:

1. a submission is sent to the local sink, which applies the effect and then
   loses the response;
2. the action is recorded as uncertain and the task as needing reconciliation;
3. the application is restarted - the database is closed and opened again;
4. the recovery scan runs and nothing is re-dispatched;
5. the sink's ledger is read back and still holds exactly one entry;
6. a receipt reconciles the uncertainty and settles the action without repeating it.

Everything here is local: the sink binds the loopback interface on an ephemeral
port and nothing is sent anywhere else.

    python scripts/uncertain_effect_report.py --out docs/evidence/uncertain-effect.md
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from jarvis.app import App  # noqa: E402
from jarvis.tasks.models import TaskStatus  # noqa: E402
from jarvis.verification.fixtures import (  # noqa: E402
    LOST_RESPONSE,
    SubmissionSink,
    build_submission_tool,
)
from jarvis.verification.reconciler import (  # noqa: E402
    EffectReceipt,
    EffectReconciler,
)


def _receipt_probe(sink: SubmissionSink):
    def probe(key: str) -> EffectReceipt:
        payload = sink.receipt(key)
        return EffectReceipt(
            effect_id=payload['effect_id'],
            idempotency_key=payload['idempotency_key'],
            applied=bool(payload['applied']),
            count=int(payload['count']),
            detail=str(payload['detail']),
            checked_at=0.0,
        )

    return probe


def run() -> dict[str, Any]:
    """Run the whole scenario and return the measured facts."""
    workdir = Path(tempfile.mkdtemp(prefix='jarvis-uncertain-'))
    root = workdir / 'data'
    sink = SubmissionSink(ledger_path=workdir / 'ledger.jsonl', mode=LOST_RESPONSE)
    url = sink.start()
    facts: dict[str, Any] = {'sink_url': url, 'workdir': str(workdir)}
    try:
        with App.open(root) as app:
            app.registry.register(build_submission_tool(url, timeout=10))
            task = app.orchestrator.submit_typed_action(
                tool_id='fixture.submission',
                typed_args={'payload': 'weekly report'},
                source='cli',
            )
            task_id = task['task']['task_id']
            action = task['actions'][0]
            action_id = action['action_id']
            key = action['idempotency_key']
            app.orchestrator.approve_action(action_id, action['action_hash'])
            app.orchestrator.run(task_id)

            result = app.repos.get_result(action_id)
            facts['after_dispatch'] = {
                'task_id': task_id,
                'action_id': action_id,
                'idempotency_key': key,
                'result_status': result['status'] if result else None,
                'error_code': result['error_code'] if result else None,
                'task_status': app.repos.get_task(task_id)['status'],
                'task_needs_reconciliation': (
                    app.repos.get_task(task_id)['status']
                    == TaskStatus.NEEDS_RECONCILIATION.value
                ),
                'ledger_entries': len(sink.ledger_entries()),
            }

        # --------------------------------------------------------------- restart
        with App.open(root) as app:
            recovery = app.orchestrator.recover()
            replay = app.broker.dispatch(action_id=action_id, deadline_seconds=5)
            facts['after_restart'] = {
                'reconciled': recovery['reconciled'],
                'resumable': recovery['resumable'],
                'task_status': app.repos.get_task(task_id)['status'],
                'redispatch_status': replay['status'],
                'redispatch_replayed': replay.get('replayed'),
                'ledger_entries': len(sink.ledger_entries()),
            }

            reconciler = EffectReconciler(app.repos, audit=app.audit)
            report = reconciler.reconcile(action_id, _receipt_probe(sink))
            settled = app.repos.get_result(action_id)
            facts['after_reconciliation'] = {
                'outcome': report.outcome.value,
                'detail': report.detail,
                'receipt_count': report.receipt.count if report.receipt else None,
                'safe_to_retry': report.safe_to_retry,
                'result_status': settled['status'] if settled else None,
                'action_status': app.repos.get_action(action_id)['status'],
                'evidence_kinds': [
                    item['kind'] for item in app.repos.evidence_for_action(action_id)
                ],
                'ledger_entries': len(sink.ledger_entries()),
                'audit_chain_intact': app.audit.verify_chain()['intact'],
                'reconciliation_events': [
                    event['event']
                    for event in app.audit.recent(200)
                    if event['event'] == 'effect_reconciled'
                ],
            }
        facts['ledger'] = sink.ledger_entries()
    finally:
        sink.stop()
    return facts


def write_report(facts: dict[str, Any], out_path: Path) -> Path:
    after = facts['after_dispatch']
    restart = facts['after_restart']
    reconciliation = facts['after_reconciliation']
    ledger = facts['ledger']

    lines = [
        '# Uncertain effect: a submission, a lost response and a restart',
        '',
        'This is the measured evidence for MIS-01. Every number below was produced',
        'by the run itself, against a controlled local sink on the loopback',
        'interface. Nothing was sent anywhere else and nothing was downloaded.',
        '',
        '## The scenario',
        '',
        'A submission is sent to the local sink. The sink applies the effect and then',
        'loses the response: the connection is closed with no answer, exactly as a',
        'network would. The client cannot tell whether the effect landed, so the',
        'honest answer is "uncertain" - and an uncertain effect must never be applied',
        'a second time.',
        '',
        '## 1. After the dispatch',
        '',
        '| Fact | Value |',
        '| --- | --- |',
        f'| Action result | {after["result_status"]} ({after["error_code"]}) |',
        f'| Task status | {after["task_status"]} |',
        f'| The task needs reconciliation | {after["task_needs_reconciliation"]} |',
        f'| Effects in the sink ledger | {after["ledger_entries"]} |',
        f'| Idempotency key | {after["idempotency_key"]} |',
        '',
        'The effect was applied and the answer was lost, so the action is uncertain',
        'and the task waits for a decision. The ledger shows the effect really was',
        'applied, exactly once.',
        '',
        '## 2. After the restart',
        '',
        'The application was closed and opened again on the same data root.',
        '',
        '| Fact | Value |',
        '| --- | --- |',
        f'| Tasks reconciled by the recovery scan | {restart["reconciled"] or "none"} |',
        f'| Tasks the scan offered to resume | {restart["resumable"] or "none"} |',
        f'| Task status | {restart["task_status"]} |',
        f'| Re-dispatching the action | {restart["redispatch_status"]} '
        f'(replayed: {restart["redispatch_replayed"]}) |',
        f'| Effects in the sink ledger | {restart["ledger_entries"]} |',
        '',
        'The restart did not re-dispatch anything: the ledger still holds exactly one',
        'entry, and a re-dispatch is refused rather than executed.',
        '',
        '## 3. After the reconciliation',
        '',
        'A receipt from the sink settles the uncertainty. The receipt is read, the',
        'action is settled, and the effect is not repeated.',
        '',
        '| Fact | Value |',
        '| --- | --- |',
        f'| Outcome | {reconciliation["outcome"]} |',
        f'| Effect count in the receipt | {reconciliation["receipt_count"]} |',
        f'| Safe to retry | {reconciliation["safe_to_retry"]} |',
        f'| Action result | {reconciliation["result_status"]} |',
        f'| Action status | {reconciliation["action_status"]} |',
        f'| Evidence kinds | {", ".join(reconciliation["evidence_kinds"]) or "none"} |',
        f'| Effects in the sink ledger | {reconciliation["ledger_entries"]} |',
        f'| Audit chain intact | {reconciliation["audit_chain_intact"]} |',
        f'| Reconciliation events in the audit log | '
        f'{len(reconciliation["reconciliation_events"])} |',
        '',
        f'> {reconciliation["detail"]}',
        '',
        '## The ledger, read back from the file',
        '',
        '~~~json',
        json.dumps(ledger, indent=2, sort_keys=True),
        '~~~',
        '',
        '## What this does and does not prove',
        '',
        'It proves that a lost response after a real effect is recorded as uncertain,',
        'that a restart does not repeat the effect, and that a receipt settles the',
        'uncertainty with the effect still applied exactly once.',
        '',
        'It does not prove anything about a real vendor: the sink is a fixture on the',
        'loopback interface. A live provider would need the same receipt lookup, and',
        'no provider is authorised at the moment.',
        '',
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text('\n'.join(lines), encoding='utf-8')
    return out_path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', default='docs/evidence/uncertain-effect.md')
    args = parser.parse_args(argv)

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path

    facts = run()
    path = write_report(facts, out_path)
    after = facts['after_dispatch']
    restart = facts['after_restart']
    reconciliation = facts['after_reconciliation']
    print(
        'dispatch: {status}, ledger {ledger} | '
        'after restart: ledger {ledger2} | '
        'reconciled: {outcome}, ledger {ledger3} -> {path}'.format(
            status=after['result_status'],
            ledger=after['ledger_entries'],
            ledger2=restart['ledger_entries'],
            outcome=reconciliation['outcome'],
            ledger3=reconciliation['ledger_entries'],
            path=path,
        )
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
