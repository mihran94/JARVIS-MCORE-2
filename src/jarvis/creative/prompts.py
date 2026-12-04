"""The cinematic and photorealistic prompt engine.

A prompt is assembled from typed parts in a fixed order, so the same PromptSpec always
produces byte-identical text. The result is bounded: an over-long prompt is cut at a
token boundary and marked 'truncated' rather than sliced in the middle of a word.

The engine never contacts a provider. It only produces the text that a provider is
later given.
"""

from __future__ import annotations

from ..core.errors import ValidationFailed
from .models import (
    CameraMovement,
    Composition,
    LensType,
    LightingStyle,
    PromptSpec,
    RenderedPrompt,
    ShotType,
    VisualStyle,
)

#: The maximum number of characters a rendered prompt may contain.
MAX_PROMPT_CHARS = 900

#: The smallest bound a caller may request.
MIN_PROMPT_CHARS = 64

STYLE_TOKENS: dict[VisualStyle, tuple[str, ...]] = {
    VisualStyle.CINEMATIC: (
        'cinematic film still',
        'motivated lighting',
        'shallow depth of field',
        'filmic colour grade',
        '35mm grain',
    ),
    VisualStyle.PHOTOREALISTIC: (
        'photorealistic photograph',
        'natural skin texture',
        'true-to-life colour',
        'physically based rendering',
        'fine detail',
    ),
    VisualStyle.ANIMATED: ('stylised animation frame', 'clean line art', 'flat colour blocking'),
    VisualStyle.DOCUMENTARY: (
        'documentary photography',
        'observational framing',
        'natural available light',
        'honest colour',
    ),
    VisualStyle.ILLUSTRATED: ('digital illustration', 'crisp edges', 'designed palette'),
}

LIGHTING_TOKENS: dict[LightingStyle, tuple[str, ...]] = {
    LightingStyle.GOLDEN_HOUR: ('golden hour light', 'warm low sun', 'long soft shadows'),
    LightingStyle.BLUE_HOUR: ('blue hour light', 'cool ambient sky', 'soft falloff'),
    LightingStyle.REMBRANDT: ('rembrandt key light', 'triangle of light', 'deep shadow side'),
    LightingStyle.HIGH_KEY: ('high key lighting', 'bright even exposure', 'minimal shadow'),
    LightingStyle.LOW_KEY: ('low key lighting', 'single hard source', 'dense shadow'),
    LightingStyle.NEON: ('neon practical lighting', 'magenta and cyan spill', 'wet reflection'),
    LightingStyle.NATURAL: ('natural daylight', 'soft ambient shadows'),
    LightingStyle.STUDIO: ('studio softbox lighting', 'controlled falloff', 'seamless backdrop'),
}

LENS_TOKENS: dict[LensType, tuple[str, ...]] = {
    LensType.ANAMORPHIC: ('anamorphic lens', 'oval bokeh', 'horizontal flares', '2.39:1 framing'),
    LensType.WIDE: ('wide angle lens', 'deep focus', 'exaggerated perspective'),
    LensType.STANDARD_35MM: ('35mm lens', 'natural perspective', 'subtle depth separation'),
    LensType.TELEPHOTO: ('telephoto lens', 'compressed perspective', 'isolated subject'),
    LensType.MACRO: ('macro lens', 'extreme close detail', 'razor-thin focus plane'),
    LensType.TILT_SHIFT: ('tilt-shift lens', 'miniature perspective', 'selective focus band'),
    LensType.FISHEYE: ('fisheye lens', 'barrel distortion', 'spherical projection'),
}

COMPOSITION_TOKENS: dict[Composition, tuple[str, ...]] = {
    Composition.RULE_OF_THIRDS: ('rule of thirds framing', 'subject off centre'),
    Composition.CENTERED: ('centred symmetrical framing', 'balanced negative space'),
    Composition.LOW_ANGLE: ('low camera angle', 'heroic perspective', 'foreground depth'),
    Composition.HIGH_ANGLE: ('high camera angle', 'top-down perspective'),
    Composition.DUTCH_ANGLE: ('dutch angle', 'diagonal horizon', 'uneasy tilt'),
    Composition.OVERHEAD: ('overhead top-down framing', 'geometric floor pattern'),
    Composition.WIDE_ESTABLISHING: ('wide establishing shot', 'environment dominant'),
    Composition.CLOSE_UP: ('tight close-up', 'face fills the frame'),
}

CAMERA_TOKENS: dict[CameraMovement, tuple[str, ...]] = {
    CameraMovement.STATIC: ('locked-off camera', 'no camera movement'),
    CameraMovement.PAN_LEFT: ('smooth pan left', 'constant speed'),
    CameraMovement.PAN_RIGHT: ('smooth pan right', 'constant speed'),
    CameraMovement.TILT_UP: ('tilt up', 'revealing motion'),
    CameraMovement.TILT_DOWN: ('tilt down', 'revealing motion'),
    CameraMovement.DOLLY_IN: ('slow dolly in', 'increasing subject size'),
    CameraMovement.DOLLY_OUT: ('slow dolly out', 'revealing the scene'),
    CameraMovement.TRACKING: ('lateral tracking shot', 'subject held in frame'),
    CameraMovement.CRANE_UP: ('rising crane move', 'increasing height'),
    CameraMovement.ORBIT: ('orbiting camera', 'subject held centre frame'),
    CameraMovement.HANDHELD: ('handheld camera', 'organic micro movement'),
    CameraMovement.ZOOM_IN: ('optical zoom in', 'focal length change'),
}

