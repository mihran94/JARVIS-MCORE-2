"""Append-only audit log with a SHA-256 hash chain.

Each entry hashes the previous entry's hash together with its own normalised body, so
any edit, deletion or reordering of a row breaks the chain from that point onward.

This detects tampering; it does not prevent it. A process with the owner's filesystem
privileges can rewrite the whole database and recompute the chain. The blueprint asks
for detection, not a tamper-proof local log, and this is labelled as such.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..core.clock import now
from ..core.hashing import digest
from ..core.ids import new_id
from ..core.redaction import redact
from ..storage.db import Database

GENESIS = '0' * 64


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


class AuditLog:
    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def _body(
        *,
        seq: int,
        event_id: str,
        ts: float,
        task_id: str | None,
        action_id: str | None,
        event: str,
        decision: str | None,
        reason: str | None,
        actor: str,
        metadata_json: str,
    ) -> dict[str, Any]:
        return {
            'seq': seq,
            'event_id': event_id,
            'ts': ts,
            'task_id': task_id,
            'action_id': action_id,
            'event': event,
            'decision': decision,
            'reason': reason,
            'actor': actor,
            'metadata': metadata_json,
        }

    def append(
        self,
        *,
        event: str,
        actor: str = 'system',
        task_id: str | None = None,
        action_id: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
        ts: float | None = None,
        cur: sqlite3.Cursor | None = None,
    ) -> int:
        """Append one event and return its sequence number.

        Pass ``cur`` to join an existing transaction; otherwise a dedicated transaction
        is opened. Metadata is redacted before it is hashed or stored.
        """
        if cur is not None:
            return self._insert(
                cur,
                event=event,
                actor=actor,
                task_id=task_id,
                action_id=action_id,
                decision=decision,
                reason=reason,
                metadata=metadata,
                ts=ts,
            )
        with self.db.tx() as own:
            return self._insert(
                own,
                event=event,
                actor=actor,
                task_id=task_id,
                action_id=action_id,
                decision=decision,
                reason=reason,
                metadata=metadata,
                ts=ts,
            )

    def _insert(
        self,
        cur: sqlite3.Cursor,
        *,
        event: str,
        actor: str,
        task_id: str | None,
        action_id: str | None,
        decision: str | None,
        reason: str | None,
        metadata: dict[str, Any] | None,
        ts: float | None,
    ) -> int:
        stamp = now() if ts is None else ts
        seq = int(cur.execute('SELECT COALESCE(MAX(seq), 0) + 1 FROM audit_events').fetchone()[0])
        previous = cur.execute('SELECT entry_hash FROM audit_events WHERE seq = ?', (seq - 1,)).fetchone()
        prev_hash = previous[0] if previous else GENESIS
        event_id = new_id('aud')
        metadata_json = _dumps(redact(metadata or {}))
        body = self._body(
            seq=seq,
            event_id=event_id,
            ts=stamp,
            task_id=task_id,
            action_id=action_id,
            event=event,
            decision=decision,
            reason=reason,
            actor=actor,
            metadata_json=metadata_json,
        )
        entry_hash = digest({'prev': prev_hash, 'body': body})
        cur.execute(
            'INSERT INTO audit_events (seq, event_id, ts, task_id, action_id, event, decision, reason, '
            'actor, metadata, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (
                seq,
                event_id,
                stamp,
                task_id,
                action_id,
                event,
                decision,
                reason,
                actor,
                metadata_json,
                prev_hash,
                entry_hash,
            ),
        )
        return seq

    def verify_chain(self) -> dict[str, Any]:
        """Recompute every entry hash and linkage. Reports the first break, if any."""
        rows = self.db.query('SELECT * FROM audit_events ORDER BY seq')
        prev_hash = GENESIS
        for row in rows:
            body = self._body(
                seq=row['seq'],
                event_id=row['event_id'],
                ts=row['ts'],
                task_id=row['task_id'],
                action_id=row['action_id'],
                event=row['event'],
                decision=row['decision'],
                reason=row['reason'],
                actor=row['actor'],
                metadata_json=row['metadata'],
            )
            expected = digest({'prev': prev_hash, 'body': body})
            if row['prev_hash'] != prev_hash or row['entry_hash'] != expected:
                return {'intact': False, 'broken_at': int(row['seq']), 'checked': len(rows)}
            prev_hash = row['entry_hash']
        return {'intact': True, 'broken_at': None, 'checked': len(rows)}

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        try:
            metadata = json.loads(row['metadata'])
        except (TypeError, ValueError):
            metadata = {}
        return {
            'seq': row['seq'],
            'event_id': row['event_id'],
            'ts': row['ts'],
            'task_id': row['task_id'],
            'action_id': row['action_id'],
            'event': row['event'],
            'decision': row['decision'],
            'reason': row['reason'],
            'actor': row['actor'],
            'metadata': metadata,
            'entry_hash': row['entry_hash'],
        }

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.query('SELECT * FROM audit_events ORDER BY seq DESC LIMIT ?', (limit,))
        return [self._row_to_dict(row) for row in reversed(rows)]

    def for_task(self, task_id: str, limit: int = 200) -> list[dict[str, Any]]:
        rows = self.db.query(
            'SELECT * FROM audit_events WHERE task_id = ? ORDER BY seq LIMIT ?',
            (task_id, limit),
        )
        return [self._row_to_dict(row) for row in rows]

    def count(self) -> int:
        return int(self.db.scalar('SELECT COUNT(*) FROM audit_events') or 0)
