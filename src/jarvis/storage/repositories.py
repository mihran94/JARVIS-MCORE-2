"""Typed repositories over the Phase 1 schema.

All SQL lives here. Column names for dynamic updates are whitelisted so no caller can
inject an identifier. Every method takes explicit timestamps; nothing calls the clock.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..core.errors import NotFound
from .db import Database

_TASK_COLUMNS = frozenset(
    {
        'status',
        'plan_version',
        'plan_hash',
        'provider_id',
        'limits',
        'error_code',
        'error_detail',
        'updated_at',
    }
)
_ACTION_COLUMNS = frozenset({'status', 'target', 'action_hash', 'updated_at'})
_SESSION_COLUMNS = frozenset({'expires_at', 'revoked_at'})


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


class Repositories:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------------ control
    def is_stopped(self) -> bool:
        return bool(self.db.scalar('SELECT stopped FROM control WHERE id = 1'))

    def control_state(self) -> dict[str, Any]:
        row = self.db.one('SELECT stopped, stopped_at, stopped_by FROM control WHERE id = 1')
        return {'stopped': bool(row['stopped']), 'stopped_at': row['stopped_at'], 'stopped_by': row['stopped_by']}

    def emergency_stop_marker(self) -> int:
        # Resume clears the switch but cannot erase that an in-flight run lost authority.
        return int(self.db.scalar("SELECT COALESCE(MAX(seq), 0) FROM audit_events WHERE event = 'emergency_stop'"))

    def set_stopped(self, *, stopped: bool, actor: str, ts: float) -> None:
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE control SET stopped = ?, stopped_at = ?, stopped_by = ? WHERE id = 1',
                (1 if stopped else 0, ts if stopped else None, actor if stopped else None),
            )

    # -------------------------------------------------------------------- tasks
    def insert_task(self, **fields: Any) -> None:
        columns = (
            'task_id',
            'owner_id',
            'locale',
            'goal',
            'source',
            'status',
            'plan_version',
            'plan_hash',
            'provider_id',
            'limits',
            'error_code',
            'error_detail',
            'created_at',
            'updated_at',
        )
        values = [fields[c] for c in columns]
        with self.db.tx() as cur:
            cur.execute(
                f'INSERT INTO tasks ({", ".join(columns)}) VALUES ({", ".join("?" * len(columns))})',
                values,
            )

    def get_task(self, task_id: str) -> sqlite3.Row:
        row = self.db.one('SELECT * FROM tasks WHERE task_id = ?', (task_id,))
        if row is None:
            raise NotFound(f'Unknown task: {task_id}')
        return row

    def find_task(self, task_id: str) -> sqlite3.Row | None:
        return self.db.one('SELECT * FROM tasks WHERE task_id = ?', (task_id,))

    def update_task(self, task_id: str, *, ts: float, **fields: Any) -> None:
        unknown = set(fields) - _TASK_COLUMNS
        if unknown:
            raise ValueError(f'non-whitelisted task columns: {sorted(unknown)}')
        assignments = ', '.join(f'{column} = ?' for column in fields)
        values = [*fields.values(), ts, task_id]
        with self.db.tx() as cur:
            cur.execute(f'UPDATE tasks SET {assignments}, updated_at = ? WHERE task_id = ?', values)

    def list_tasks(self, limit: int = 100) -> list[sqlite3.Row]:
        return self.db.query('SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?', (limit,))

    def tasks_with_status(self, statuses: tuple[str, ...]) -> list[sqlite3.Row]:
        marks = ', '.join('?' * len(statuses))
        return self.db.query(f'SELECT * FROM tasks WHERE status IN ({marks}) ORDER BY created_at', statuses)

    # ------------------------------------------------------------------ actions
    def insert_action(self, **fields: Any) -> None:
        columns = (
            'action_id',
            'task_id',
            'seq',
            'tool_id',
            'tool_version',
            'typed_args',
            'risk',
            'target',
            'effects',
            'estimated_cost',
            'idempotency_key',
            'expires_at',
            'action_hash',
            'status',
            'created_at',
            'updated_at',
        )
        values = [fields[c] for c in columns]
        with self.db.tx() as cur:
            cur.execute(
                f'INSERT INTO actions ({", ".join(columns)}) VALUES ({", ".join("?" * len(columns))})',
                values,
            )

    def get_action(self, action_id: str) -> sqlite3.Row:
        row = self.db.one('SELECT * FROM actions WHERE action_id = ?', (action_id,))
        if row is None:
            raise NotFound(f'Unknown action: {action_id}')
        return row

    def actions_for_task(self, task_id: str) -> list[sqlite3.Row]:
        return self.db.query('SELECT * FROM actions WHERE task_id = ? ORDER BY seq', (task_id,))

    def update_action(self, action_id: str, *, ts: float, **fields: Any) -> None:
        unknown = set(fields) - _ACTION_COLUMNS
        if unknown:
            raise ValueError(f'non-whitelisted action columns: {sorted(unknown)}')
        assignments = ', '.join(f'{column} = ?' for column in fields)
        values = [*fields.values(), ts, action_id]
        with self.db.tx() as cur:
            cur.execute(f'UPDATE actions SET {assignments}, updated_at = ? WHERE action_id = ?', values)

    # ---------------------------------------------------------------- approvals
    def insert_approval(self, **fields: Any) -> None:
        columns = (
            'approval_id',
            'action_id',
            'owner_id',
            'action_hash',
            'scope',
            'nonce',
            'decision',
            'created_at',
            'expires_at',
            'consumed_at',
        )
        values = [fields[c] for c in columns]
        with self.db.tx() as cur:
            cur.execute(
                f'INSERT INTO approvals ({", ".join(columns)}) VALUES ({", ".join("?" * len(columns))})',
                values,
            )

    def approvals_for_action(self, action_id: str) -> list[sqlite3.Row]:
        return self.db.query('SELECT * FROM approvals WHERE action_id = ? ORDER BY created_at', (action_id,))

    def consume_approval(self, *, action_id: str, action_hash: str, ts: float) -> bool:
        """Atomically consume one unused, unexpired, hash-matched approval.

        Returns True only for the single caller that wins the race. A replay, an expired
        approval, a wrong hash or a second concurrent consumer all return False.
        """
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE approvals SET consumed_at = ? '
                'WHERE action_id = ? AND action_hash = ? AND decision = ? '
                'AND consumed_at IS NULL AND expires_at > ?',
                (ts, action_id, action_hash, 'approved', ts),
            )
            return cur.rowcount == 1

    # ------------------------------------------------------- results / evidence
    def get_result(self, action_id: str) -> sqlite3.Row | None:
        return self.db.one('SELECT * FROM execution_results WHERE action_id = ?', (action_id,))

    def upsert_result(self, **fields: Any) -> None:
        columns = (
            'action_id',
            'status',
            'started_at',
            'finished_at',
            'output',
            'evidence_ids',
            'cost',
            'provider_id',
            'error_code',
            'retryable',
        )
        values = [fields[c] for c in columns]
        with self.db.tx() as cur:
            cur.execute(
                f'INSERT INTO execution_results ({", ".join(columns)}) '
                f'VALUES ({", ".join("?" * len(columns))}) '
                f'ON CONFLICT(action_id) DO UPDATE SET {", ".join(f"{c} = excluded.{c}" for c in columns if c != "action_id")}',
                values,
            )

    def insert_evidence(self, **fields: Any) -> None:
        columns = (
            'evidence_id',
            'action_id',
            'kind',
            'source',
            'observed_at',
            'ref',
            'checksum',
            'verifier',
            'result',
            'detail',
        )
        values = [fields[c] for c in columns]
        with self.db.tx() as cur:
            cur.execute(
                f'INSERT INTO evidence ({", ".join(columns)}) VALUES ({", ".join("?" * len(columns))})',
                values,
            )

    def evidence_for_action(self, action_id: str) -> list[sqlite3.Row]:
        return self.db.query('SELECT * FROM evidence WHERE action_id = ? ORDER BY observed_at', (action_id,))

    # ----------------------------------------------------------------- sessions
    def insert_session(self, **fields: Any) -> None:
        columns = ('session_id', 'owner_id', 'token_fingerprint', 'csrf_token', 'created_at', 'expires_at')
        values = [fields[c] for c in columns]
        with self.db.tx() as cur:
            cur.execute(
                f'INSERT INTO sessions ({", ".join(columns)}) VALUES ({", ".join("?" * len(columns))})',
                values,
            )

    def find_session(self, fingerprint: str) -> sqlite3.Row | None:
        return self.db.one('SELECT * FROM sessions WHERE token_fingerprint = ?', (fingerprint,))

    def update_session(self, session_id: str, **fields: Any) -> None:
        unknown = set(fields) - _SESSION_COLUMNS
        if unknown:
            raise ValueError(f'non-whitelisted session columns: {sorted(unknown)}')
        assignments = ', '.join(f'{column} = ?' for column in fields)
        with self.db.tx() as cur:
            cur.execute(f'UPDATE sessions SET {assignments} WHERE session_id = ?', [*fields.values(), session_id])

    # --------------------------------------------------------- bootstrap tokens
    def insert_bootstrap(self, *, fingerprint: str, created_at: float, expires_at: float) -> None:
        with self.db.tx() as cur:
            cur.execute(
                'INSERT INTO bootstrap_tokens (fingerprint, created_at, expires_at) VALUES (?, ?, ?)',
                (fingerprint, created_at, expires_at),
            )

    def consume_bootstrap(self, *, fingerprint: str, ts: float) -> bool:
        """Single-use bootstrap token. Returns True only for the first valid presentation."""
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE bootstrap_tokens SET consumed_at = ? '
                'WHERE fingerprint = ? AND consumed_at IS NULL AND expires_at > ?',
                (ts, fingerprint, ts),
            )
            return cur.rowcount == 1

    # ------------------------------------------------------------------- counts
    def counts(self) -> dict[str, int]:
        return {
            'tasks': int(self.db.scalar('SELECT COUNT(*) FROM tasks') or 0),
            'actions': int(self.db.scalar('SELECT COUNT(*) FROM actions') or 0),
            'approvals': int(self.db.scalar('SELECT COUNT(*) FROM approvals') or 0),
            'evidence': int(self.db.scalar('SELECT COUNT(*) FROM evidence') or 0),
            'audit_events': int(self.db.scalar('SELECT COUNT(*) FROM audit_events') or 0),
        }


def json_loads_or(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


__all__ = ['Repositories', 'json_loads_or', '_dumps']
