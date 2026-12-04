"""Schema migrations: idempotent, atomic, and refusing to touch an unknown database."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.storage.db import Database
from jarvis.storage.migrations import LATEST_VERSION, apply, current_version


def test_fresh_database_applies_every_migration(tmp_path: Path):
    db = Database(tmp_path / 'state.sqlite3')
    try:
        assert apply(db.conn) == [1]
        assert current_version(db.conn) == LATEST_VERSION
    finally:
        db.close()


def test_reopening_applies_nothing(tmp_path: Path):
    path = tmp_path / 'state.sqlite3'
    db = Database(path)
    apply(db.conn)
    db.close()

    again = Database(path)
    try:
        assert apply(again.conn) == []
        assert current_version(again.conn) == LATEST_VERSION
    finally:
        again.close()


def test_expected_tables_exist(tmp_path: Path):
    db = Database(tmp_path / 'state.sqlite3')
    try:
        apply(db.conn)
        tables = {row[0] for row in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        db.close()
    assert {
        'schema_migrations',
        'control',
        'tasks',
        'actions',
        'approvals',
        'execution_results',
        'evidence',
        'audit_events',
        'sessions',
        'bootstrap_tokens',
    } <= tables


def test_pragmas_are_configured(tmp_path: Path):
    db = Database(tmp_path / 'state.sqlite3')
    try:
        apply(db.conn)
        assert db.conn.execute('PRAGMA journal_mode').fetchone()[0].lower() == 'wal'
        assert db.conn.execute('PRAGMA foreign_keys').fetchone()[0] == 1
    finally:
        db.close()


def test_control_row_is_seeded(tmp_path: Path):
    db = Database(tmp_path / 'state.sqlite3')
    try:
        apply(db.conn)
        row = db.conn.execute('SELECT stopped FROM control WHERE id = 1').fetchone()
    finally:
        db.close()
    assert row is not None
    assert row[0] == 0


def test_status_column_rejects_an_unknown_value(tmp_path: Path):
    db = Database(tmp_path / 'state.sqlite3')
    try:
        apply(db.conn)
        with pytest.raises(sqlite3.IntegrityError):
            db.conn.execute(
                'INSERT INTO tasks (task_id, owner_id, locale, goal, source, status, limits, created_at, updated_at) '
                "VALUES ('t','o','en','g','cli','NOT_A_STATE','{}',1,1)"
            )
    finally:
        db.close()


def test_legacy_phase0a_database_is_refused_not_migrated(tmp_path: Path):
    """A Phase 0A database must never be silently upgraded or overwritten."""
    db = Database(tmp_path / 'state.sqlite3')
    try:
        db.conn.executescript(
            """
            CREATE TABLE control (id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL);
            INSERT INTO control VALUES(1,0);
            CREATE TABLE tasks (id TEXT PRIMARY KEY, proposal TEXT NOT NULL, plan_hash TEXT NOT NULL,
                                state TEXT NOT NULL, approved_until REAL, result TEXT, created REAL NOT NULL);
            CREATE TABLE audit (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL,
                                task_id TEXT, event TEXT NOT NULL);
            """
        )
        with pytest.raises(Refused) as excinfo:
            apply(db.conn)
        assert 'Phase 0A' in str(excinfo.value)
        # The legacy data is untouched.
        assert db.conn.execute('SELECT COUNT(*) FROM tasks').fetchone()[0] == 0
        assert db.conn.execute("SELECT name FROM sqlite_master WHERE name='schema_migrations'").fetchone() is None
    finally:
        db.close()


def test_database_path_must_be_a_regular_file(tmp_path: Path):
    from jarvis.core.errors import UnsafePath

    directory = tmp_path / 'not-a-file'
    directory.mkdir()
    with pytest.raises(UnsafePath):
        Database(directory)
