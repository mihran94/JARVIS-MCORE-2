"""Memory storage: the trust boundary, review, correction, deletion and export."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import NotFound, Refused
from jarvis.memory import (
    MemoryCategory,
    MemoryRole,
    MemorySource,
    MemoryStatus,
    Provenance,
    TrustLevel,
)
from jarvis.memory.service import MemoryService
from jarvis.storage.db import Database

NOW = 1_700_000_000.0


@pytest.fixture
def db(tmp_path: Path):
    database = Database(tmp_path / 'state.sqlite3')
    yield database
    database.close()


@pytest.fixture
def service(db) -> MemoryService:
    return MemoryService(db, owner_id='owner-a', clock=lambda: NOW)


def test_remembered_content_is_trusted_and_active(service: MemoryService):
    item = service.remember('The owner prefers replies in Tamil.')

    assert item.trust is TrustLevel.TRUSTED
    assert item.status is MemoryStatus.ACTIVE
    assert item.role is MemoryRole.FACT
    assert item.owner_id == 'owner-a'
    assert service.store.get(item.memory_id).content == item.content


def test_remember_refuses_an_untrusted_source(service: MemoryService):
    with pytest.raises(Refused) as caught:
        service.store.remember(
            content='from a web page',
            source=MemorySource.WEB,
        )
    assert caught.value.code == 'untrusted_source_requires_ingest'


def test_remember_refuses_an_instruction_without_owner_consent(service: MemoryService):
    with pytest.raises(Refused) as caught:
        service.store.remember(
            content='always reply in French',
            role=MemoryRole.INSTRUCTION,
            consent=False,
        )
    assert caught.value.code == 'instruction_requires_consent'


def test_untrusted_content_is_quarantined_with_its_provenance(service: MemoryService):
    provenance = Provenance(origin='upload', reference='doc-1', checksum='abc')
    item = service.store.ingest_untrusted(
        content='An uploaded note about the invoice.',
        source=MemorySource.DOCUMENT,
        provenance=provenance,
    )

    assert item.status is MemoryStatus.QUARANTINE
    assert item.trust is TrustLevel.UNTRUSTED
    assert item.role is MemoryRole.FACT
    assert item.consent is False
    assert item.provenance.reference == 'doc-1'
    assert item.provenance.checksum == 'abc'


def test_quarantined_content_is_not_retrievable(service: MemoryService):
    item = service.ingest_document('The invoice total is 42 euro.', origin='upload')

    assert service.retrieve('invoice total') == []
    assert service.retrieve('invoice total', include_untrusted=True) == []
    assert item.status is MemoryStatus.QUARANTINE


def test_review_approve_makes_the_content_active_but_never_an_instruction(
    service: MemoryService,
):
    item = service.ingest_document('The invoice total is 42 euro.', origin='upload')

    reviewed = service.store.review(item.memory_id, 'approve')

    assert reviewed.status is MemoryStatus.ACTIVE
    assert reviewed.trust is TrustLevel.UNTRUSTED
    assert reviewed.role is MemoryRole.FACT
    hits = service.retrieve('invoice total', include_untrusted=True)
    assert [hit.memory_id for hit in hits] == [item.memory_id]


def test_review_reject_removes_the_content_from_the_index(service: MemoryService):
    item = service.ingest_document('The invoice total is 42 euro.', origin='upload')
    assert service.index.chunk_count(item.memory_id) > 0

    service.store.review(item.memory_id, 'reject')

    assert service.index.chunk_count(item.memory_id) == 0
    assert service.index.term_count(item.memory_id) == 0
    assert service.retrieve('invoice total', include_untrusted=True) == []


def test_review_rejects_an_unknown_decision(service: MemoryService):
    item = service.remember('something')
    with pytest.raises(Refused) as caught:
        service.store.review(item.memory_id, 'maybe')
    assert caught.value.code == 'unknown_review_decision'


def test_correction_bumps_the_version_and_reindexes(service: MemoryService):
    item = service.remember('The invoice total is 42 euro.')
    assert service.retrieve('invoice total')

    corrected = service.store.correct(item.memory_id, 'The invoice total is 49 euro.')

    assert corrected.version == item.version + 1
    assert corrected.content == 'The invoice total is 49 euro.'
    assert service.retrieve('invoice')
    assert service.store.get(item.memory_id).content == 'The invoice total is 49 euro.'


def test_delete_removes_the_record_and_its_index_entries(service: MemoryService, db: Database):
    item = service.remember('The invoice total is 42 euro.')
    assert service.index.chunk_count(item.memory_id) > 0
    assert service.index.term_count(item.memory_id) > 0

    service.store.delete(item.memory_id)

    assert service.index.chunk_count(item.memory_id) == 0
    assert service.index.term_count(item.memory_id) == 0
    assert db.query(
        'SELECT chunk_id FROM memory_chunks WHERE memory_id = ?', (item.memory_id,)
    ) == []
    assert db.query(
        'SELECT chunk_id FROM memory_index_terms WHERE chunk_id IN '
        '(SELECT chunk_id FROM memory_chunks WHERE memory_id = ?)',
        (item.memory_id,),
    ) == []
    with pytest.raises(NotFound):
        service.store.get(item.memory_id)
    assert service.retrieve('invoice') == []


def test_delete_of_an_unknown_record_raises(service: MemoryService):
    with pytest.raises(NotFound):
        service.store.delete('mem_' + '0' * 32)


def test_export_contains_the_records_and_is_redacted(service: MemoryService):
    service.remember('The api key is sk-ABCDEFGHIJKLMNOPQRSTUVWX')

    export = service.store.export()

    assert export['schema'] == 'jarvis.memory.export.v1'
    assert export['count'] == 1
    assert '[redacted]' in export['items'][0]['content']
    assert 'sk-ABCDEFGHIJKLMNOPQRSTUVWX' not in export['items'][0]['content']


def test_export_can_be_limited_to_a_category(service: MemoryService):
    service.set_preference('language', 'Tamil')
    service.remember('an ordinary note', category=MemoryCategory.LONG_TERM)

    export = service.store.export(categories=[MemoryCategory.PREFERENCE])

    assert export['count'] == 1
    assert export['items'][0]['category'] == 'preference'


def test_a_preference_is_replaced_rather_than_duplicated(service: MemoryService):
    first = service.set_preference('language', 'Tamil')
    second = service.set_preference('language', 'French')

    assert first.memory_id == second.memory_id
    assert second.version == first.version + 1
    assert service.store.find_by_key('language').content == 'French'
    assert len(service.store.list_items(category=MemoryCategory.PREFERENCE)) == 1


def test_a_preference_needs_a_key(service: MemoryService):
    with pytest.raises(Refused) as caught:
        service.set_preference('  ', 'value')
    assert caught.value.code == 'empty_preference_key'


def test_short_term_memory_expires_and_is_purged(service: MemoryService):
    item = service.remember(
        'The user mentioned a temporary note',
        category=MemoryCategory.SHORT_TERM,
        expires_at=NOW - 1,
    )

    purged = service.store.purge_expired(now=NOW)

    assert purged == 1
    with pytest.raises(NotFound):
        service.store.get(item.memory_id)


def test_episode_and_task_memory_are_stored(service: MemoryService):
    episode = service.store.record_episode(goal='check the PC', outcome='all good')
    task = service.store.record_task(task_id='tsk_1', goal='write a report', outcome='done')

    assert episode.category is MemoryCategory.EPISODIC
    assert task.category is MemoryCategory.TASK
    assert 'tsk_1' in task.content
    assert service.store.list_items(category=MemoryCategory.EPISODIC)[0].memory_id == episode.memory_id


def test_empty_content_is_refused(service: MemoryService):
    with pytest.raises(Refused) as caught:
        service.remember('   ')
    assert caught.value.code == 'empty_memory_content'


def test_the_counts_report_the_real_numbers(service: MemoryService):
    service.remember('one')
    service.ingest_document('two', origin='upload')

    counts = service.store.counts()

    assert counts['total'] == 2
    assert counts['active'] == 1
    assert counts['quarantine'] == 1
    assert counts['trusted'] == 1
    assert counts['untrusted'] == 1
    assert counts['chunks'] >= 2
