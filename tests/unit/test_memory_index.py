"""The local retrieval index: chunking, scoring and index removal."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.memory.service import MemoryService
from jarvis.memory.text import chunk_text, tokenize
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


def test_tokenize_drops_stop_words_and_single_characters():
    assert tokenize('The invoice total is 42 euro') == ['invoice', 'total', '42', 'euro']
    assert tokenize('') == []


def test_chunking_is_deterministic_and_bounded():
    text = '\n\n'.join(f'Paragraph {index} about the invoice total.' for index in range(40))

    first = chunk_text(text, max_chars=300, overlap=40)
    second = chunk_text(text, max_chars=300, overlap=40)

    assert first == second
    assert first
    assert all(len(chunk) <= 300 for chunk in first)
    assert len(first) > 1


def test_chunking_an_empty_text_returns_nothing():
    assert chunk_text('   ') == []


def test_a_rare_term_ranks_the_matching_chunk_first(service: MemoryService):
    service.remember('The invoice total is 42 euro and the receipt was filed.')
    service.remember('The quarterly revenue forecast was revised upwards.')

    hits = service.index.search('forecast', limit=5)

    assert hits
    assert 'forecast' in hits[0].text
    assert hits[0].score > 0


def test_a_term_that_matches_nothing_returns_no_hits(service: MemoryService):
    service.remember('The invoice total is 42 euro.')

    assert service.index.search('helicopter', limit=5) == []


def test_an_empty_query_returns_no_hits(service: MemoryService):
    service.remember('The invoice total is 42 euro.')

    assert service.index.search('', limit=5) == []
    assert service.index.search('the is a', limit=5) == []


def test_the_score_is_ordered_from_best_to_worst(service: MemoryService):
    service.remember('The invoice total is 42 euro.')
    service.remember('The invoice invoice invoice appears three times here.')

    hits = service.index.search('invoice', limit=5)

    assert len(hits) == 2
    assert hits[0].score >= hits[1].score
    assert 'three times' in hits[0].text


def test_deleting_a_memory_removes_its_index_entries(service: MemoryService):
    item = service.remember('The invoice total is 42 euro.')

    assert service.index.chunk_count(item.memory_id) == 1
    assert service.index.term_count(item.memory_id) > 0

    service.store.delete(item.memory_id)

    assert service.index.chunk_count(item.memory_id) == 0
    assert service.index.term_count(item.memory_id) == 0
    assert service.index.chunk_count() == 0
    assert service.index.term_count() == 0


def test_reindexing_replaces_the_previous_entries(service: MemoryService):
    item = service.remember('The invoice total is 42 euro.')
    before = service.index.term_count(item.memory_id)

    service.index.reindex_document(item.memory_id, 'Completely different wording about gardening.')

    after = service.index.term_count(item.memory_id)
    assert after > 0
    assert after != before
    assert service.index.chunk_count(item.memory_id) == 1
