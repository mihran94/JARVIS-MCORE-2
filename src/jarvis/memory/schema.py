"""Phase 4 memory tables.

The core migration file is owned by another phase and may not be edited, so the
memory subsystem owns its own tables here. Every table name is prefixed with
memory_ and the apply function is idempotent: calling it twice is safe, and calling it
on a database that already has the tables changes nothing.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'memory_core',
        [
            """
            CREATE TABLE IF NOT EXISTS memory_items (
              memory_id      TEXT PRIMARY KEY,
              owner_id       TEXT NOT NULL DEFAULT 'local-owner',
              category       TEXT NOT NULL,
              role           TEXT NOT NULL CHECK (role IN ('fact', 'instruction')),
              status         TEXT NOT NULL CHECK (status IN ('active', 'quarantine', 'rejected', 'deleted')),
              trust          TEXT NOT NULL CHECK (trust IN ('trusted', 'untrusted')),
              source         TEXT NOT NULL,
              content        TEXT NOT NULL,
              key            TEXT,
              provenance     TEXT NOT NULL DEFAULT '{}',
              confidence     REAL NOT NULL DEFAULT 1.0,
              consent        INTEGER NOT NULL DEFAULT 1,
              tags           TEXT NOT NULL DEFAULT '[]',
              injection_flags TEXT NOT NULL DEFAULT '[]',
              created_at     REAL NOT NULL,
              updated_at     REAL NOT NULL,
              expires_at     REAL,
              version        INTEGER NOT NULL DEFAULT 1
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_memory_items_category ON memory_items(category, status)',
            'CREATE INDEX IF NOT EXISTS idx_memory_items_status ON memory_items(status, created_at)',
            'CREATE INDEX IF NOT EXISTS idx_memory_items_owner ON memory_items(owner_id, created_at)',
            'CREATE UNIQUE INDEX IF NOT EXISTS idx_memory_items_key ON memory_items(key) WHERE key IS NOT NULL',
            """
            CREATE TABLE IF NOT EXISTS memory_chunks (
              chunk_id    TEXT PRIMARY KEY,
              memory_id   TEXT NOT NULL REFERENCES memory_items(memory_id) ON DELETE CASCADE,
              ordinal     INTEGER NOT NULL,
              text        TEXT NOT NULL,
              token_count INTEGER NOT NULL DEFAULT 0,
              chunk_hash  TEXT NOT NULL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_memory_chunks_memory ON memory_chunks(memory_id, ordinal)',
            """
            CREATE TABLE IF NOT EXISTS memory_index_terms (
              chunk_id TEXT NOT NULL REFERENCES memory_chunks(chunk_id) ON DELETE CASCADE,
              term     TEXT NOT NULL,
              freq     REAL NOT NULL,
              PRIMARY KEY (chunk_id, term)
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_memory_terms_term ON memory_index_terms(term)',
            """
            CREATE TABLE IF NOT EXISTS memory_workflows (
              workflow_id TEXT PRIMARY KEY,
              name        TEXT NOT NULL,
              steps       TEXT NOT NULL,
              status      TEXT NOT NULL CHECK (status IN ('candidate', 'approved', 'rejected', 'retired')),
              source      TEXT NOT NULL DEFAULT 'owner',
              notes       TEXT,
              created_at  REAL NOT NULL,
              updated_at  REAL NOT NULL,
              approved_at REAL,
              approved_by TEXT,
              version     INTEGER NOT NULL DEFAULT 1
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_memory_workflows_status ON memory_workflows(status, created_at)',
        ],
    ),
]

SCHEMA_TABLE = 'memory_schema_migrations'


def apply(conn: sqlite3.Connection) -> list[int]:
    """Create the memory tables if they are missing. Idempotent.

    Returns the migration versions applied by this call. An empty list means the
    schema was already present.
    """
    conn.execute(
        f'CREATE TABLE IF NOT EXISTS {SCHEMA_TABLE} ('
        ' version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at REAL NOT NULL)'
    )
    applied = {int(row[0]) for row in conn.execute(f'SELECT version FROM {SCHEMA_TABLE}')}
    newly_applied: list[int] = []
    owns_transaction = not conn.in_transaction
    if owns_transaction:
        conn.execute('BEGIN IMMEDIATE')
    try:
        for version, name, statements in MIGRATIONS:
            if version in applied:
                continue
            for statement in statements:
                conn.execute(statement)
            conn.execute(
                f'INSERT INTO {SCHEMA_TABLE} (version, name, applied_at) VALUES (?, ?, ?)',
                (version, name, now()),
            )
            newly_applied.append(version)
        if owns_transaction:
            conn.execute('COMMIT')
    except BaseException:
        if owns_transaction:
            conn.execute('ROLLBACK')
        raise
    return newly_applied


def current_version(conn: sqlite3.Connection) -> int:
    """Highest applied memory schema version, or 0 when nothing is applied."""
    try:
        row = conn.execute(f'SELECT COALESCE(MAX(version), 0) FROM {SCHEMA_TABLE}').fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row[0])


__all__ = ['MIGRATIONS', 'SCHEMA_TABLE', 'apply', 'current_version']