SHOT_TOKENS: dict[ShotType, tuple[str, ...]] = {
    ShotType.WIDE: ('wide shot', 'full figure in frame'),
    ShotType.MEDIUM: ('medium shot', 'waist-up framing'),
    ShotType.CLOSE_UP: ('close-up', 'shoulders-up framing'),
    ShotType.EXTREME_CLOSE_UP: ('extreme close-up', 'single detail fills the frame'),
    ShotType.OVERHEAD: ('overhead shot', 'top-down framing'),
    ShotType.POINT_OF_VIEW: ('point of view shot', 'subject eye line'),
}


def _cut_at_boundary(text: str, max_chars: int) -> str:
    """Cut 'text' to at most 'max_chars' characters on a word boundary."""
    if len(text) <= max_chars:
        return text
    window = text[:max_chars]
    cut = window.rfind(' ')
    if cut <= 0:
        return window.rstrip()
    return window[:cut].rstrip(' ,;:')


def _segments(spec: PromptSpec) -> tuple[list[str], list[str]]:
    """Return the required and the optional prompt segments, in assembly order."""
    required = [f'Subject: {spec.subject}']
    if spec.action:
        required.append(f'Action: {spec.action}')
    if spec.environment:
        required.append(f'Environment: {spec.environment}')
    required.append('Style: ' + ', '.join(STYLE_TOKENS[spec.style]))
    required.append('Lighting: ' + ', '.join(LIGHTING_TOKENS[spec.lighting]))
    required.append('Lens: ' + ', '.join(LENS_TOKENS[spec.lens]))
    required.append('Composition: ' + ', '.join(COMPOSITION_TOKENS[spec.composition]))
    required.append('Camera: ' + ', '.join(CAMERA_TOKENS[spec.camera_movement]))
    required.append('Framing: ' + ', '.join(SHOT_TOKENS[spec.shot_type]))
    required.append(f'Aspect ratio: {spec.aspect_ratio.value}')

    optional: list[str] = []
    if spec.quality_tags:
        optional.append('Quality: ' + ', '.join(spec.quality_tags))
    if spec.negative_tags:
        optional.append('Avoid: ' + ', '.join(spec.negative_tags))
    return required, optional


def build_prompt(spec: PromptSpec, *, max_chars: int = MAX_PROMPT_CHARS) -> RenderedPrompt:
    """Assemble a bounded prompt from a structured specification.

    Required segments are always included. Optional segments are dropped when the
    bound would be exceeded. When even the required segments do not fit, the prompt is
    cut at a word boundary and 'truncated' is set, so a caller can always tell that
    the text is a cut-down version of the request.

    Raises ValidationFailed when 'max_chars' is smaller than MIN_PROMPT_CHARS.
    """
    if max_chars < MIN_PROMPT_CHARS:
        raise ValidationFailed(f'max_chars must be at least {MIN_PROMPT_CHARS}; got {max_chars}')

    required, optional = _segments(spec)
    tokens: list[str] = []
    text = ''
    truncated = False

    for segment in required:
        candidate = segment if not text else f'{text}. {segment}'
        if len(candidate) > max_chars:
            text = _cut_at_boundary(candidate, max_chars)
            truncated = True
            break
        text = candidate
        tokens.append(segment)

    if not truncated:
        for segment in optional:
            candidate = f'{text}. {segment}'
            if len(candidate) > max_chars:
                break
            text = candidate
            tokens.append(segment)

    return RenderedPrompt(
        text=text,
        tokens=tuple(tokens),
        char_count=len(text),
        truncated=truncated,
        spec_digest=spec.model_dump_json(),
    )


def build_cinematic_prompt(spec: PromptSpec, *, max_chars: int = MAX_PROMPT_CHARS) -> RenderedPrompt:
    """Render 'spec' with the cinematic style family."""
    return build_prompt(spec.model_copy(update={'style': VisualStyle.CINEMATIC}), max_chars=max_chars)


def build_photorealistic_prompt(spec: PromptSpec, *, max_chars: int = MAX_PROMPT_CHARS) -> RenderedPrompt:
    """Render 'spec' with the photorealistic style family."""
    return build_prompt(spec.model_copy(update={'style': VisualStyle.PHOTOREALISTIC}), max_chars=max_chars)


def build_video_prompt(spec: PromptSpec, *, max_chars: int = MAX_PROMPT_CHARS) -> RenderedPrompt:
    """Render 'spec' as a video prompt with the motion and continuity wording.

    A video prompt states the movement and the requirement that the subject stay
    consistent across frames; both are part of what the video adapter is asked for.
    """
    rendered = build_prompt(spec, max_chars=max_chars)
    motion = (
        f'Motion: {CAMERA_TOKENS[spec.camera_movement][0]}, '
        'subject identity and wardrobe stay consistent across every frame'
    )
    text = rendered.text
    candidate = f'{text}. {motion}' if text else motion
    if len(candidate) <= max_chars:
        text = candidate
        tokens = rendered.tokens + (motion,)
    else:
        return rendered
    return RenderedPrompt(
        text=text,
        tokens=tokens,
        char_count=len(text),
        truncated=rendered.truncated,
        spec_digest=rendered.spec_digest,
    )
