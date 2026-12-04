"""Originality and copyright checks (CRE-01 / F5-05).

The check compares the studio's own text against a corpus the owner supplies. A
similarity above the threshold is a refusal: the bundle may not progress until the
owner supplies an original text or an appropriate licence.

Provenance is recorded for every hit, so the refusal explains *what* matched and
under which licence.
"""

from __future__ import annotations

import re

from ..core.clock import now
from .models import (
    CopyrightFinding,
    CopyrightReport,
    CorpusEntry,
    LicenseKind,
    ProvenanceRecord,
)

#: The default similarity above which a text is refused.
DEFAULT_THRESHOLD = 0.6

#: The number of words in a shingle.
SHINGLE_SIZE = 5

#: A verbatim run of this many words is treated as a full match.
PHRASE_WORDS = 6

_WORD_RE = re.compile(r'[\w]+', re.UNICODE)


def _words(text: str) -> list[str]:
    """The lower-cased words of a text."""
    return [word.lower() for word in _WORD_RE.findall(text)]


def shingles(text: str, *, size: int = SHINGLE_SIZE) -> set[str]:
    """The set of word shingles of a text."""
    words = _words(text)
    if len(words) < size:
        return {' '.join(words)} if words else set()
    return {' '.join(words[index : index + size]) for index in range(len(words) - size + 1)}


def similarity(text: str, other: str, *, size: int = SHINGLE_SIZE) -> float:
    """How much of 'text' appears in 'other', between 0.0 and 1.0.

    A verbatim run of PHRASE_WORDS words scores 1.0, because a copied passage is a
    copy whatever else is around it.
    """
    text_words = _words(text)
    other_words = _words(other)
    if not text_words or not other_words:
        return 0.0

    other_set = set(other_words)
    run = 0
    longest = 0
    for word in text_words:
        if word in other_set:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    if longest >= PHRASE_WORDS:
        return 1.0

    source = shingles(text, size=size)
    if not source:
        return 0.0
    shared = source & shingles(other, size=size)
    return round(len(shared) / len(source), 4)


def matched_phrases(text: str, other: str, *, size: int = SHINGLE_SIZE) -> tuple[str, ...]:
    """The shingles of 'text' that also occur in 'other'."""
    shared = sorted(shingles(text, size=size) & shingles(other, size=size))
    return tuple(shared[:5])


def check_originality(
    text: str,
    corpus: tuple[CorpusEntry, ...],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    clock=now,
) -> CopyrightReport:
    """Compare a text against a corpus and report every similarity above the threshold.

    The report is ok when nothing matched. A caller must refuse to progress when it
    is not.
    """
    findings: list[CopyrightFinding] = []
    provenance: list[ProvenanceRecord] = []
    highest = 0.0

    for entry in corpus:
        score = similarity(text, entry.text)
        highest = max(highest, score)
        if score < threshold:
            continue
        findings.append(
            CopyrightFinding(
                corpus_id=entry.corpus_id,
                source=entry.source,
                license=entry.license,
                similarity=score,
                matched_phrases=matched_phrases(text, entry.text),
            )
        )
        provenance.append(
            ProvenanceRecord(
                provider_id='corpus',
                source=entry.source,
                license=entry.license,
                notes=f'similarity {score:.2f} against corpus entry {entry.corpus_id}',
            )
        )

    return CopyrightReport(
        ok=not findings,
        threshold=threshold,
        max_similarity=round(highest, 4),
        findings=tuple(findings),
        provenance=tuple(provenance),
        checked_at=clock(),
    )


def default_corpus_entry(corpus_id: str, text: str, source: str) -> CorpusEntry:
    """Build a corpus entry with the default unknown licence."""
    return CorpusEntry(corpus_id=corpus_id, text=text, source=source, license=LicenseKind.UNKNOWN)
