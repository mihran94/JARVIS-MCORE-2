"""The originality check refuses a copy and records what it matched."""

from __future__ import annotations

from test_creative_helpers import sample_corpus

from jarvis.creative.copyright import (
    DEFAULT_THRESHOLD,
    check_originality,
    matched_phrases,
    shingles,
    similarity,
)
from jarvis.creative.models import CorpusEntry, LicenseKind

ORIGINAL = (
    'Measuring developer time starts with one honest question: which part of the day is '
    'actually spent on the work that was planned?'
)

COPY = (
    'Measuring developer time starts with one honest question: which part of the day is '
    'actually spent on the work that was planned?'
)


def test_an_original_text_passes():
    report = check_originality(ORIGINAL, sample_corpus())
    assert report.ok is True
    assert report.findings == ()
    assert report.max_similarity < report.threshold


def copy_corpus():
    """A corpus that holds the copied text."""
    return (CorpusEntry(corpus_id='c-1', text=COPY, source='A Source'),)


def test_a_verbatim_copy_is_refused():
    report = check_originality(COPY, copy_corpus())
    assert report.ok is False
    assert report.max_similarity == 1.0
    assert report.findings


def test_the_finding_records_the_source_and_the_licence():
    corpus = (
        CorpusEntry(
            corpus_id='c-1',
            text=COPY,
            source='Someone Else\'s Article',
            license=LicenseKind.LICENSED,
        ),
    )
    report = check_originality(COPY, corpus)
    finding = report.findings[0]
    assert finding.corpus_id == 'c-1'
    assert finding.source == 'Someone Else\'s Article'
    assert finding.license is LicenseKind.LICENSED
    assert finding.similarity == 1.0


def test_the_provenance_is_recorded_for_every_hit():
    corpus = (CorpusEntry(corpus_id='c-1', text=COPY, source='A Source'),)
    report = check_originality(COPY, corpus)
    assert report.provenance
    assert report.provenance[0].source == 'A Source'
    assert 'similarity' in report.provenance[0].notes


PARTIAL = 'Measuring developer time starts with ' + 'a completely unrelated continuation of the sentence. ' * 10


def test_a_partial_overlap_scores_between_zero_and_one():
    report = check_originality(PARTIAL, copy_corpus())
    assert 0.0 < report.max_similarity < 1.0


def test_the_shingles_are_the_word_sequences():
    assert shingles('one two three four five six') == {'one two three four five', 'two three four five six'}


def test_the_similarity_of_two_identical_texts_is_one():
    assert similarity(ORIGINAL, ORIGINAL) == 1.0


def test_the_similarity_of_unrelated_texts_is_zero():
    assert similarity(ORIGINAL, 'completely different words appear in this other document') == 0.0


def test_the_matched_phrases_are_reported():
    corpus = copy_corpus()
    phrases = matched_phrases(COPY, corpus[0].text)
    assert phrases
    assert all(phrase.split()[0] in COPY.lower() for phrase in phrases)


def test_an_empty_corpus_passes():
    report = check_originality(COPY, ())
    assert report.ok is True
    assert report.max_similarity == 0.0


def test_recovery_a_higher_threshold_accepts_a_partial_match():
    strict = check_originality(PARTIAL, copy_corpus(), threshold=0.01)
    lenient = check_originality(PARTIAL, copy_corpus(), threshold=0.99)
    assert strict.ok is False
    assert lenient.ok is True


def test_the_default_threshold_is_documented():
    assert DEFAULT_THRESHOLD == 0.6


def test_an_empty_text_is_not_a_match():
    report = check_originality('', sample_corpus())
    assert report.ok is True
    assert report.max_similarity == 0.0
