"""Phase 4 MCP tables.

The core migration file may not be edited, so the MCP subsystem owns its own tables
here. Every table name is prefixed with mcp_ and the apply function is idempotent.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'mcp_core',
        [
            """
            CREATE TABLE IF NOT EXISTS mcp_call_decisions (
              decision_id     TEXT PRIMARY KEY,
              tool_id         TEXT NOT NULL,
              server_id       TEXT NOT NULL,
              actor           TEXT NOT NULL,
              outcome         TEXT NOT NULL CHECK (outcome IN ('allow', 'require_approval', 'deny')),
              reason          TEXT NOT NULL,
              risk            TEXT,
              effects         TEXT NOT NULL DEFAULT '[]',
              arguments_hash  TEXT NOT NULL,
              status          TEXT NOT NULL,
              output          TEXT NOT NULL DEFAULT '{}',
              error_code      TEXT,
              decided_at      REAL NOT NULL,
              duration_ms     REAL NOT NULL DEFAULT 0
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_mcp_decisions_tool ON mcp_call_decisions(tool_id, decided_at)',
            'CREATE INDEX IF NOT EXISTS idx_mcp_decisions_server ON mcp_call_decisions(server_id, decided_at)',
        ],
    ),
]

SCHEMA_TABLE = 'mcp_schema_migrations'


def apply(conn: sqlite3.Connection) -> list[int]:
    """Create the MCP tables if they are missing. Idempotent."""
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
    """Highest applied MCP schema version, or 0 when nothing is applied."""
    try:
        row = conn.execute(f'SELECT COALESCE(MAX(version), 0) FROM {SCHEMA_TABLE}').fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row[0])


__all__ = ['MIGRATIONS', 'SCHEMA_TABLE', 'apply', 'current_version']
