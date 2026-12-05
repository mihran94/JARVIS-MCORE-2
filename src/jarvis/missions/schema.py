"""The mission tables.

A mission is longer than a task: it is a goal the owner asked for, split into
checkpoints, each of which is either verified or not. The mission tables are owned
by this package, exactly as the memory tables are owned by the memory package, and
the migration is idempotent: applying it twice changes nothing.

Everything here is durable. A restart must not lose a mission, and it must not lose
the fact that a checkpoint was verified.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'mission_core',
        [
            """
            CREATE TABLE IF NOT EXISTS missions (
              mission_id    TEXT PRIMARY KEY,
              goal          TEXT NOT NULL,
              status        TEXT NOT NULL CHECK (status IN (
                                'active', 'blocked', 'completed', 'failed', 'cancelled')),
              plan_version  INTEGER NOT NULL DEFAULT 1,
              owner_id      TEXT NOT NULL DEFAULT 'local-owner',
              notes         TEXT,
              created_at    REAL NOT NULL,
              updated_at    REAL NOT NULL,
              completed_at  REAL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_missions_status ON missions(status, created_at)',
            """
            CREATE TABLE IF NOT EXISTS mission_checkpoints (
              checkpoint_id  TEXT PRIMARY KEY,
              mission_id     TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
              ordinal        INTEGER NOT NULL,
              title          TEXT NOT NULL,
              status         TEXT NOT NULL CHECK (status IN (
                                 'pending', 'in_progress', 'verified', 'failed', 'skipped')),
              detail         TEXT,
              task_id        TEXT,
              evidence_count INTEGER NOT NULL DEFAULT 0,
              created_at     REAL NOT NULL,
              updated_at     REAL NOT NULL,
              verified_at    REAL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_mission_cp_mission '
            'ON mission_checkpoints(mission_id, ordinal)',
            """
            CREATE TABLE IF NOT EXISTS mission_tasks (
              mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
              task_id    TEXT NOT NULL,
              linked_at  REAL NOT NULL,
              PRIMARY KEY (mission_id, task_id)
            )
            """,
        ],
    ),
    (2, 'mission_execution', [
        """CREATE TABLE IF NOT EXISTS mission_execution (
          mission_id TEXT PRIMARY KEY REFERENCES missions(mission_id),
          plan_version INTEGER NOT NULL, provider_id TEXT NOT NULL, model_id TEXT,
          max_actions INTEGER NOT NULL, max_tool_calls INTEGER NOT NULL,
          max_seconds REAL NOT NULL, spent_seconds REAL NOT NULL DEFAULT 0,
          active_token TEXT, operation_started_at REAL
        )""",
        """CREATE TABLE IF NOT EXISTS mission_step_runs (
          checkpoint_id TEXT PRIMARY KEY REFERENCES mission_checkpoints(checkpoint_id),
          mission_id TEXT NOT NULL REFERENCES missions(mission_id),
          task_id TEXT NOT NULL UNIQUE, ready INTEGER NOT NULL DEFAULT 0,
          ready_at REAL
        )""",
    ]),
]

SCHEMA_TABLE = 'mission_schema_migrations'


def apply(conn: sqlite3.Connection) -> list[int]:
    """Create the mission tables if they are missing. Idempotent.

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


__all__ = ['MIGRATIONS', 'SCHEMA_TABLE', 'apply']
