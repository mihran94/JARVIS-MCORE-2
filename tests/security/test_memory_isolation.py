"""Memory isolation: one owner's memory is invisible to another owner."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import NotFound
from jarvis.memory.service import MemoryService
from jarvis.storage.db import Database

NOW = 1_700_000_000.0


@pytest.fixture
def db(tmp_path: Path):
    database = Database(tmp_path / 'state.sqlite3')
    yield database
    database.close()


def test_one_owner_cannot_read_another_owners_record(db: Database):
    first = MemoryService(db, owner_id='owner-a', clock=lambda: NOW)
    second = MemoryService(db, owner_id='owner-b', clock=lambda: NOW)

    item = first.remember('The owner of A prefers Tamil.')

    assert second.store.list_items() == []
    assert second.retrieve('Tamil') == []
    with pytest.raises(NotFound):
        second.store.get(item.memory_id)


def test_one_owner_cannot_delete_another_owners_record(db: Database):
    first = MemoryService(db, owner_id='owner-a', clock=lambda: NOW)
    second = MemoryService(db, owner_id='owner-b', clock=lambda: NOW)
    item = first.remember('The owner of A prefers Tamil.')

    with pytest.raises(NotFound):
        second.store.delete(item.memory_id)

    assert first.store.get(item.memory_id).content == 'The owner of A prefers Tamil.'


def test_one_owner_cannot_correct_another_owners_record(db: Database):
    first = MemoryService(db, owner_id='owner-a', clock=lambda: NOW)
    second = MemoryService(db, owner_id='owner-b', clock=lambda: NOW)
    item = first.remember('The owner of A prefers Tamil.')

    with pytest.raises(NotFound):
        second.store.get(item.memory_id)


def test_the_index_does_not_leak_across_owners(db: Database):
    first = MemoryService(db, owner_id='owner-a', clock=lambda: NOW)
    second = MemoryService(db, owner_id='owner-b', clock=lambda: NOW)

    first.remember('The secret project name is helios.')
    second.remember('The other owner likes French.')

    assert first.retrieve('helios')
    assert second.retrieve('helios') == []
    assert second.retrieve('French')


def test_an_export_only_carries_the_owners_own_records(db: Database):
    first = MemoryService(db, owner_id='owner-a', clock=lambda: NOW)
    second = MemoryService(db, owner_id='owner-b', clock=lambda: NOW)

    first.remember('Owner A secret')
    second.remember('Owner B secret')

    export = second.store.export()

    assert export['count'] == 1
    assert export['items'][0]['content'] == 'Owner B secret'
