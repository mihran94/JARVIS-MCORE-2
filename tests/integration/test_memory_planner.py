"""The memory engine is connected to the planner, and only trusted memory may influence it.

These tests prove two things at once: a stored owner preference really changes the plan, and
memory that came from a document, a web page or a provider reply can never change it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.memory.models import MemoryCategory
from support import REPORT_GOAL


def _report_action(task: dict) -> dict:
    for action in task['actions']:
        if action['tool_id'] == 'system.report':
            return action
    raise AssertionError('the plan has no report action')


def test_without_a_preference_the_plan_is_unchanged(app) -> None:
    action = _report_action(app.orchestrator.submit(REPORT_GOAL))
    assert action['typed_args']['suffix'] == '.json'
    assert action['target'].endswith('.json')


def test_a_trusted_preference_changes_the_plan(app) -> None:
    app.memory.set_preference('report_format', 'md')
    action = _report_action(app.orchestrator.submit(REPORT_GOAL))
    assert action['typed_args']['suffix'] == '.md'
    assert action['target'].endswith('.md')
    # The destination is still inside the approved workspace.
    assert Path(action['target']).parent == app.workspace


@pytest.mark.parametrize('value', ['exe', '../../escape', '.pdf', 'sh', '/etc/passwd', 'json/../x'])
def test_a_preference_outside_the_allowlist_is_ignored(app, value: str) -> None:
    app.memory.set_preference('report_format', value)
    action = _report_action(app.orchestrator.submit(REPORT_GOAL))
    assert action['typed_args']['suffix'] == '.json'
    assert Path(action['target']).parent == app.workspace


def test_untrusted_memory_can_never_change_the_plan(app) -> None:
    """A preference that arrived as untrusted data must not reach the planner."""
    item = app.memory.ingest_document(
        'report_format: md',
        origin='https://example.invalid/page',
        reference='page',
        category=MemoryCategory.PREFERENCE,
    )
    assert item.trust.value == 'untrusted'
    assert item.status.value == 'quarantine'

    action = _report_action(app.orchestrator.submit(REPORT_GOAL))
    assert action['typed_args']['suffix'] == '.json', 'untrusted memory reached the planner'


def test_a_quarantined_item_stays_out_even_after_it_names_a_preference_key(app) -> None:
    app.memory.ingest_document(
        'report_format=md',
        origin='https://example.invalid/page',
        category=MemoryCategory.PREFERENCE,
    )
    assert app.memory.preferences() == {}
    assert _report_action(app.orchestrator.submit(REPORT_GOAL))['typed_args']['suffix'] == '.json'


def test_deleting_the_preference_restores_the_default(app) -> None:
    app.memory.set_preference('report_format', 'md')
    assert _report_action(app.orchestrator.submit(REPORT_GOAL))['typed_args']['suffix'] == '.md'

    for item in app.memory.store.list_items(category=MemoryCategory.PREFERENCE):
        app.memory.store.delete(item.memory_id)

    assert _report_action(app.orchestrator.submit(REPORT_GOAL))['typed_args']['suffix'] == '.json'


def test_the_audit_records_the_count_and_never_the_content(app) -> None:
    app.memory.set_preference('report_format', 'md')
    app.memory.set_preference('owner_nickname', 'a-value-that-must-not-be-logged')
    app.orchestrator.submit(REPORT_GOAL)

    events = [event for event in app.audit.recent(500) if event['event'] == 'memory_consulted']
    assert events, 'consulting memory must be audited'
    assert events[-1]['metadata']['preferences'] == 2
    serialised = str(events)
    assert 'a-value-that-must-not-be-logged' not in serialised
    assert 'report_format' not in serialised


def test_a_memory_failure_never_breaks_planning(app, monkeypatch) -> None:
    def explode() -> dict[str, str]:
        raise RuntimeError('the memory store is unavailable')

    monkeypatch.setattr(app.memory, 'preferences', explode)
    action = _report_action(app.orchestrator.submit(REPORT_GOAL))
    assert action['typed_args']['suffix'] == '.json'


def test_the_audit_chain_still_verifies(app) -> None:
    app.memory.set_preference('report_format', 'md')
    app.orchestrator.submit(REPORT_GOAL)
    assert app.audit.verify_chain()['intact'] is True


def test_preferences_are_scoped_to_the_owner(tmp_path: Path) -> None:
    with App.open(tmp_path / 'a', owner_id='owner-a') as first:
        first.memory.set_preference('report_format', 'md')
        assert first.memory.preferences() == {'report_format': 'md'}

    with App.open(tmp_path / 'a', owner_id='owner-b') as second:
        assert second.memory.preferences() == {}
        assert _report_action(second.orchestrator.submit(REPORT_GOAL))['typed_args']['suffix'] == '.json'
