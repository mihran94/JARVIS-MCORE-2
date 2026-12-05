"""Deterministic text handling for the local retrieval index.

Tokenisation, stop words and chunking are pure functions of their input: the same
document always produces the same chunks and the same terms, so retrieval results are
reproducible across restarts and across machines.
"""

from __future__ import annotations

import re

#: Words that carry no retrieval signal. Deliberately small and fixed.
STOPWORDS = frozenset(
    {
        'a', 'an', 'and', 'are', 'as', 'at', 'be', 'been', 'but', 'by', 'can', 'did', 'do',
        'does', 'for', 'from', 'had', 'has', 'have', 'he', 'her', 'his', 'how', 'i', 'if',
        'in', 'into', 'is', 'it', 'its', 'may', 'me', 'my', 'no', 'not', 'of', 'on', 'or',
        'our', 'out', 'she', 'so', 'than', 'that', 'the', 'their', 'them', 'then', 'there',
        'these', 'they', 'this', 'to', 'up', 'was', 'we', 'were', 'what', 'when', 'which',
        'who', 'will', 'with', 'would', 'you', 'your',
    }
)

_TOKEN = re.compile(r"[a-z0-9][a-z0-9'_-]*")
_PARAGRAPH = re.compile(r'\n\s*\n')
_SENTENCE = re.compile(r'(?<=[.!?])\s+')

#: Default chunk geometry. A chunk is small enough to quote in a prompt and large
#: enough to carry a paragraph of meaning.
DEFAULT_CHUNK_CHARS = 900
DEFAULT_CHUNK_OVERLAP = 120


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens with stop words and single characters removed."""
    if not text:
        return []
    return [token for token in _TOKEN.findall(text.lower()) if len(token) > 1 and token not in STOPWORDS]


def term_frequencies(tokens: list[str]) -> dict[str, int]:
    """Count terms."""
    counts: dict[str, int] = {}
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    return counts


def _split_long_unit(unit: str, max_chars: int) -> tuple[str, str]:
    """Cut one unit at the last sentence boundary that fits, else at the hard limit."""
    window = unit[:max_chars]
    cut = window.rfind('. ')
    if cut > max_chars // 2:
        return unit[: cut + 1], unit[cut + 1 :].lstrip()
    return window, unit[max_chars:]


def chunk_text(
    text: str,
    *,
    max_chars: int = DEFAULT_CHUNK_CHARS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[str]:
    """Split text into overlapping chunks of at most max_chars characters.

    Paragraph boundaries are preferred; a long paragraph is cut at a sentence
    boundary. The tail of the previous chunk is repeated so a sentence that spans a
    boundary is still retrievable from either side.
    """
    if max_chars < 64:
        raise ValueError('max_chars must be at least 64')
    body = text.strip()
    if not body:
        return []
    units: list[str] = []
    for paragraph in _PARAGRAPH.split(body):
        cleaned = paragraph.strip()
        if not cleaned:
            continue
        while len(cleaned) > max_chars:
            head, cleaned = _split_long_unit(cleaned, max_chars)
            units.append(head.strip())
        if cleaned:
            units.append(cleaned)

    chunks: list[str] = []
    buffer = ''
    for unit in units:
        candidate = unit if not buffer else f'{buffer}\n\n{unit}'
        if len(candidate) <= max_chars:
            buffer = candidate
            continue
        chunks.append(buffer)
        tail = buffer[-overlap:] if overlap > 0 else ''
        buffer = f'{tail}\n\n{unit}' if tail else unit
    if buffer.strip():
        chunks.append(buffer.strip())
    return chunks


def summarise_sentences(text: str, *, limit: int = 2) -> str:
    """Return the first limit sentences of a text, for a short snippet."""
    parts = [part.strip() for part in _SENTENCE.split(text.strip()) if part.strip()]
    return ' '.join(parts[:limit])


__all__ = [
    'DEFAULT_CHUNK_CHARS',
    'DEFAULT_CHUNK_OVERLAP',
    'STOPWORDS',
    'chunk_text',
    'summarise_sentences',
    'term_frequencies',
    'tokenize',
]
