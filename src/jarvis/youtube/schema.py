"""The YouTube Studio's own tables.

The shared migration list in jarvis.storage.migrations may not be edited, so this
package owns its tables and applies them itself. Every table name is prefixed with
'youtube_' so it can never collide with another package's tables.

The statements are idempotent and only create this package's own tables.
"""

from __future__ import annotations

import sqlite3

from ..core.clock import now

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        'phase5_youtube',
        [
            """
            CREATE TABLE IF NOT EXISTS youtube_bundles (
              bundle_id      TEXT PRIMARY KEY,
              title          TEXT NOT NULL,
              status         TEXT NOT NULL,
              current_stage  TEXT NOT NULL,
              payload        TEXT NOT NULL,
              created_at     REAL NOT NULL,
              updated_at     REAL NOT NULL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_youtube_bundles_status ON youtube_bundles(status, created_at)',
            """
            CREATE TABLE IF NOT EXISTS youtube_stage_artifacts (
              artifact_id  TEXT PRIMARY KEY,
              bundle_id    TEXT NOT NULL REFERENCES youtube_bundles(bundle_id) ON DELETE CASCADE,
              stage        TEXT NOT NULL,
              kind         TEXT NOT NULL,
              path         TEXT NOT NULL,
              checksum     TEXT NOT NULL,
              byte_length  INTEGER NOT NULL,
              provenance   TEXT NOT NULL DEFAULT '{}',
              active       INTEGER NOT NULL DEFAULT 1,
              created_at   REAL NOT NULL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_youtube_artifacts_bundle ON youtube_stage_artifacts(bundle_id, created_at)',
            """
            CREATE TABLE IF NOT EXISTS youtube_approvals (
              approval_id       TEXT PRIMARY KEY,
              bundle_id         TEXT NOT NULL REFERENCES youtube_bundles(bundle_id) ON DELETE CASCADE,
              scope             TEXT NOT NULL,
              token_fingerprint TEXT NOT NULL UNIQUE,
              owner_id          TEXT NOT NULL,
              issued_at         REAL NOT NULL,
              expires_at        REAL NOT NULL,
              consumed_at       REAL,
              decision          TEXT NOT NULL
            )
            """,
            'CREATE INDEX IF NOT EXISTS idx_youtube_approvals_bundle ON youtube_approvals(bundle_id, scope)',
        ],
    ),
]


def apply(conn: sqlite3.Connection) -> list[int]:
    """Apply the pending YouTube Studio migrations.

    Returns the versions applied by this call. Applying the schema twice is safe:
    every statement is guarded and the applied versions are recorded.
    """
    conn.execute(
        'CREATE TABLE IF NOT EXISTS youtube_schema_migrations ('
        ' version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at REAL NOT NULL)'
    )
    applied = {int(row[0]) for row in conn.execute('SELECT version FROM youtube_schema_migrations')}
    newly_applied: list[int] = []

    for version, name, statements in MIGRATIONS:
        if version in applied:
            continue
        owns_transaction = not conn.in_transaction
        if owns_transaction:
            conn.execute('BEGIN IMMEDIATE')
        try:
            for statement in statements:
                conn.execute(statement)
            conn.execute(
                'INSERT INTO youtube_schema_migrations (version, name, applied_at) VALUES (?, ?, ?)',
                (version, name, now()),
            )
        except BaseException:
            if owns_transaction:
                conn.execute('ROLLBACK')
            raise
        else:
            if owns_transaction:
                conn.execute('COMMIT')
        newly_applied.append(version)

    return newly_applied
