"""Script and storyboard creation (CRE-01 / F5-03).

Both builders are deterministic: the same brief always produces the same scenes, the
same timings and the same shots. Nothing here contacts a provider; a script is written
by the studio's own structure, not copied from anywhere.
"""

from __future__ import annotations

from ..core.hashing import digest
from ..core.ids import new_id
from .consistency import expected_fingerprints
from .models import (
    CameraMovement,
    Composition,
    ConsistencyRecord,
    CreativeBrief,
    LensType,
    LightingStyle,
    PromptSpec,
    SceneSpec,
    ScriptDocument,
    ShotSpec,
    ShotType,
    Storyboard,
)
from .prompts import build_prompt
from .settings import CreativeSettings

#: The beats every script follows, with the share of the runtime each one gets.
BEATS: tuple[tuple[str, str, float], ...] = (
    ('hook', 'Hook', 0.15),
    ('context', 'Context', 0.20),
    ('demonstration', 'Demonstration', 0.30),
    ('payoff', 'Payoff', 0.20),
    ('call_to_action', 'Call to action', 0.15),
)

#: The shot sizes a scene is broken into, in order.
SHOT_SEQUENCE: tuple[ShotType, ...] = (ShotType.WIDE, ShotType.MEDIUM, ShotType.CLOSE_UP)

#: The camera move, lighting setup and lens used when the caller supplies no settings.
CAMERA_CYCLE: tuple[CameraMovement, ...] = (
    CameraMovement.STATIC,
    CameraMovement.DOLLY_IN,
    CameraMovement.TRACKING,
    CameraMovement.PAN_RIGHT,
    CameraMovement.CRANE_UP,
)
LIGHTING_CYCLE: tuple[LightingStyle, ...] = (
    LightingStyle.NATURAL,
    LightingStyle.GOLDEN_HOUR,
    LightingStyle.STUDIO,
    LightingStyle.NEON,
    LightingStyle.BLUE_HOUR,
)
LENS_CYCLE: tuple[LensType, ...] = (
    LensType.WIDE,
    LensType.STANDARD_35MM,
    LensType.TELEPHOTO,
    LensType.STANDARD_35MM,
    LensType.ANAMORPHIC,
)

_NARRATION: dict[str, str] = {
    'hook': 'Most teams lose {seconds} seconds a week to {topic}. Here is the part that matters.',
    'context': 'For {audience}, {topic} is usually a handful of repeatable decisions, not one big decision.',
    'demonstration': 'Watch what happens when every step of {topic} is measured instead of guessed.',
    'payoff': 'That is the whole loop: {topic}, with the evidence left in place so it can be checked.',
    'call_to_action': 'If {topic} is on your list, save this and start with one step you can measure today.',
}

_HEADINGS: dict[str, str] = {
    'hook': 'The problem in one line',
    'context': 'Why it goes wrong',
    'demonstration': 'The method, step by step',
    'payoff': 'What it looks like when it works',
    'call_to_action': 'Your first step',
}


def _allocate(brief: CreativeBrief) -> list[float]:
    """Split the target duration across the beats so the total matches exactly."""
    weights = [weight for _, _, weight in BEATS]
    total = sum(weights)
    durations = [round(brief.target_duration_seconds * weight / total, 2) for weight in weights]
    drift = round(brief.target_duration_seconds - sum(durations), 2)
    durations[-1] = round(durations[-1] + drift, 2)
    return durations


def build_script(brief: CreativeBrief, *, script_id: str | None = None) -> ScriptDocument:
    """Write the scene list for a brief.

    The scene list is the studio's own five-beat structure. The narration is written
    from the brief's own fields, so nothing is quoted from an external source.
    """
    durations = _allocate(brief)
    seconds = int(brief.target_duration_seconds)
    scenes: list[SceneSpec] = []
    cursor = 0.0

    for index, (beat, _label, _weight) in enumerate(BEATS):
        duration = durations[index]
        narration = _NARRATION[beat].format(topic=brief.topic, audience=brief.audience, seconds=seconds)
        scenes.append(
            SceneSpec(
                scene_id=f'{beat}-{index + 1}',
                index=index + 1,
                beat=beat,
                heading=_HEADINGS[beat],
                narration=narration,
                duration_seconds=duration,
                start_seconds=round(cursor, 3),
                location_id=None,
                character_ids=(),
            )
        )
        cursor = round(cursor + duration, 3)

    payload = {
        'title': brief.topic,
        'language': brief.language,
        'scenes': [scene.model_dump(mode='json') for scene in scenes],
    }
    return ScriptDocument(
        script_id=script_id or new_id('scr'),
        title=brief.topic,
        language=brief.language,
        target_duration_seconds=brief.target_duration_seconds,
        scenes=tuple(scenes),
        digest=digest(payload),
    )


