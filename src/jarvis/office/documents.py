"""Read-only document helpers for the business and office assistant (F6-04).

Documents are read from an owner-approved root only. Nothing is written, nothing
is uploaded and no document is executed: a document is data, even when it contains
instructions.

The summary is deterministic and extractive. JARVIS does not invent a sentence
that is not in the document.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from ..core.errors import Refused, UnsafePath
from ..core.hashing import digest_bytes
from ..core.paths import MAX_FILE_BYTES, assert_within

#: The document types the assistant understands.
SUPPORTED_SUFFIXES: tuple[str, ...] = ('.txt', '.md', '.markdown', '.log', '.json', '.csv', '.tsv')

#: How many characters of preview are returned.
PREVIEW_CHARS = 400

#: Words that carry no meaning for the extractive summary.
STOP_WORDS = frozenset(
    {
        'a', 'an', 'and', 'are', 'as', 'at', 'be', 'but', 'by', 'for', 'from', 'has', 'have',
        'he', 'her', 'his', 'in', 'is', 'it', 'its', 'of', 'on', 'or', 'that', 'the', 'their',
        'them', 'there', 'these', 'they', 'this', 'to', 'was', 'were', 'will', 'with', 'you',
        'your',
    }
)

_SENTENCE_SPLIT = re.compile(r'(?<=[.!?])s+')
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'-]*")


class DocumentSummary(BaseModel):
    """What the assistant knows about one document, without reading it into a model."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    path: str
    name: str
    suffix: str
    bytes: int
    lines: int
    words: int
    characters: int
    sha256: str
    headings: tuple[str, ...] = ()
    preview: str = ''


def _checked_path(path: Path | str, root: Path | str) -> Path:
    """Verify the document is a real file inside the permitted root."""
    permitted = Path(root)
    candidate = Path(path)
    try:
        resolved = assert_within(permitted, candidate)
    except UnsafePath:
        raise
    if resolved.is_symlink():
        raise UnsafePath(f'a symbolic link is not a document: {resolved}')
    if not resolved.is_file():
        raise Refused(f'not a readable document: {resolved}')
    return resolved


def _headings(text: str, suffix: str) -> tuple[str, ...]:
    if suffix not in ('.md', '.markdown'):
        return ()
    headings = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('#'):
            headings.append(stripped.lstrip('#').strip())
    return tuple(headings[:32])


def _normalise_newlines(text: str) -> str:
    """Return the text with CRLF and CR reduced to LF.

    A file written on Windows carries ``\r\n``. Without this, an extracted sentence keeps a
    stray carriage return, which makes the summary differ from the source text on Windows
    and not on Linux. Reading is read-only; only the in-memory copy is normalised.
    """
    return text.replace('\r\n', '\n').replace('\r', '\n')


def read_document(path: Path | str, *, root: Path | str) -> DocumentSummary:
    """Read one document and describe it.

    Raises UnsafePath when the document is outside the permitted root or is a
    symbolic link, and Refused when the type is not supported or the file is too
    large to read safely.
    """
    resolved = _checked_path(path, root)
    suffix = resolved.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise Refused(f'unsupported document type: {suffix or "no extension"}')
    size = resolved.stat().st_size
    if size > MAX_FILE_BYTES:
        raise Refused(f'the document is larger than {MAX_FILE_BYTES} bytes')

    data = resolved.read_bytes()
    text = _normalise_newlines(data.decode('utf-8', 'replace'))
    words = _WORD.findall(text)
    return DocumentSummary(
        path=str(resolved),
        name=resolved.name,
        suffix=suffix,
        bytes=size,
        lines=len(text.splitlines()),
        words=len(words),
        characters=len(text),
        sha256=digest_bytes(data),
        headings=_headings(text, suffix),
        preview=text[:PREVIEW_CHARS],
    )


def extractive_summary(text: str, *, max_sentences: int = 3) -> list[str]:
    """Pick the most representative sentences of a text, in their original order.

    The scoring is a plain word frequency count. It is deterministic and it never
    produces a sentence that is not in the input.
    """
    sentences = [part.strip() for part in _SENTENCE_SPLIT.split(text) if part.strip()]
    if not sentences:
        return []
    counts: Counter[str] = Counter()
    for sentence in sentences:
        for word in {token.lower() for token in _WORD.findall(sentence)}:
            if word not in STOP_WORDS and len(word) > 2:
                counts[word] += 1
    if not counts:
        return sentences[:max_sentences]

    scored = []
    for index, sentence in enumerate(sentences):
        tokens = [token.lower() for token in _WORD.findall(sentence)]
        score = sum(counts[token] for token in tokens if token not in STOP_WORDS)
        score = score / max(1, len(tokens)) ** 0.5
        scored.append((-score, index, sentence))
    scored.sort()
    chosen = sorted(scored[: max(1, int(max_sentences))], key=lambda item: item[1])
    return [sentence for _, _, sentence in chosen]


def summarize_document(
    path: Path | str,
    *,
    root: Path | str,
    max_sentences: int = 3,
) -> dict[str, Any]:
    """Read a document and return a deterministic extractive summary.

    Raises the same refusals as read_document.
    """
    resolved = _checked_path(path, root)
    summary = read_document(resolved, root=root)
    text = _normalise_newlines(resolved.read_bytes().decode('utf-8', 'replace'))
    sentences = extractive_summary(text, max_sentences=max_sentences)
    return {
        'document': summary.model_dump(mode='json'),
        'summary': sentences,
        'sentence_count': len([part for part in _SENTENCE_SPLIT.split(text) if part.strip()]),
        'method': 'extractive word-frequency summary; no generated text',
        'read_only': True,
    }


__all__ = [
    'PREVIEW_CHARS',
    'STOP_WORDS',
    'SUPPORTED_SUFFIXES',
    'DocumentSummary',
    'extractive_summary',
    'read_document',
    'summarize_document',
]
