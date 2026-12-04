"""Phase 4 scheduler tables.

The core migration file may not be edited, so the scheduler owns its own tables here.
Every table name is prefixed with scheduler_ and the apply function is idempotent.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'scheduler_core',
        [
            """
            CREATE TABLE IF NOT EXISTS scheduler_items (
              schedule_id  TEXT PRIMARY KEY,
              kind        TEXT NOT NULL,
              title       TEXT NOT NULL,
              body        TEXT NOT NULL DEFAULT '',
              due_at      REAL NOT NULL,
              timezone    TEXT NOT NULL DEFAULT 'UTC',
              recurrence  TEXT NOT NULL DEFAULT 'none',
              status      TEXT NOT NULL,
              created_at  REAL NOT NULL,
              updated_at  REAL NOT NULL,
              fired_at    REAL,
              delivery_key TEXT,
              source      TEXT NOT NULL DEFAULT 'owner',
              metadata    TEXT NOT NULL DEFAULT '{}',
              version     INTEGER NOT NULL DEFAULT 1
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_scheduler_items_due ON scheduler_items(status, due_at)',
            'CREATE INDEX IF NOT EXISTS idx_scheduler_items_kind ON scheduler_items(kind, due_at)',
            """
            CREATE TABLE IF NOT EXISTS scheduler_deliveries (
              delivery_key TEXT PRIMARY KEY,
              schedule_id  TEXT NOT NULL,
              scheduled_at REAL NOT NULL,
              claimed_at   REAL NOT NULL,
              delivered_at REAL,
              status       TEXT NOT NULL,
              attempts     INTEGER NOT NULL DEFAULT 1,
              detail       TEXT
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_scheduler_deliveries_status ON scheduler_deliveries(status)',
            'CREATE INDEX IF NOT EXISTS idx_scheduler_deliveries_item ON scheduler_deliveries(schedule_id)',
        ],
    ),
]

SCHEMA_TABLE = 'scheduler_schema_migrations'


def apply(conn: sqlite3.Connection) -> list[int]:
    """Create the scheduler tables if they are missing. Idempotent."""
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
    """Highest applied scheduler schema version, or 0 when nothing is applied."""
    try:
        row = conn.execute(f'SELECT COALESCE(MAX(version), 0) FROM {SCHEMA_TABLE}').fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row[0])


__all__ = ['MIGRATIONS', 'SCHEMA_TABLE', 'apply', 'current_version']