def _composition_for(shot_type: ShotType) -> Composition:
    """A wide shot establishes the scene; everything else uses the thirds."""
    return Composition.WIDE_ESTABLISHING if shot_type is ShotType.WIDE else Composition.RULE_OF_THIRDS


def _prompt_spec(
    script: ScriptDocument,
    scene: SceneSpec,
    shot_type: ShotType,
    settings: CreativeSettings | None,
    camera: CameraMovement,
    lighting: LightingStyle,
    lens: LensType,
    composition: Composition,
) -> PromptSpec:
    """The prompt specification for one shot."""
    return PromptSpec(
        subject=f'{scene.heading}: {script.title}',
        action=scene.narration,
        environment=scene.location_id or '',
        shot_type=shot_type,
        camera_movement=camera,
        composition=composition,
        lighting=lighting,
        lens=lens,
    )


def build_storyboard(
    script: ScriptDocument,
    consistency: ConsistencyRecord,
    *,
    storyboard_id: str | None = None,
    settings: CreativeSettings | None = None,
    shots_per_scene: int = 2,
) -> Storyboard:
    """Break every scene into shots with timings, prompts and consistency fingerprints.

    The shots of a scene divide its duration evenly and the last shot of a scene ends
    exactly where the scene ends, so the shot list and the script never drift apart.
    """
    if shots_per_scene < 1 or shots_per_scene > len(SHOT_SEQUENCE):
        raise ValueError(f'shots_per_scene must be between 1 and {len(SHOT_SEQUENCE)}; got {shots_per_scene}')

    shots: list[ShotSpec] = []
    shot_index = 0

    for scene in script.scenes:
        per_shot = round(scene.duration_seconds / shots_per_scene, 3)
        for number in range(shots_per_scene):
            start = round(scene.start_seconds + number * per_shot, 3)
            end = round(scene.start_seconds + (number + 1) * per_shot, 3)
            if number == shots_per_scene - 1:
                end = round(scene.start_seconds + scene.duration_seconds, 3)

            shot_type = SHOT_SEQUENCE[number]
            camera = settings.camera_movement if settings else CAMERA_CYCLE[shot_index % len(CAMERA_CYCLE)]
            lighting = settings.lighting if settings else LIGHTING_CYCLE[shot_index % len(LIGHTING_CYCLE)]
            lens = settings.lens if settings else LENS_CYCLE[shot_index % len(LENS_CYCLE)]
            composition = settings.composition if settings else _composition_for(shot_type)

            prompt = build_prompt(_prompt_spec(script, scene, shot_type, settings, camera, lighting, lens, composition))
            shots.append(
                ShotSpec(
                    shot_id=f'{scene.scene_id}-s{number + 1}',
                    scene_id=scene.scene_id,
                    index=shot_index + 1,
                    shot_type=shot_type,
                    camera_movement=camera,
                    composition=composition,
                    lighting=lighting,
                    lens=lens,
                    duration_seconds=round(end - start, 3),
                    start_seconds=start,
                    end_seconds=end,
                    prompt_text=prompt.text,
                    character_ids=scene.character_ids,
                    location_id=scene.location_id,
                    consistency_fingerprints={},
                )
            )
            shot_index += 1

    resolved = tuple(
        shot.model_copy(update={'consistency_fingerprints': expected_fingerprints(shot, consistency)})
        for shot in shots
    )
    payload = {
        'script_id': script.script_id,
        'script_digest': script.digest,
        'shots': [shot.model_dump(mode='json') for shot in resolved],
    }
    return Storyboard(
        storyboard_id=storyboard_id or new_id('sbd'),
        script_id=script.script_id,
        script_digest=script.digest,
        shots=resolved,
        digest=digest(payload),
    )
