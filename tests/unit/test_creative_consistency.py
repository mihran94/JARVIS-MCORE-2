"""A shot that no longer matches the consistency record is refused."""

from __future__ import annotations

import pytest
from test_creative_helpers import sample_brief, sample_consistency

from jarvis.core.errors import Refused, ValidationFailed
from jarvis.creative.consistency import assert_consistent, consistency_report, expected_fingerprints
from jarvis.creative.models import CharacterSpec, ConsistencyRecord, LocationSpec
from jarvis.creative.script import build_script, build_storyboard


def storyboard_with_characters():
    """A storyboard whose shots all use one character and one location."""
    script = build_script(sample_brief())
    scenes = tuple(
        scene.model_copy(update={'character_ids': ('ana',), 'location_id': 'lab'}) for scene in script.scenes
    )
    return build_storyboard(script.model_copy(update={'scenes': scenes}), sample_consistency())


def test_every_shot_carries_the_fingerprints_of_the_record():
    storyboard = storyboard_with_characters()
    record = sample_consistency()
    for shot in storyboard.shots:
        expected = expected_fingerprints(shot, record)
        assert shot.consistency_fingerprints == expected


def test_a_consistent_storyboard_is_accepted():
    storyboard = storyboard_with_characters()
    report = consistency_report(storyboard.shots, sample_consistency())
    assert report.ok is True
    assert report.checked_shots == len(storyboard.shots)
    assert assert_consistent(storyboard.shots, sample_consistency()) == storyboard.shots


def test_a_changed_character_is_refused():
    storyboard = storyboard_with_characters()
    tampered = tuple(
        shot.model_copy(update={'consistency_fingerprints': {**shot.consistency_fingerprints, 'character:ana': '0' * 64}})
        for shot in storyboard.shots
    )
    report = consistency_report(tampered, sample_consistency())
    assert report.ok is False
    assert report.findings
    assert report.findings[0].key == 'character:ana'
    with pytest.raises(Refused):
        assert_consistent(tampered, sample_consistency())


def test_a_missing_fingerprint_is_refused():
    storyboard = storyboard_with_characters()
    tampered = tuple(
        shot.model_copy(update={'consistency_fingerprints': {}}) for shot in storyboard.shots
    )
    with pytest.raises(Refused):
        assert_consistent(tampered, sample_consistency())


def test_a_fingerprint_for_an_unused_character_is_refused():
    storyboard = storyboard_with_characters()
    tampered = tuple(
        shot.model_copy(
            update={'consistency_fingerprints': {**shot.consistency_fingerprints, 'character:ghost': '0' * 64}}
        )
        for shot in storyboard.shots
    )
    report = consistency_report(tampered, sample_consistency())
    assert report.ok is False
    with pytest.raises(Refused):
        assert_consistent(tampered, sample_consistency())


def test_an_unknown_character_is_refused():
    storyboard = storyboard_with_characters()
    empty = ConsistencyRecord()
    with pytest.raises(ValidationFailed):
        expected_fingerprints(storyboard.shots[0], empty)


def test_recovery_the_storyboard_matches_the_updated_record():
    storyboard = storyboard_with_characters()
    updated = ConsistencyRecord(
        characters={
            'ana': CharacterSpec(
                character_id='ana',
                name='Ana',
                appearance=('short dark hair', 'green eyes'),
                wardrobe=('charcoal jacket', 'red scarf'),
                palette=('charcoal', 'amber'),
            )
        },
        locations={'lab': LocationSpec(location_id='lab', name='The measurement lab')},
    )
    with pytest.raises(Refused):
        assert_consistent(storyboard.shots, updated)

    script = build_script(sample_brief())
    scenes = tuple(
        scene.model_copy(update={'character_ids': ('ana',), 'location_id': 'lab'}) for scene in script.scenes
    )
    rebuilt = build_storyboard(script.model_copy(update={'scenes': scenes}), updated)
    assert assert_consistent(rebuilt.shots, updated) == rebuilt.shots
