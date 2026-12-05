"""The camera, lighting and composition settings are typed and validated."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from test_creative_helpers import sample_brief, sample_consistency

from jarvis.creative.models import (
    AspectRatio,
    CameraMovement,
    Composition,
    LensType,
    LightingStyle,
    ShotType,
)
from jarvis.creative.script import build_script, build_storyboard
from jarvis.creative.settings import (
    MAX_SHOT_SECONDS,
    MIN_ORBIT_SECONDS,
    MIN_SHOT_SECONDS,
    SUPPORTED_FPS,
    CreativeSettings,
)


def test_the_defaults_are_a_usable_shot():
    settings = CreativeSettings()
    assert settings.camera_movement is CameraMovement.STATIC
    assert settings.lighting is LightingStyle.NATURAL
    assert settings.composition is Composition.RULE_OF_THIRDS
    assert settings.lens is LensType.STANDARD_35MM
    assert settings.fps in SUPPORTED_FPS


def test_the_frame_comes_from_the_aspect_ratio():
    settings = CreativeSettings(aspect_ratio=AspectRatio.NINE_SIXTEEN)
    assert (settings.width, settings.height) == (1080, 1920)


def test_every_enum_value_is_accepted():
    for movement in CameraMovement:
        for lighting in LightingStyle:
            for composition in Composition:
                settings = CreativeSettings(
                    camera_movement=movement,
                    lighting=lighting,
                    composition=composition,
                    duration_seconds=5.0,
                )
                assert settings.camera_movement is movement
                assert settings.lighting is lighting
                assert settings.composition is composition


def test_an_unsupported_frame_rate_is_refused():
    with pytest.raises(ValidationError):
        CreativeSettings(fps=29)


def test_a_duration_outside_the_bounds_is_refused():
    with pytest.raises(ValidationError):
        CreativeSettings(duration_seconds=MIN_SHOT_SECONDS - 0.1)
    with pytest.raises(ValidationError):
        CreativeSettings(duration_seconds=MAX_SHOT_SECONDS + 1)


def test_an_orbit_that_is_too_short_is_refused():
    with pytest.raises(ValidationError):
        CreativeSettings(camera_movement=CameraMovement.ORBIT, duration_seconds=MIN_ORBIT_SECONDS - 0.5)
    assert CreativeSettings(camera_movement=CameraMovement.ORBIT, duration_seconds=MIN_ORBIT_SECONDS)


def test_a_handheld_overhead_shot_is_refused():
    with pytest.raises(ValidationError):
        CreativeSettings(camera_movement=CameraMovement.HANDHELD, shot_type=ShotType.OVERHEAD)


def test_an_unknown_field_is_refused():
    with pytest.raises(ValidationError):
        CreativeSettings(unknown_setting=1)


def test_the_settings_drive_the_storyboard():
    settings = CreativeSettings(
        camera_movement=CameraMovement.TRACKING,
        lighting=LightingStyle.NEON,
        composition=Composition.LOW_ANGLE,
        lens=LensType.TELEPHOTO,
        shot_type=ShotType.CLOSE_UP,
    )
    script = build_script(sample_brief())
    storyboard = build_storyboard(script, sample_consistency(), settings=settings)
    for shot in storyboard.shots:
        assert shot.camera_movement is CameraMovement.TRACKING
        assert shot.lighting is LightingStyle.NEON
        assert shot.composition is Composition.LOW_ANGLE
        assert shot.lens is LensType.TELEPHOTO


def test_the_settings_reach_the_prompt():
    settings = CreativeSettings(
        camera_movement=CameraMovement.CRANE_UP,
        lighting=LightingStyle.BLUE_HOUR,
        composition=Composition.DUTCH_ANGLE,
    )
    script = build_script(sample_brief())
    storyboard = build_storyboard(script, sample_consistency(), settings=settings)
    prompt = storyboard.shots[0].prompt_text
    assert 'rising crane move' in prompt
    assert 'blue hour light' in prompt
    assert 'dutch angle' in prompt


def test_recovery_a_valid_setting_works_after_an_invalid_one():
    with pytest.raises(ValidationError):
        CreativeSettings(fps=29)
    settings = CreativeSettings(fps=30, duration_seconds=6.0)
    assert settings.fps == 30
