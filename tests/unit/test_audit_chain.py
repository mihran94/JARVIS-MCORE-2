"""The audit hash chain detects edits, deletions and reordering."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.audit.log import AuditLog
from jarvis.storage.db import Database
from jarvis.storage.migrations import apply


@pytest.fixture
def audit(tmp_path: Path):
    db = Database(tmp_path / 'state.sqlite3')
    apply(db.conn)
    try:
        yield AuditLog(db)
    finally:
        db.close()


def test_empty_chain_is_intact(audit):
    assert audit.verify_chain() == {'intact': True, 'broken_at': None, 'checked': 0}


def test_appended_entries_form_an_intact_chain(audit):
    for index in range(5):
        audit.append(event=f'event-{index}', actor='tester', metadata={'i': index})
    report = audit.verify_chain()
    assert report['intact'] is True
    assert report['checked'] == 5
    assert audit.count() == 5


def test_sequence_numbers_are_dense_and_ordered(audit):
    for index in range(4):
        audit.append(event=f'e{index}')
    seqs = [entry['seq'] for entry in audit.recent(10)]
    assert seqs == [1, 2, 3, 4]


def test_editing_a_row_breaks_the_chain(audit):
    for index in range(4):
        audit.append(event=f'event-{index}', reason=f'r{index}')
    with audit.db.tx() as cur:
        cur.execute("UPDATE audit_events SET reason = 'forged' WHERE seq = 2")
    report = audit.verify_chain()
    assert report['intact'] is False
    assert report['broken_at'] == 2


def test_deleting_a_row_breaks_the_chain(audit):
    for index in range(4):
        audit.append(event=f'event-{index}')
    with audit.db.tx() as cur:
        cur.execute('DELETE FROM audit_events WHERE seq = 3')
    assert audit.verify_chain()['intact'] is False


def test_metadata_is_redacted_before_storage(audit):
    audit.append(event='login', metadata={'password': 'hunter2', 'note': 'ok'})
    stored = audit.recent(1)[0]
    assert stored['metadata']['password'] == '[redacted]'
    assert stored['metadata']['note'] == 'ok'


def test_append_can_join_an_existing_transaction(audit):
    with audit.db.tx() as cur:
        audit.append(event='inside', cur=cur)
        audit.append(event='also-inside', cur=cur)
    assert audit.count() == 2
    assert audit.verify_chain()['intact'] is True


def test_rollback_discards_appended_entries(audit):
    audit.append(event='kept')
    with pytest.raises(RuntimeError), audit.db.tx() as cur:
        audit.append(event='discarded', cur=cur)
        raise RuntimeError('boom')
    assert audit.count() == 1
    assert audit.recent(10)[0]['event'] == 'kept'
    assert audit.verify_chain()['intact'] is True


def test_for_task_filters_by_task(audit):
    audit.append(event='a', task_id='tsk_1')
    audit.append(event='b', task_id='tsk_2')
    audit.append(event='c', task_id='tsk_1')
    assert [entry['event'] for entry in audit.for_task('tsk_1')] == ['a', 'c']
