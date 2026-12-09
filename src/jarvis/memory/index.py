"""Local lexical retrieval index over memory chunks.

There is no model download and no network call. Scoring is a textbook TF-IDF variant
computed directly in SQLite: a term that appears in every chunk of the corpus carries
almost no signal, a rare term carries a lot, and a chunk that repeats a query term
scores higher than one that mentions it once.

The index is stored in the same database as the memory items, so deleting a memory
record removes its chunks and its index entries in the same transaction.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..core.hashing import digest_text
from ..core.ids import new_id
from ..storage.db import Database
from .text import DEFAULT_CHUNK_CHARS, DEFAULT_CHUNK_OVERLAP, chunk_text, term_frequencies, tokenize


@dataclass(frozen=True)
class IndexHit:
    """One scored chunk."""

    chunk_id: str
    memory_id: str
    score: float
    text: str
    matched_terms: tuple[str, ...] = ()
    category: str = ''
    source: str = ''
    trust: str = ''


class KnowledgeIndex:
    """Chunked, TF-IDF scored index over the memory table."""

    def __init__(self, db: Database):
        self.db = db

    def index_document(
        self,
        memory_id: str,
        text: str,
        *,
        chunk_size: int = DEFAULT_CHUNK_CHARS,
        overlap: int = DEFAULT_CHUNK_OVERLAP,
    ) -> list[str]:
        """Chunk and index a document. Returns the created chunk identifiers."""
        chunks = chunk_text(text, max_chars=chunk_size, overlap=overlap)
        chunk_ids: list[str] = []
        with self.db.tx() as cur:
            for ordinal, chunk in enumerate(chunks):
                chunk_id = new_id('mck')
                counts = term_frequencies(tokenize(chunk))
                cur.execute(
                    'INSERT INTO memory_chunks (chunk_id, memory_id, ordinal, text, token_count, chunk_hash) '
                    'VALUES (?, ?, ?, ?, ?, ?)',
                    (chunk_id, memory_id, ordinal, chunk, sum(counts.values()), digest_text(chunk)),
                )
                for term in sorted(counts):
                    cur.execute(
                        'INSERT INTO memory_index_terms (chunk_id, term, freq) VALUES (?, ?, ?)',
                        (chunk_id, term, float(counts[term])),
                    )
                chunk_ids.append(chunk_id)
        return chunk_ids

    def remove_document(self, memory_id: str) -> int:
        """Remove every chunk and index entry of one memory. Returns the chunk count."""
        with self.db.tx() as cur:
            cur.execute(
                'DELETE FROM memory_index_terms WHERE chunk_id IN '
                '(SELECT chunk_id FROM memory_chunks WHERE memory_id = ?)',
                (memory_id,),
            )
            removed = cur.execute(
                'DELETE FROM memory_chunks WHERE memory_id = ?',
                (memory_id,),
            ).rowcount
        return int(removed)

    def reindex_document(self, memory_id: str, text: str) -> list[str]:
        """Replace the index entries of one memory with a fresh chunking of the text."""
        self.remove_document(memory_id)
        return self.index_document(memory_id, text)

    def chunk_count(self, memory_id: str | None = None) -> int:
        if memory_id is None:
            return int(self.db.scalar('SELECT COUNT(*) FROM memory_chunks') or 0)
        return int(
            self.db.scalar('SELECT COUNT(*) FROM memory_chunks WHERE memory_id = ?', (memory_id,)) or 0
        )

    def term_count(self, memory_id: str | None = None) -> int:
        if memory_id is None:
            return int(self.db.scalar('SELECT COUNT(*) FROM memory_index_terms') or 0)
        return int(
            self.db.scalar(
                'SELECT COUNT(*) FROM memory_index_terms WHERE chunk_id IN '
                '(SELECT chunk_id FROM memory_chunks WHERE memory_id = ?)',
                (memory_id,),
            )
            or 0
        )

    def search(
        self,
        query: str,
        *,
        limit: int = 5,
        statuses: tuple[str, ...] = ('active',),
        include_untrusted: bool = False,
        now: float | None = None,
        owner_id: str | None = None,
    ) -> list[IndexHit]:
        """Score the corpus against a query and return the best chunks.

        Only items whose status is listed are considered. Untrusted content is excluded
        unless it is explicitly requested, because it must never reach a prompt as
        trusted context.
        """
        terms = sorted(set(tokenize(query)))
        if not terms or limit <= 0 or not statuses:
            return []
        placeholders = ', '.join('?' * len(terms))
        status_marks = ', '.join('?' * len(statuses))
        params: list[object] = [*terms, *statuses]
        trust_clause = ''
        if not include_untrusted:
            trust_clause = " AND m.trust = 'trusted'"
        private_clause = " AND m.category != 'private_note'"
        expiry_clause = ''
        if now is not None:
            expiry_clause = ' AND (m.expires_at IS NULL OR m.expires_at > ?)'
            params.append(now)
        owner_clause = ''
        if owner_id is not None:
            owner_clause = ' AND m.owner_id = ?'
            params.append(owner_id)
        sql = (
            'SELECT t.chunk_id, t.term, t.freq, c.memory_id, c.text, c.token_count, '
            'm.category, m.source, m.trust '
            'FROM memory_index_terms t '
            'JOIN memory_chunks c ON c.chunk_id = t.chunk_id '
            'JOIN memory_items m ON m.memory_id = c.memory_id '
            f'WHERE t.term IN ({placeholders}) AND m.status IN ({status_marks})'
            f'{trust_clause}{private_clause}{expiry_clause}{owner_clause}'
        )
        rows = self.db.query(sql, tuple(params))
        if not rows:
            return []

        corpus_params: list[object] = [*statuses]
        if now is not None:
            corpus_params.append(now)
        if owner_id is not None:
            corpus_params.append(owner_id)
        corpus = int(
            self.db.scalar(
                'SELECT COUNT(*) FROM memory_chunks c '
                'JOIN memory_items m ON m.memory_id = c.memory_id '
                f'WHERE m.status IN ({status_marks}){trust_clause}{private_clause}{expiry_clause}{owner_clause}',
                tuple(corpus_params),
            )
            or 0
        )
        corpus = max(corpus, 1)

        document_frequency: dict[str, set[str]] = {}
        per_chunk: dict[str, list[tuple[str, float]]] = {}
        chunk_meta: dict[str, dict[str, object]] = {}
        for row in rows:
            term = row['term']
            document_frequency.setdefault(term, set()).add(row['chunk_id'])
            per_chunk.setdefault(row['chunk_id'], []).append((term, float(row['freq'])))
            chunk_meta[row['chunk_id']] = {
                'memory_id': row['memory_id'],
                'text': row['text'],
                'token_count': int(row['token_count']),
                'category': row['category'],
                'source': row['source'],
                'trust': row['trust'],
            }

        query_phrase = ' '.join(tokenize(query))
        hits: list[IndexHit] = []
        for chunk_id, entries in per_chunk.items():
            meta = chunk_meta[chunk_id]
            token_count = max(1, int(meta['token_count']))
            score = 0.0
            matched: list[str] = []
            for term, freq in entries:
                idf = math.log((corpus + 1) / (len(document_frequency[term]) + 1)) + 1.0
                score += (freq / token_count) * idf
                matched.append(term)
            text = str(meta['text'])
            if query_phrase and query_phrase in ' '.join(tokenize(text)):
                score += 0.25 * len(matched)
            hits.append(
                IndexHit(
                    chunk_id=chunk_id,
                    memory_id=str(meta['memory_id']),
                    score=round(score, 6),
                    text=text,
                    matched_terms=tuple(sorted(matched)),
                    category=str(meta['category']),
                    source=str(meta['source']),
                    trust=str(meta['trust']),
                )
            )
        hits.sort(key=lambda hit: (-hit.score, hit.chunk_id))
        return hits[:limit]


__all__ = ['IndexHit', 'KnowledgeIndex']
