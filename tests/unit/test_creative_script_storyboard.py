"""The script and the storyboard are deterministic and stay on the timeline."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from test_creative_helpers import sample_brief, sample_consistency

from jarvis.core.errors import ValidationFailed
from jarvis.creative.models import (
    CameraMovement,
    CharacterSpec,
    ConsistencyRecord,
    CreativeBrief,
    LocationSpec,
    SceneSpec,
    ScriptDocument,
    parse_model,
)
from jarvis.creative.script import BEATS, build_script, build_storyboard


def test_the_script_has_one_scene_per_beat():
    script = build_script(sample_brief())
    assert len(script.scenes) == len(BEATS)
    assert [scene.beat for scene in script.scenes] == [beat for beat, _label, _weight in BEATS]


def test_the_scene_durations_add_up_to_the_target():
    script = build_script(sample_brief(target_duration_seconds=90.0))
    assert script.total_duration_seconds == pytest.approx(90.0)
    assert script.scenes[0].start_seconds == 0.0


def test_the_scenes_are_contiguous():
    script = build_script(sample_brief(target_duration_seconds=45.0))
    for previous, current in zip(script.scenes, script.scenes[1:], strict=False):
        assert current.start_seconds == pytest.approx(previous.start_seconds + previous.duration_seconds)


def test_the_script_is_deterministic():
    first = build_script(sample_brief())
    second = build_script(sample_brief())
    assert first.digest == second.digest
    assert first.scenes == second.scenes


def test_the_narration_comes_from_the_brief():
    script = build_script(sample_brief(topic='measuring developer time'))
    assert 'measuring developer time' in script.scenes[0].narration


def test_the_storyboard_splits_every_scene():
    script = build_script(sample_brief())
    storyboard = build_storyboard(script, sample_consistency(), shots_per_scene=3)
    assert len(storyboard.shots) == len(script.scenes) * 3


def test_the_shots_cover_the_whole_script():
    script = build_script(sample_brief())
    storyboard = build_storyboard(script, sample_consistency(), shots_per_scene=2)
    assert storyboard.shots[0].start_seconds == 0.0
    assert storyboard.shots[-1].end_seconds == pytest.approx(script.total_duration_seconds)
    for previous, current in zip(storyboard.shots, storyboard.shots[1:], strict=False):
        assert current.start_seconds == pytest.approx(previous.end_seconds)


def test_the_storyboard_is_deterministic():
    script = build_script(sample_brief())
    first = build_storyboard(script, sample_consistency())
    second = build_storyboard(script, sample_consistency())
    assert first.digest == second.digest


def test_every_shot_carries_a_prompt():
    script = build_script(sample_brief())
    storyboard = build_storyboard(script, sample_consistency())
    assert all(shot.prompt_text for shot in storyboard.shots)
    assert all(shot.camera_movement in set(CameraMovement) for shot in storyboard.shots)


def test_an_impossible_number_of_shots_is_refused():
    script = build_script(sample_brief())
    with pytest.raises(ValueError):
        build_storyboard(script, sample_consistency(), shots_per_scene=0)


def test_a_brief_with_an_unknown_field_is_refused():
    with pytest.raises(ValidationFailed):
        parse_model(CreativeBrief, {'topic': 'a topic', 'unknown_field': True})


def test_recovery_a_shorter_brief_still_adds_up():
    script = build_script(sample_brief(target_duration_seconds=12.0))
    assert script.total_duration_seconds == pytest.approx(12.0)
    assert all(scene.duration_seconds > 0 for scene in script.scenes)


def test_a_scene_can_reference_a_character_and_a_location():
    script = build_script(sample_brief())
    scenes = tuple(
        scene.model_copy(update={'character_ids': ('ana',), 'location_id': 'lab'}) for scene in script.scenes
    )
    updated = script.model_copy(update={'scenes': scenes})
    storyboard = build_storyboard(updated, sample_consistency())
    assert all(shot.consistency_fingerprints for shot in storyboard.shots)
    assert 'character:ana' in storyboard.shots[0].consistency_fingerprints
    assert 'location:lab' in storyboard.shots[0].consistency_fingerprints


def test_the_consistency_record_is_required_to_know_its_characters():
    record = ConsistencyRecord()
    script = build_script(sample_brief())
    scenes = tuple(scene.model_copy(update={'character_ids': ('ghost',)}) for scene in script.scenes)
    updated = script.model_copy(update={'scenes': scenes})
    with pytest.raises(ValidationFailed):
        build_storyboard(updated, record)


def test_a_script_without_scenes_has_no_duration():
    script = ScriptDocument(script_id='scr_x', title='empty', target_duration_seconds=30.0)
    assert script.total_duration_seconds == 0.0
    assert script.scenes == ()


def test_a_scene_must_carry_a_narration():
    with pytest.raises(ValidationError):
        SceneSpec(scene_id='s', index=1, beat='hook', heading='h', narration='', duration_seconds=1.0)


def test_a_character_needs_an_identifier():
    with pytest.raises(ValidationError):
        CharacterSpec(character_id='not valid!', name='Ana')


def test_a_location_needs_an_identifier():
    with pytest.raises(ValidationError):
        LocationSpec(location_id='not valid!', name='Lab')
