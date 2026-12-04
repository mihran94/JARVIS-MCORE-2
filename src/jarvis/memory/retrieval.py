"""Retrieval over the memory store.

The retriever turns a query into scored memory items. It is the only supported way
to read memory back, and it applies the same trust rules as the prompt builder:
quarantined and rejected records are invisible unless they are explicitly requested
for review.
"""

from __future__ import annotations

from ..core.clock import now as clock_now
from .index import KnowledgeIndex
from .models import MemorySource, MemoryStatus, RetrievalHit, TrustLevel
from .store import MemoryStore


class MemoryRetriever:
    """Scores queries against the local index and returns memory records."""

    def __init__(self, store: MemoryStore, index: KnowledgeIndex | None = None):
        self.store = store
        self.index = index if index is not None else store.index

    def search(
        self,
        query: str,
        *,
        limit: int = 5,
        include_untrusted: bool = False,
        statuses: tuple[MemoryStatus, ...] = (MemoryStatus.ACTIVE,),
        now: float | None = None,
    ) -> list[RetrievalHit]:
        """Return the best matching records for a query.

        Untrusted content is excluded unless include_untrusted is set, and only then
        does it appear with its trust level intact so the caller can decide what to do
        with it.
        """
        if limit <= 0:
            return []
        status_values = tuple(status.value for status in statuses)
        hits = self.index.search(
            query,
            limit=limit * 4,
            statuses=status_values,
            include_untrusted=include_untrusted,
            now=now,
            owner_id=self.store.owner_id,
        )
        if not hits:
            return []
        items = self.store.get_many({hit.memory_id for hit in hits})
        results: list[RetrievalHit] = []
        for hit in hits:
            item = items.get(hit.memory_id)
            if item is None:
                continue
            results.append(
                RetrievalHit(
                    chunk_id=hit.chunk_id,
                    memory_id=hit.memory_id,
                    score=hit.score,
                    text=hit.text,
                    matched_terms=hit.matched_terms,
                    category=item.category,
                    source=item.source,
                    trust=item.trust,
                    reference=item.provenance.reference,
                )
            )
        results.sort(key=lambda hit: (-hit.score, hit.chunk_id))
        return results[:limit]

    def search_items(
        self,
        query: str,
        *,
        limit: int = 5,
        include_untrusted: bool = False,
        now: float | None = None,
    ) -> list[tuple[RetrievalHit, object]]:
        """Return the scored hits together with their memory records."""
        hits = self.search(
            query, limit=limit, include_untrusted=include_untrusted, now=now
        )
        items = self.store.get_many({hit.memory_id for hit in hits})
        return [(hit, items[hit.memory_id]) for hit in hits if hit.memory_id in items]

    def related_preferences(self, *, now: float | None = None) -> list[object]:
        """Every active owner preference, oldest first."""
        items = self.store.list_items(
            category=None,
            status=MemoryStatus.ACTIVE,
            trust=TrustLevel.TRUSTED,
            limit=100,
        )
        preferences = [
            item
            for item in items
            if item.category.value == 'preference' and item.role.value == 'instruction'
        ]
        preferences.sort(key=lambda item: (item.created_at, item.memory_id))
        return preferences

    def purge_expired(self, *, now: float | None = None) -> int:
        """Remove expired short-term records. Returns how many were removed."""
        stamp = clock_now() if now is None else now
        return self.store.purge_expired(now=stamp)


__all__ = ['MemoryRetriever', 'MemorySource', 'RetrievalHit']
