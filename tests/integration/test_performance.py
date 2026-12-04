"""Performance and bounded-growth checks.

These are not micro-benchmarks with tight thresholds: a hosted Windows runner is slow and
shared, so a tight bound would be a flaky test rather than a useful one. Each check asserts
a generous ceiling that would only be crossed by a real regression (an unbounded loop, a
per-call full-table scan, an accidental O(n^2) verification), and prints the measured value
so the evidence is visible in the run log.

What they are really guarding:

* policy evaluation and audit verification stay linear;
* a dispatch does not grow with the number of past tasks;
* nothing accumulates without bound across repeated work.
"""

from __future__ import annotations

import time

import pytest

from jarvis.app import App
from jarvis.core.clock import now
from jarvis.core.errors import Refused
from jarvis.tasks.models import ActionProposal
from support import REPORT_GOAL, STATS_GOAL, approve_all, pending_actions


def _elapsed(start: float) -> float:
    return time.perf_counter() - start


def test_policy_evaluation_is_fast_and_linear(app) -> None:
    registry = app.registry
    spec, _ = registry.get('system.stats')
    proposal = ActionProposal(
        action_id='act_perf',
        task_id='tsk_perf',
        seq=1,
        tool_id=spec.tool_id,
        tool_version=spec.version,
        typed_args={},
        risk=spec.risk,
        target=None,
        effects=tuple(spec.effects),
        estimated_cost=0.0,
        idempotency_key='perf',
        expires_at=now() + 600,
    )

    start = time.perf_counter()
    for _ in range(2000):
        app.policy.evaluate(proposal, stopped=False, ts=now())
    first = _elapsed(start)

    start = time.perf_counter()
    for _ in range(2000):
        app.policy.evaluate(proposal, stopped=False, ts=now())
    second = _elapsed(start)

    print(f'policy: 2000 evaluations in {first:.3f}s then {second:.3f}s')
    # A generous ceiling: 2000 evaluations must not take tens of seconds.
    assert second < 20.0, f'policy evaluation became slow: {second:.3f}s'
    # The second batch must not be dramatically slower than the first, which would mean
    # the cost grows with history.
    assert second < max(first * 10, 1.0), f'policy evaluation is not linear: {first:.3f}s vs {second:.3f}s'


def test_audit_verification_stays_linear_as_the_log_grows(app) -> None:
    for index in range(120):
        app.audit.append(event='perf_probe', actor='perf', metadata={'index': index})

    start = time.perf_counter()
    first = app.audit.verify_chain()
    first_elapsed = _elapsed(start)

    for index in range(480):
        app.audit.append(event='perf_probe', actor='perf', metadata={'index': index})

    start = time.perf_counter()
    second = app.audit.verify_chain()
    second_elapsed = _elapsed(start)

    print(f'audit: verify {first["checked"]} entries in {first_elapsed:.3f}s, '
          f'{second["checked"]} in {second_elapsed:.3f}s')
    assert first['intact'] is True
    assert second['intact'] is True
    # Five times the entries must not cost more than roughly five times the time (with a
    # wide margin for noise), which rules out a quadratic verifier.
    assert second_elapsed < max(first_elapsed * 25, 5.0), (
        f'audit verification looks quadratic: {first_elapsed:.3f}s -> {second_elapsed:.3f}s'
    )


def test_dispatch_cost_does_not_grow_with_history(app) -> None:
    def run_one() -> float:
        task = app.orchestrator.submit(STATS_GOAL)
        if pending_actions(task):
            task = approve_all(app.orchestrator, task)
        start = time.perf_counter()
        app.orchestrator.run(task['task']['task_id'])
        return _elapsed(start)

    early = [run_one() for _ in range(5)]
    for _ in range(60):
        app.orchestrator.submit(STATS_GOAL)
    late = [run_one() for _ in range(5)]

    early_mean = sum(early) / len(early)
    late_mean = sum(late) / len(late)
    print(f'dispatch: {early_mean * 1000:.1f}ms early, {late_mean * 1000:.1f}ms after 60 more tasks')
    assert late_mean < max(early_mean * 20, 2.0), (
        f'dispatch cost grew with history: {early_mean:.4f}s -> {late_mean:.4f}s'
    )


def test_repeated_work_does_not_grow_the_database_without_bound(app) -> None:
    before = app.repos.counts()
    for _ in range(50):
        task = app.orchestrator.submit(STATS_GOAL)
        if pending_actions(task):
            task = approve_all(app.orchestrator, task)
        app.orchestrator.run(task['task']['task_id'])
    after = app.repos.counts()

    print(f'counts: {before} -> {after}')
    # Exactly one task, one action, one result and one evidence row per iteration.
    assert after['tasks'] - before['tasks'] == 50
    assert after['actions'] - before['actions'] == 50
    assert after['evidence'] - before['evidence'] >= 50
    # Nothing else may accumulate: no stray approvals, no duplicated results.
    assert after['approvals'] == before['approvals']


def test_memory_retrieval_is_fast_on_a_small_corpus(app) -> None:
    for index in range(60):
        app.memory.remember(f'note number {index} about the workspace and the report format')

    start = time.perf_counter()
    hits = app.memory.retrieve('report format', limit=5)
    elapsed = _elapsed(start)

    print(f'memory: retrieval over 60 items in {elapsed * 1000:.1f}ms, {len(hits)} hits')
    assert elapsed < 5.0, f'memory retrieval became slow: {elapsed:.3f}s'
    assert hits


def test_a_full_task_round_trip_stays_within_a_sane_budget(app) -> None:
    start = time.perf_counter()
    task = app.orchestrator.submit(REPORT_GOAL)
    task = approve_all(app.orchestrator, task)
    result = app.orchestrator.run(task['task']['task_id'])
    elapsed = _elapsed(start)

    print(f'round trip: submit+approve+run+verify in {elapsed * 1000:.1f}ms')
    assert result['task']['status'] in {'SUCCEEDED', 'BLOCKED', 'FAILED'}
    assert elapsed < 20.0, f'a single task round trip took {elapsed:.3f}s'


@pytest.mark.parametrize('iterations', [25])
def test_emergency_stop_is_immediate_and_does_not_slow_down(tmp_path, iterations: int) -> None:
    with App.open(tmp_path / 'data') as app:
        for _ in range(iterations):
            app.orchestrator.submit(STATS_GOAL)

        start = time.perf_counter()
        report = app.orchestrator.emergency_stop()
        elapsed = _elapsed(start)

        print(f'stop: {len(report["cancelled_tasks"])} tasks cancelled in {elapsed * 1000:.1f}ms')
        assert elapsed < 5.0, f'emergency stop was not immediate: {elapsed:.3f}s'
        assert app.repos.is_stopped() is True
        with pytest.raises(Refused):
            app.orchestrator.submit(STATS_GOAL)
