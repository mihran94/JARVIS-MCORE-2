"""The memory service: one object the application wires in.

It owns the store, the retrieval index, the retriever and the workflow registry, and
it reports an honest capability status for the HUD and the API.
"""

from __future__ import annotations

from collections.abc import Callable

from ..audit.log import AuditLog
from ..core.clock import now as clock_now
from ..core.errors import Refused
from ..core.hashing import digest_text
from ..storage.db import Database
from . import schema
from .models import (
    CapabilityStatus,
    MemoryCategory,
    MemoryItem,
    MemoryRole,
    MemorySource,
    MemoryStatus,
    Provenance,
    RetrievalHit,
    TrustLevel,
)
from .prompt import MAX_CONTEXT_BYTES, PromptContext, build_prompt_context
from .retrieval import MemoryRetriever
from .store import MemoryStore
from .workflows import WorkflowRegistry


class MemoryService:
    """Owner-controlled memory with retrieval, review and workflow learning."""

    def __init__(
        self,
        db: Database,
        *,
        audit: AuditLog | None = None,
        owner_id: str = 'local-owner',
        clock: Callable[[], float] = clock_now,
    ):
        schema.apply(db.conn)
        self.db = db
        self.owner_id = owner_id
        self.clock = clock
        self.store = MemoryStore(db, audit=audit, actor=owner_id, clock=clock, owner_id=owner_id)
        self.index = self.store.index
        self.retriever = MemoryRetriever(self.store, self.index)
        self.workflows = WorkflowRegistry(db, audit=audit, actor=owner_id, clock=clock)

    # ------------------------------------------------------------------ writing
    def remember(
        self,
        content: str,
        *,
        category: MemoryCategory = MemoryCategory.LONG_TERM,
        role: MemoryRole = MemoryRole.FACT,
        key: str | None = None,
        tags: tuple[str, ...] = (),
        expires_at: float | None = None,
    ) -> MemoryItem:
        """Store owner-approved content."""
        return self.store.remember(
            content=content,
            category=category,
            role=role,
            key=key,
            tags=tags,
            expires_at=expires_at,
        )

    def set_preference(self, key: str, value: str) -> MemoryItem:
        """Store or replace one owner preference."""
        return self.store.set_preference(key, value)

    def ingest_document(
        self,
        text: str,
        *,
        origin: str,
        reference: str | None = None,
        source: MemorySource = MemorySource.DOCUMENT,
        category: MemoryCategory = MemoryCategory.LONG_TERM,
        url: str | None = None,
    ) -> MemoryItem:
        """Import a document into the knowledge base.

        The document is stored as untrusted data in quarantine with its provenance.
        The owner reviews it before it becomes usable, and it can never become an
        instruction.
        """
        if source is MemorySource.OWNER:
            raise Refused(
                'Owner content must be stored with remember', code='owner_source_requires_remember'
            )
        provenance = Provenance(
            origin=origin,
            reference=reference,
            url=url,
            checksum=digest_text(text),
            retrieved_at=self.clock(),
        )
        return self.store.ingest_untrusted(
            content=text,
            source=source,
            provenance=provenance,
            category=category,
        )

    # ------------------------------------------------------------------ reading
    def preferences(self) -> dict[str, str]:
        """Return the owner's active, trusted preferences as ``{key: value}``.

        Only items the owner has accepted may influence planning. A quarantined or
        untrusted item — for example one ingested from a document, a web page or a
        provider reply — is excluded by construction, so a poisoned memory cannot
        change a plan.
        """
        items = self.store.list_items(
            category=MemoryCategory.PREFERENCE,
            status=MemoryStatus.ACTIVE,
            trust=TrustLevel.TRUSTED,
            limit=200,
        )
        return {item.key: item.content for item in items if item.key}

    def retrieve(
        self,
        query: str,
        *,
        limit: int = 5,
        include_untrusted: bool = False,
        statuses: tuple[MemoryStatus, ...] = (MemoryStatus.ACTIVE,),
    ) -> list[RetrievalHit]:
        """Search the knowledge base."""
        return self.retriever.search(
            query,
            limit=limit,
            include_untrusted=include_untrusted,
            statuses=statuses,
            now=self.clock(),
        )

    def build_context(
        self,
        query: str = '',
        *,
        max_bytes: int | None = None,
        include_untrusted: bool = False,
    ) -> PromptContext:
        """Assemble a bounded prompt context."""
        return build_prompt_context(
            self.store,
            self.retriever,
            query,
            max_bytes=MAX_CONTEXT_BYTES if max_bytes is None else max_bytes,
            include_untrusted=include_untrusted,
            now=self.clock(),
        )

    # ------------------------------------------------------------------ reports
    def capability_report(self) -> dict:
        """Honest per-capability status for the HUD and the API."""
        counts = self.store.counts()
        workflow_counts = self.workflows.counts()
        quarantine = counts['quarantine']
        return {
            'package': 'memory',
            'phase': 'phase4',
            'owner_id': self.owner_id,
            'schema_version': schema.current_version(self.db.conn),
            'capabilities': {
                'short_term_memory': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Session-scoped records with an expiry, purged by purge_expired.',
                },
                'long_term_memory': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Owner-approved durable records in SQLite.',
                },
                'personal_preferences': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'One row per preference key, replaceable by the owner.',
                },
                'episodic_memory': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Goal and outcome records for past sessions.',
                },
                'task_memory': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Task history keyed by task id.',
                },
                'workflow_memory': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Candidates are stored; only owner-approved workflows are reusable.',
                },
                'document_knowledge_base': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Imported documents are chunked and indexed with their provenance.',
                },
                'rag_retrieval': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Local TF-IDF retrieval. No model download and no network call.',
                },
                'owner_review_and_correction': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Inspect, correct, approve, reject and delete any record.',
                },
                'memory_deletion': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Deletion removes the record, its chunks and its index entries.',
                },
                'memory_export': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Redacted export of the memory store for the owner.',
                },
                'poisoning_protection': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': (
                        'Untrusted content is quarantined, never stored as an instruction, and '
                        'instruction-shaped text is never replayed into a prompt.'
                    ),
                    'quarantined_records': quarantine,
                },
                'prompt_generation': {
                    'status': CapabilityStatus.AVAILABLE.value,
                    'detail': 'Bounded, redacted context with a hard byte ceiling.',
                },
                'workflow_learning': {
                    'status': CapabilityStatus.PARTIAL.value,
                    'detail': 'Approval is an explicit owner action; nothing is auto-approved.',
                    'candidates': workflow_counts.get('candidate', 0),
                    'approved': workflow_counts.get('approved', 0),
                },
            },
            'counts': counts,
        }


def build_memory_service(
    db: Database,
    *,
    audit: AuditLog | None = None,
    owner_id: str = 'local-owner',
    clock: Callable[[], float] = clock_now,
) -> MemoryService:
    """Build the memory service and apply its schema. The only wiring entry point."""
    return MemoryService(db, audit=audit, owner_id=owner_id, clock=clock)


__all__ = ['MemoryService', 'build_memory_service', 'TrustLevel']
