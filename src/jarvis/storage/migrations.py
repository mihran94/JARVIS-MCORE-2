"""Versioned schema migrations.

Each migration is a list of individual statements applied inside one
``BEGIN IMMEDIATE`` transaction. ``executescript`` is deliberately avoided because
it issues an implicit COMMIT and would break atomicity.

A pre-existing Phase 0A database (tables ``tasks``/``control``/``audit`` without a
``schema_migrations`` table) is **refused**, never silently migrated or overwritten.
The owner archives it manually. There is no production data to preserve on this PC,
so nothing is lost by refusing.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now
from ..core.errors import Refused

TASK_STATUSES = (
    'RECEIVED',
    'PLANNED',
    'WAITING_APPROVAL',
    'QUEUED',
    'RUNNING',
    'VERIFYING',
    'SUCCEEDED',
    'BLOCKED',
    'FAILED',
    'CANCELLED',
    'NEEDS_RECONCILIATION',
)
ACTION_STATUSES = (
    'proposed',
    'approved',
    'denied',
    'running',
    'succeeded',
    'failed',
    'uncertain',
    'cancelled',
)

_TASK_LIST = ', '.join(f"'{s}'" for s in TASK_STATUSES)
_ACTION_LIST = ', '.join(f"'{s}'" for s in ACTION_STATUSES)

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'phase1_core',
        [
            """
            CREATE TABLE control (
              id            INTEGER PRIMARY KEY CHECK (id = 1),
              stopped       INTEGER NOT NULL DEFAULT 0,
              stopped_at    REAL,
              stopped_by    TEXT
            )
            """,
            'INSERT OR IGNORE INTO control (id, stopped) VALUES (1, 0)',
            f"""
            CREATE TABLE tasks (
              task_id       TEXT PRIMARY KEY,
              owner_id      TEXT NOT NULL,
              locale        TEXT NOT NULL,
              goal          TEXT NOT NULL,
              source        TEXT NOT NULL,
              status        TEXT NOT NULL CHECK (status IN ({_TASK_LIST})),
              plan_version  INTEGER NOT NULL DEFAULT 0,
              plan_hash     TEXT,
              provider_id   TEXT,
              limits        TEXT NOT NULL,
              error_code    TEXT,
              error_detail  TEXT,
              created_at    REAL NOT NULL,
              updated_at    REAL NOT NULL
            )
            """,
            'CREATE INDEX idx_tasks_status ON tasks(status, created_at)',
            f"""
            CREATE TABLE actions (
              action_id       TEXT PRIMARY KEY,
              task_id         TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
              seq             INTEGER NOT NULL,
              tool_id         TEXT NOT NULL,
              tool_version    TEXT NOT NULL,
              typed_args      TEXT NOT NULL,
              risk            TEXT NOT NULL,
              target          TEXT,
              effects         TEXT NOT NULL,
              estimated_cost  REAL NOT NULL DEFAULT 0,
              idempotency_key TEXT NOT NULL UNIQUE,
              expires_at      REAL NOT NULL,
              action_hash     TEXT NOT NULL,
              status          TEXT NOT NULL CHECK (status IN ({_ACTION_LIST})),
              created_at      REAL NOT NULL,
              updated_at      REAL NOT NULL
            )
            """,
            'CREATE INDEX idx_actions_task ON actions(task_id, seq)',
            """
            CREATE TABLE approvals (
              approval_id  TEXT PRIMARY KEY,
              action_id    TEXT NOT NULL REFERENCES actions(action_id) ON DELETE CASCADE,
              owner_id     TEXT NOT NULL,
              action_hash  TEXT NOT NULL,
              scope        TEXT NOT NULL,
              nonce        TEXT NOT NULL UNIQUE,
              decision     TEXT NOT NULL CHECK (decision IN ('approved', 'denied')),
              created_at   REAL NOT NULL,
              expires_at   REAL NOT NULL,
              consumed_at  REAL
            )
            """,
            'CREATE INDEX idx_approvals_action ON approvals(action_id, decision)',
            """
            CREATE TABLE execution_results (
              action_id    TEXT PRIMARY KEY REFERENCES actions(action_id) ON DELETE CASCADE,
              status       TEXT NOT NULL,
              started_at   REAL NOT NULL,
              finished_at  REAL,
              output       TEXT,
              evidence_ids TEXT NOT NULL DEFAULT '[]',
              cost         REAL NOT NULL DEFAULT 0,
              provider_id  TEXT,
              error_code   TEXT,
              retryable    INTEGER NOT NULL DEFAULT 0
            )
            """,
            """
            CREATE TABLE evidence (
              evidence_id  TEXT PRIMARY KEY,
              action_id    TEXT REFERENCES actions(action_id) ON DELETE CASCADE,
              kind         TEXT NOT NULL,
              source       TEXT NOT NULL,
              observed_at  REAL NOT NULL,
              ref          TEXT,
              checksum     TEXT,
              verifier     TEXT NOT NULL,
              result       TEXT NOT NULL CHECK (result IN ('pass', 'fail')),
              detail       TEXT
            )
            """,
            'CREATE INDEX idx_evidence_action ON evidence(action_id)',
            """
            CREATE TABLE audit_events (
              seq         INTEGER PRIMARY KEY,
              event_id    TEXT NOT NULL UNIQUE,
              ts          REAL NOT NULL,
              task_id     TEXT,
              action_id   TEXT,
              event       TEXT NOT NULL,
              decision    TEXT,
              reason      TEXT,
              actor       TEXT NOT NULL,
              metadata    TEXT NOT NULL DEFAULT '{}',
              prev_hash   TEXT NOT NULL,
              entry_hash  TEXT NOT NULL
            )
            """,
            'CREATE INDEX idx_audit_task ON audit_events(task_id, seq)',
            """
            CREATE TABLE sessions (
              session_id        TEXT PRIMARY KEY,
              owner_id          TEXT NOT NULL,
              token_fingerprint TEXT NOT NULL UNIQUE,
              csrf_token        TEXT NOT NULL,
              created_at        REAL NOT NULL,
              expires_at        REAL NOT NULL,
              revoked_at        REAL
            )
            """,
            """
            CREATE TABLE bootstrap_tokens (
              fingerprint  TEXT PRIMARY KEY,
              created_at   REAL NOT NULL,
              expires_at   REAL NOT NULL,
              consumed_at  REAL
            )
            """,
        ],
    ),
]

LATEST_VERSION = max(version for version, _, _ in MIGRATIONS)


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def apply(conn: sqlite3.Connection) -> list[int]:
    """Apply pending migrations. Returns the versions applied by this call."""
    existing = _tables(conn)
    if 'schema_migrations' not in existing and existing & {'tasks', 'control', 'audit'}:
        raise Refused(
            'Unrecognised pre-existing database (Phase 0A layout) at this data root. '
            'No automatic migration is performed. Archive state.sqlite3 manually, or '
            'choose a different --root.'
        )

    conn.execute(
        'CREATE TABLE IF NOT EXISTS schema_migrations ('
        ' version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at REAL NOT NULL)'
    )
    applied = {row[0] for row in conn.execute('SELECT version FROM schema_migrations')}
    newly_applied: list[int] = []

    for version, name, statements in MIGRATIONS:
        if version in applied:
            continue
        conn.execute('BEGIN IMMEDIATE')
        try:
            for statement in statements:
                conn.execute(statement)
            conn.execute(
                'INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)',
                (version, name, now()),
            )
            conn.execute(f'PRAGMA user_version = {int(version)}')
        except BaseException:
            conn.execute('ROLLBACK')
            raise
        conn.execute('COMMIT')
        newly_applied.append(version)

    return newly_applied


def current_version(conn: sqlite3.Connection) -> int:
    try:
        return int(conn.execute('SELECT COALESCE(MAX(version), 0) FROM schema_migrations').fetchone()[0])
    except sqlite3.OperationalError:
        return 0
