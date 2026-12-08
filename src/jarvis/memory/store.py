"""Owner-controlled memory storage.

Every write goes through this store. The store enforces the trust boundary:

* owner content may be stored as a fact or as an instruction;
* anything else is stored as an untrusted fact in quarantine, with its provenance and
  any injection reasons recorded;
* deletion removes the record, its chunks and its index entries in one transaction;
* export is redacted, because an export may be shown in an API response.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from typing import Any

from ..audit.log import AuditLog
from ..core.clock import now as clock_now
from ..core.errors import NotFound, Refused
from ..core.ids import new_id
from ..core.redaction import redact_text
from ..storage.db import Database
from . import schema
from .index import KnowledgeIndex
from .models import (
    MemoryCategory,
    MemoryItem,
    MemoryRole,
    MemorySource,
    MemoryStatus,
    Provenance,
    TrustLevel,
)
from .poisoning import scan_content

_COLUMNS = (
    'memory_id',
    'owner_id',
    'category',
    'role',
    'status',
    'trust',
    'source',
    'content',
    'key',
    'provenance',
    'confidence',
    'consent',
    'tags',
    'injection_flags',
    'created_at',
    'updated_at',
    'expires_at',
    'version',
)


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


class MemoryStore:
    """Durable storage for every memory category."""

    def __init__(
        self,
        db: Database,
        *,
        audit: AuditLog | None = None,
        actor: str = 'local-owner',
        clock: Callable[[], float] = clock_now,
        owner_id: str = 'local-owner',
    ):
        schema.apply(db.conn)
        self.db = db
        self.audit = audit
        self.actor = actor
        self.clock = clock
        self.owner_id = owner_id
        self.index = KnowledgeIndex(db)

    def remember(
        self,
        *,
        content: str,
        category: MemoryCategory = MemoryCategory.LONG_TERM,
        source: MemorySource = MemorySource.OWNER,
        role: MemoryRole = MemoryRole.FACT,
        key: str | None = None,
        provenance: Provenance | None = None,
        tags: Iterable[str] = (),
        confidence: float = 1.0,
        consent: bool = True,
        expires_at: float | None = None,
        ts: float | None = None,
    ) -> MemoryItem:
        """Store owner-approved content.

        Refuses a non-owner source: untrusted material must go through
        ingest_untrusted so it is quarantined and reviewed.
        """
        if source is not MemorySource.OWNER:
            raise Refused(
                'Untrusted content must be ingested with ingest_untrusted so it is quarantined',
                code='untrusted_source_requires_ingest',
            )
        if role is MemoryRole.INSTRUCTION and not consent:
            raise Refused('An instruction requires explicit owner consent', code='instruction_requires_consent')
        if not content or not content.strip():
            raise Refused('Memory content must not be empty', code='empty_memory_content')
        stamp = self.clock() if ts is None else ts
        item = MemoryItem(
            memory_id=new_id('mem'),
            owner_id=self.owner_id,
            category=category,
            role=role,
            status=MemoryStatus.ACTIVE,
            trust=TrustLevel.TRUSTED,
            source=source,
            content=content,
            key=key,
            provenance=provenance or Provenance(origin='owner'),
            confidence=confidence,
            consent=consent,
            tags=tuple(tags),
            injection_flags=(),
            created_at=stamp,
            updated_at=stamp,
            expires_at=expires_at,
            version=1,
        )
        self._insert(item)
        self._audit('memory.stored', item, {'category': item.category.value, 'role': item.role.value})
        return item

    def ingest_untrusted(
        self,
        *,
        content: str,
        source: MemorySource,
        provenance: Provenance,
        category: MemoryCategory = MemoryCategory.LONG_TERM,
        key: str | None = None,
        tags: Iterable[str] = (),
        confidence: float = 0.5,
        expires_at: float | None = None,
        ts: float | None = None,
    ) -> MemoryItem:
        """Store untrusted material in quarantine.

        The item is always a fact: imported content can never become an instruction,
        whatever the content claims.
        """
        if source is MemorySource.OWNER:
            raise Refused(
                'Owner content must be stored with remember', code='owner_source_requires_remember'
            )
        if not content or not content.strip():
            raise Refused('Memory content must not be empty', code='empty_memory_content')
        stamp = self.clock() if ts is None else ts
        flags = tuple(scan_content(content))
        item = MemoryItem(
            memory_id=new_id('mem'),
            owner_id=self.owner_id,
            category=category,
            role=MemoryRole.FACT,
            status=MemoryStatus.QUARANTINE,
            trust=TrustLevel.UNTRUSTED,
            source=source,
            content=content,
            key=key,
            provenance=provenance,
            confidence=confidence,
            consent=False,
            tags=tuple(tags),
            injection_flags=flags,
            created_at=stamp,
            updated_at=stamp,
            expires_at=expires_at,
            version=1,
        )
        self._insert(item)
        self._audit(
            'memory.quarantined',
            item,
            {'source': source.value, 'injection_flags': list(flags)},
        )
        return item

    def set_preference(
        self,
        key: str,
        value: str,
        *,
        provenance: Provenance | None = None,
        ts: float | None = None,
    ) -> MemoryItem:
        """Store or replace one owner preference.

        A preference is an owner directive, so it is stored with the instruction role
        and is trusted. Replacing an existing preference keeps one row per key.
        """
        if not key or not key.strip():
            raise Refused('A preference needs a key', code='empty_preference_key')
        existing = self.find_by_key(key)
        if existing is not None:
            return self.correct(existing.memory_id, value, ts=ts)
        return self.remember(
            content=value,
            category=MemoryCategory.PREFERENCE,
            role=MemoryRole.INSTRUCTION,
            key=key,
            provenance=provenance or Provenance(origin='owner'),
            ts=ts,
        )

    def record_episode(
        self,
        *,
        goal: str,
        outcome: str,
        source: MemorySource = MemorySource.OWNER,
        provenance: Provenance | None = None,
        tags: Iterable[str] = (),
        ts: float | None = None,
    ) -> MemoryItem:
        """Record what happened, so the assistant can recall it later."""
        content = f'Goal: {goal}\nOutcome: {outcome}'
        if source is MemorySource.OWNER:
            return self.remember(
                content=content,
                category=MemoryCategory.EPISODIC,
                provenance=provenance or Provenance(origin='session'),
                tags=tags,
                ts=ts,
            )
        return self.ingest_untrusted(
            content=content,
            source=source,
            provenance=provenance or Provenance(origin='session'),
            category=MemoryCategory.EPISODIC,
            tags=tags,
            ts=ts,
        )

    def record_task(
        self,
        *,
        task_id: str,
        goal: str,
        outcome: str,
        source: MemorySource = MemorySource.OWNER,
        provenance: Provenance | None = None,
        ts: float | None = None,
    ) -> MemoryItem:
        """Record the history of one task."""
        content = f'Task {task_id}: {goal}\nResult: {outcome}'
        if source is MemorySource.OWNER:
            return self.remember(
                content=content,
                category=MemoryCategory.TASK,
                provenance=provenance or Provenance(origin='task', reference=task_id),
                ts=ts,
            )
        return self.ingest_untrusted(
            content=content,
            source=source,
            provenance=provenance or Provenance(origin='task', reference=task_id),
            category=MemoryCategory.TASK,
            ts=ts,
        )

    def correct(
        self,
        memory_id: str,
        content: str,
        *,
        ts: float | None = None,
    ) -> MemoryItem:
        """Replace the content of a record. The review state is not changed."""
        if not content or not content.strip():
            raise Refused('Memory content must not be empty', code='empty_memory_content')
        existing = self.get(memory_id)
        stamp = self.clock() if ts is None else ts
        flags = existing.injection_flags if existing.is_trusted else tuple(scan_content(content))
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE memory_items SET content = ?, injection_flags = ?, updated_at = ?, '
                'version = version + 1 WHERE memory_id = ? AND owner_id = ?',
                (content, _dumps(list(flags)), stamp, memory_id, self.owner_id),
            )
        if existing.category is not MemoryCategory.PRIVATE_NOTE:
            self.index.reindex_document(memory_id, content)
        item = self.get(memory_id)
        self._audit('memory.corrected', item, {'version': item.version})
        return item

    def review(
        self,
        memory_id: str,
        decision: str,
        *,
        note: str | None = None,
        ts: float | None = None,
    ) -> MemoryItem:
        """Approve or reject a quarantined record.

        Approval makes the record usable as reference data. It never turns untrusted
        content into an instruction: the trust level and the role are unchanged.
        """
        item = self.get(memory_id)
        if decision not in ('approve', 'reject'):
            raise Refused(f'Unknown review decision: {decision!r}', code='unknown_review_decision')
        stamp = self.clock() if ts is None else ts
        status = MemoryStatus.ACTIVE if decision == 'approve' else MemoryStatus.REJECTED
        with self.db.tx() as cur:
            cur.execute(
                'UPDATE memory_items SET status = ?, updated_at = ? WHERE memory_id = ? AND owner_id = ?',
                (status.value, stamp, memory_id, self.owner_id),
            )
        if decision == 'reject':
            self.index.remove_document(memory_id)
        self._audit('memory.reviewed', item, {'decision': decision, 'note': note})
        return self.get(memory_id)

    def delete(self, memory_id: str, *, ts: float | None = None) -> None:
        """Delete a record together with its chunks and its index entries."""
        item = self.get(memory_id)
        stamp = self.clock() if ts is None else ts
        with self.db.tx() as cur:
            cur.execute(
                'DELETE FROM memory_index_terms WHERE chunk_id IN '
                '(SELECT chunk_id FROM memory_chunks WHERE memory_id = ?)',
                (memory_id,),
            )
            cur.execute('DELETE FROM memory_chunks WHERE memory_id = ?', (memory_id,))
            cur.execute(
                'DELETE FROM memory_items WHERE memory_id = ? AND owner_id = ?',
                (memory_id, self.owner_id),
            )
        self._audit('memory.deleted', item, {'deleted_at': stamp})

    def purge_expired(self, *, now: float | None = None) -> int:
        """Delete expired short-term records. Returns how many were removed."""
        stamp = self.clock() if now is None else now
        rows = self.db.query(
            'SELECT memory_id FROM memory_items WHERE owner_id = ? '
            'AND expires_at IS NOT NULL AND expires_at <= ?',
            (self.owner_id, stamp),
        )
        for row in rows:
            self.delete(row['memory_id'], ts=stamp)
        return len(rows)

    def get(self, memory_id: str) -> MemoryItem:
        row = self.db.one(
            'SELECT * FROM memory_items WHERE memory_id = ? AND owner_id = ?',
            (memory_id, self.owner_id),
        )
        if row is None:
            raise NotFound(f'Unknown memory item: {memory_id}')
        return self._row_to_item(row)

    def find_by_key(self, key: str) -> MemoryItem | None:
        row = self.db.one(
            'SELECT * FROM memory_items WHERE key = ? AND owner_id = ?',
            (key, self.owner_id),
        )
        return None if row is None else self._row_to_item(row)

    def list_items(
        self,
        *,
        category: MemoryCategory | None = None,
        status: MemoryStatus | None = None,
        trust: TrustLevel | None = None,
        source: MemorySource | None = None,
        role: MemoryRole | None = None,
        text_contains: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MemoryItem]:
        """List records newest first, with optional filters."""
        clauses: list[str] = []
        params: list[Any] = []
        for column, value in (
            ('category', category),
            ('status', status),
            ('trust', trust),
            ('source', source),
            ('role', role),
        ):
            if value is not None:
                clauses.append(f'{column} = ?')
                params.append(value.value if hasattr(value, 'value') else value)
        clauses.append('owner_id = ?')
        params.append(self.owner_id)
        if text_contains:
            clauses.append('instr(lower(content), lower(?)) > 0')
            params.append(text_contains)
        where = f' WHERE {" AND ".join(clauses)}'
        params.extend([limit, offset])
        rows = self.db.query(
            f'SELECT * FROM memory_items{where} ORDER BY created_at DESC, memory_id LIMIT ? OFFSET ?',
            tuple(params),
        )
        return [self._row_to_item(row) for row in rows]

    def get_many(self, memory_ids: Iterable[str]) -> dict[str, MemoryItem]:
        """Load several records in one query."""
        ids = list(memory_ids)
        if not ids:
            return {}
        marks = ', '.join('?' * len(ids))
        rows = self.db.query(
            f'SELECT * FROM memory_items WHERE owner_id = ? AND memory_id IN ({marks})',
            (self.owner_id, *ids),
        )
        return {row['memory_id']: self._row_to_item(row) for row in rows}

    def counts(self) -> dict[str, int]:
        """Counts for the HUD."""
        return {
            'total': int(self.db.scalar('SELECT COUNT(*) FROM memory_items') or 0),
            'active': int(
                self.db.scalar("SELECT COUNT(*) FROM memory_items WHERE status = 'active'") or 0
            ),
            'quarantine': int(
                self.db.scalar("SELECT COUNT(*) FROM memory_items WHERE status = 'quarantine'") or 0
            ),
            'rejected': int(
                self.db.scalar("SELECT COUNT(*) FROM memory_items WHERE status = 'rejected'") or 0
            ),
            'trusted': int(self.db.scalar("SELECT COUNT(*) FROM memory_items WHERE trust = 'trusted'") or 0),
            'untrusted': int(
                self.db.scalar("SELECT COUNT(*) FROM memory_items WHERE trust = 'untrusted'") or 0
            ),
            'chunks': self.index.chunk_count(),
            'index_terms': self.index.term_count(),
        }

    def export(
        self,
        *,
        categories: Iterable[MemoryCategory] | None = None,
    ) -> dict[str, Any]:
        """Export the memory store for the owner. Redacted, because it may be shown."""
        wanted = {category.value for category in categories} if categories else None
        items = self.list_items(limit=1000)
        if wanted is not None:
            items = [item for item in items if item.category.value in wanted]
        return {
            'schema': 'jarvis.memory.export.v1',
            'exported_at': self.clock(),
            'count': len(items),
            'items': [
                {**item.model_dump(mode='json'), 'content': redact_text(item.content)}
                for item in items
            ],
        }

    def _insert(self, item: MemoryItem) -> None:
        values = (
            item.memory_id,
            item.owner_id,
            item.category.value,
            item.role.value,
            item.status.value,
            item.trust.value,
            item.source.value,
            item.content,
            item.key,
            _dumps(item.provenance.model_dump(mode='json')),
            item.confidence,
            1 if item.consent else 0,
            _dumps(list(item.tags)),
            _dumps(list(item.injection_flags)),
            item.created_at,
            item.updated_at,
            item.expires_at,
            item.version,
        )
        with self.db.tx() as cur:
            cur.execute(
                f'INSERT INTO memory_items ({", ".join(_COLUMNS)}) '
                f'VALUES ({", ".join("?" * len(_COLUMNS))})',
                values,
            )
        if item.category is not MemoryCategory.PRIVATE_NOTE:
            self.index.index_document(item.memory_id, item.content)

    def _audit(self, event: str, item: MemoryItem, metadata: dict[str, Any]) -> None:
        if self.audit is None:
            return
        self.audit.append(
            event=event,
            actor=self.actor,
            metadata={
                'memory_id': item.memory_id,
                'category': item.category.value,
                'trust': item.trust.value,
                'status': item.status.value,
                **metadata,
            },
        )

    @staticmethod
    def _row_to_item(row: Any) -> MemoryItem:
        return MemoryItem(
            memory_id=row['memory_id'],
            owner_id=row['owner_id'],
            category=MemoryCategory(row['category']),
            role=MemoryRole(row['role']),
            status=MemoryStatus(row['status']),
            trust=TrustLevel(row['trust']),
            source=MemorySource(row['source']),
            content=row['content'],
            key=row['key'],
            provenance=Provenance.model_validate(json.loads(row['provenance'] or '{}')),
            confidence=float(row['confidence']),
            consent=bool(row['consent']),
            tags=tuple(json.loads(row['tags'] or '[]')),
            injection_flags=tuple(json.loads(row['injection_flags'] or '[]')),
            created_at=float(row['created_at']),
            updated_at=float(row['updated_at']),
            expires_at=None if row['expires_at'] is None else float(row['expires_at']),
            version=int(row['version']),
        )


__all__ = ['MemoryStore']
