"""The mobile companion schema.

Own tables only, prefixed with the package name, so the shared core migration
list never has to be touched. The migration list is versioned and the apply
function is idempotent: it can be called on every start without changing
anything.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now

#: Versioned statements. Each version creates only mobile_* tables.
MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'phase6_mobile',
        [
            """
            CREATE TABLE IF NOT EXISTS mobile_devices (
              device_id         TEXT PRIMARY KEY,
              label             TEXT NOT NULL,
              status            TEXT NOT NULL CHECK (status IN (
                                   'requested', 'approved', 'paired', 'revoked', 'expired')),
              token_fingerprint  TEXT NOT NULL UNIQUE,
              scopes            TEXT NOT NULL,
              created_at        REAL NOT NULL,
              expires_at        REAL NOT NULL,
              revoked_at        REAL,
              last_seen_at      REAL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_mobile_devices_status ON mobile_devices(status)',
            """
            CREATE TABLE IF NOT EXISTS mobile_pairings (
              request_id        TEXT PRIMARY KEY,
              label             TEXT NOT NULL,
              status            TEXT NOT NULL CHECK (status IN (
                                   'requested', 'approved', 'paired', 'revoked', 'expired')),
              code_fingerprint  TEXT,
              scopes            TEXT NOT NULL,
              created_at        REAL NOT NULL,
              expires_at        REAL NOT NULL,
              consumed_at       REAL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_mobile_pairings_status ON mobile_pairings(status)',
        ],
    ),
]


def _run(conn: sqlite3.Connection, statements: list[str], final: tuple[str, tuple[object, ...]]) -> None:
    """Apply the statements and the version marker inside one transaction."""
    if conn.in_transaction:
        for statement in statements:
            conn.execute(statement)
        conn.execute(final[0], final[1])
        return
    conn.execute('BEGIN IMMEDIATE')
    try:
        for statement in statements:
            conn.execute(statement)
        conn.execute(final[0], final[1])
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    else:
        conn.execute('COMMIT')


def apply(conn: sqlite3.Connection) -> list[int]:
    """Apply the pending mobile migrations. Idempotent.

    Returns the versions applied by this call. The shared schema_migrations table
    is never touched, so this package cannot disturb the core schema.
    """
    conn.execute(
        'CREATE TABLE IF NOT EXISTS mobile_schema_migrations ('
        ' version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at REAL NOT NULL)'
    )
    applied = {int(row[0]) for row in conn.execute('SELECT version FROM mobile_schema_migrations')}
    newly_applied: list[int] = []
    for version, name, statements in MIGRATIONS:
        if version in applied:
            continue
        marker = (
            'INSERT OR IGNORE INTO mobile_schema_migrations (version, name, applied_at) VALUES (?, ?, ?)',
            (version, name, now()),
        )
        _run(conn, statements, marker)
        newly_applied.append(version)
    return newly_applied


__all__ = ['MIGRATIONS', 'apply']
