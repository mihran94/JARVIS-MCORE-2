"""The multi-agent schema.

Own tables only, prefixed with the package name, so the shared core migration
list never has to be touched. The apply function is idempotent.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now

#: Versioned statements. Each version creates only agent_* tables.
MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'phase6_agents',
        [
            """
            CREATE TABLE IF NOT EXISTS agent_leases (
              lease_id    TEXT PRIMARY KEY,
              resource    TEXT NOT NULL,
              agent_id    TEXT NOT NULL,
              acquired_at REAL NOT NULL,
              expires_at  REAL NOT NULL,
              released_at REAL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_agent_leases_resource ON agent_leases(resource, expires_at)',
            """
            CREATE TABLE IF NOT EXISTS agent_runs (
              run_id      TEXT PRIMARY KEY,
              agent_id    TEXT NOT NULL,
              role        TEXT NOT NULL,
              goal        TEXT NOT NULL,
              state       TEXT NOT NULL,
              steps_used  INTEGER NOT NULL DEFAULT 0,
              cost        REAL NOT NULL DEFAULT 0,
              summary     TEXT NOT NULL DEFAULT '',
              created_at  REAL NOT NULL,
              finished_at REAL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_agent_runs_agent ON agent_runs(agent_id, created_at)',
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
    """Apply the pending agent migrations. Idempotent.

    The shared schema_migrations table is never touched, so this package cannot
    disturb the core schema.
    """
    conn.execute(
        'CREATE TABLE IF NOT EXISTS agent_schema_migrations ('
        ' version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at REAL NOT NULL)'
    )
    applied = {int(row[0]) for row in conn.execute('SELECT version FROM agent_schema_migrations')}
    newly_applied: list[int] = []
    for version, name, statements in MIGRATIONS:
        if version in applied:
            continue
        marker = (
            'INSERT OR IGNORE INTO agent_schema_migrations (version, name, applied_at) VALUES (?, ?, ?)',
            (version, name, now()),
        )
        _run(conn, statements, marker)
        newly_applied.append(version)
    return newly_applied


__all__ = ['MIGRATIONS', 'apply']
