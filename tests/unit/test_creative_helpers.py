"""Shared builders for the Creative Studio tests.

This module holds no tests. It only provides deterministic builders and a clock the
tests can move by hand, so every assertion is reproducible.
"""

from __future__ import annotations

from typing import Any

from jarvis.creative.models import (
    CharacterSpec,
    ConsistencyRecord,
    CorpusEntry,
    CreativeBrief,
    LocationSpec,
)


class FixedClock:
    """A clock that only moves when the test moves it."""

    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float = 1.0) -> float:
        """Move the clock forward and return the new time."""
        self.value += seconds
        return self.value


def sample_brief(**overrides: Any) -> CreativeBrief:
    """A brief the tests can vary."""
    payload: dict[str, Any] = {
        'topic': 'measuring developer time',
        'audience': 'engineering leads',
        'tone': 'informative',
        'target_duration_seconds': 60.0,
    }
    payload.update(overrides)
    return CreativeBrief(**payload)


def sample_consistency() -> ConsistencyRecord:
    """A record with one character and one location."""
    return ConsistencyRecord(
        characters={
            'ana': CharacterSpec(
                character_id='ana',
                name='Ana',
                appearance=('short dark hair', 'green eyes'),
                wardrobe=('charcoal jacket',),
                palette=('charcoal', 'amber'),
            )
        },
        locations={
            'lab': LocationSpec(
                location_id='lab',
                name='The measurement lab',
                environment=('whiteboards', 'long bench'),
                time_of_day='morning',
                weather='overcast',
            )
        },
    )


def sample_corpus() -> tuple[CorpusEntry, ...]:
    """A corpus that does not match the studio's own writing."""
    return (
        CorpusEntry(
            corpus_id='published-article-1',
            text=(
                'Quarterly revenue for the division grew by eleven percent, driven mostly by '
                'renewals in the enterprise segment and by a lower churn rate in the second quarter.'
            ),
            source='Example Quarterly Review',
        ),
    )
