"""Typed records for the Creative Studio (CRE-01).

Every value that can arrive from a model, a document or an API request is a pydantic
model with 'extra=forbid', so an unknown field is a validation error rather than a
silently ignored instruction. Enums are closed sets: an unknown style or camera move is
rejected instead of being passed through to a provider.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..core.errors import ValidationFailed
from ..core.hashing import digest


def parse_model(model: type[BaseModel], data: Any) -> BaseModel:
    """Validate an untrusted payload into 'model'.

    Pydantic's own error type is replaced with jarvis.core.errors.ValidationFailed so
    every refusal in the package carries the same machine-readable code.
    """
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        errors = exc.errors()
        first = errors[0] if errors else {}
        location = '.'.join(str(part) for part in first.get('loc', ()))
        message = first.get('msg', 'invalid payload')
        raise ValidationFailed(f'{model.__name__} validation failed at {location or "<root>"}: {message}') from exc


class VisualStyle(StrEnum):
    """The rendering family a prompt asks for."""

    CINEMATIC = 'cinematic'
    PHOTOREALISTIC = 'photorealistic'
    ANIMATED = 'animated'
    DOCUMENTARY = 'documentary'
    ILLUSTRATED = 'illustrated'


class LightingStyle(StrEnum):
    """The lighting setup a shot is lit with."""

    GOLDEN_HOUR = 'golden_hour'
    BLUE_HOUR = 'blue_hour'
    REMBRANDT = 'rembrandt'
    HIGH_KEY = 'high_key'
    LOW_KEY = 'low_key'
    NEON = 'neon'
    NATURAL = 'natural'
    STUDIO = 'studio'


class LensType(StrEnum):
    """The lens a shot is framed with."""

    ANAMORPHIC = 'anamorphic'
    WIDE = 'wide'
    STANDARD_35MM = 'standard_35mm'
    TELEPHOTO = 'telephoto'
    MACRO = 'macro'
    TILT_SHIFT = 'tilt_shift'
    FISHEYE = 'fisheye'


class Composition(StrEnum):
    """The framing rule a shot follows."""

    RULE_OF_THIRDS = 'rule_of_thirds'
    CENTERED = 'centered'
    LOW_ANGLE = 'low_angle'
    HIGH_ANGLE = 'high_angle'
    DUTCH_ANGLE = 'dutch_angle'
    OVERHEAD = 'overhead'
    WIDE_ESTABLISHING = 'wide_establishing'
    CLOSE_UP = 'close_up'


class CameraMovement(StrEnum):
    """How the camera moves during a shot."""

    STATIC = 'static'
    PAN_LEFT = 'pan_left'
    PAN_RIGHT = 'pan_right'
    TILT_UP = 'tilt_up'
    TILT_DOWN = 'tilt_down'
    DOLLY_IN = 'dolly_in'
    DOLLY_OUT = 'dolly_out'
    TRACKING = 'tracking'
    CRANE_UP = 'crane_up'
    ORBIT = 'orbit'
    HANDHELD = 'handheld'
    ZOOM_IN = 'zoom_in'


class ShotType(StrEnum):
    """The framing scale of a shot."""

    WIDE = 'wide'
    MEDIUM = 'medium'
    CLOSE_UP = 'close_up'
    EXTREME_CLOSE_UP = 'extreme_close_up'
    OVERHEAD = 'overhead'
    POINT_OF_VIEW = 'point_of_view'


class AspectRatio(StrEnum):
    """The delivery frame of the project."""

    SIXTEEN_NINE = '16:9'
    NINE_SIXTEEN = '9:16'
    SQUARE = '1:1'
    FOUR_FIVE = '4:5'
    CINEMASCOPE = '21:9'
    FLAT = '2.39:1'

    @property
    def dimensions(self) -> tuple[int, int]:
        """The pixel frame this ratio implies."""
        return _ASPECT_DIMENSIONS[self]


_ASPECT_DIMENSIONS: dict[AspectRatio, tuple[int, int]] = {
    AspectRatio.SIXTEEN_NINE: (1920, 1080),
    AspectRatio.NINE_SIXTEEN: (1080, 1920),
    AspectRatio.SQUARE: (1080, 1080),
    AspectRatio.FOUR_FIVE: (1080, 1350),
    AspectRatio.CINEMASCOPE: (2560, 1080),
    AspectRatio.FLAT: (1920, 804),
}


class MediaKind(StrEnum):
    """The kind of artifact a stage produced."""

    IMAGE = 'image'
    VIDEO = 'video'
    AUDIO = 'audio'
    SUBTITLE = 'subtitle'
    THUMBNAIL = 'thumbnail'
    MANIFEST = 'manifest'


class AudioKind(StrEnum):
    """The kind of audio a workflow produced."""

    VOICEOVER = 'voiceover'
    MUSIC = 'music'
    SOUND_EFFECT = 'sound_effect'


class LicenseKind(StrEnum):
    """The licensing claim recorded with an artifact."""

    ORIGINAL = 'original'
    CC0 = 'cc0'
    CC_BY = 'cc_by'
    LICENSED = 'licensed'
    UNKNOWN = 'unknown'


class CreativeBrief(BaseModel):
    """What the owner asked for. Untrusted input: unknown fields are refused."""

    model_config = ConfigDict(extra='forbid')

    topic: str = Field(min_length=3, max_length=200)
    audience: str = Field(default='general audience', max_length=120)
    tone: str = Field(default='informative', max_length=60)
    target_duration_seconds: float = Field(default=60.0, gt=1.0, le=1800.0)
    aspect_ratio: AspectRatio = AspectRatio.SIXTEEN_NINE
    style: VisualStyle = VisualStyle.CINEMATIC
    keywords: tuple[str, ...] = ()
    language: str = Field(default='en', max_length=16)


class PromptSpec(BaseModel):
    """The structured parts of one generation prompt."""

    model_config = ConfigDict(extra='forbid')

    subject: str = Field(min_length=2, max_length=300)
    action: str = Field(default='', max_length=300)
    environment: str = Field(default='', max_length=300)
    style: VisualStyle = VisualStyle.CINEMATIC
    lighting: LightingStyle = LightingStyle.NATURAL
    lens: LensType = LensType.STANDARD_35MM
    composition: Composition = Composition.RULE_OF_THIRDS
    camera_movement: CameraMovement = CameraMovement.STATIC
    shot_type: ShotType = ShotType.MEDIUM
    aspect_ratio: AspectRatio = AspectRatio.SIXTEEN_NINE
    quality_tags: tuple[str, ...] = ()
    negative_tags: tuple[str, ...] = ()
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class RenderedPrompt(BaseModel):
    """A prompt that has been assembled and bounded."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    text: str
    tokens: tuple[str, ...] = ()
    char_count: int = 0
    truncated: bool = False
    spec_digest: str = ''


class CharacterSpec(BaseModel):
    """A character that must look the same in every shot it appears in."""

    model_config = ConfigDict(extra='forbid')

    character_id: str = Field(pattern=r'^[a-z0-9_-]{1,32}$')
    name: str = Field(min_length=1, max_length=80)
    appearance: tuple[str, ...] = ()
    wardrobe: tuple[str, ...] = ()
    palette: tuple[str, ...] = ()


class LocationSpec(BaseModel):
    """A location that must look the same in every shot it appears in."""

    model_config = ConfigDict(extra='forbid')

    location_id: str = Field(pattern=r'^[a-z0-9_-]{1,32}$')
    name: str = Field(min_length=1, max_length=80)
    environment: tuple[str, ...] = ()
    time_of_day: str = Field(default='day', max_length=32)
    weather: str = Field(default='clear', max_length=32)


class ConsistencyRecord(BaseModel):
    """The canonical look of every character and location in one project.

    A shot stores the fingerprint of the record it was built from. A shot that no
    longer matches the record is refused: that is how a "the character changed halfway
    through" defect is caught before it reaches an edit.
    """

    model_config = ConfigDict(extra='forbid')

    characters: dict[str, CharacterSpec] = Field(default_factory=dict)
    locations: dict[str, LocationSpec] = Field(default_factory=dict)

    def character_fingerprint(self, character_id: str) -> str:
        """The stable fingerprint of one character's look."""
        spec = self.characters.get(character_id)
        if spec is None:
            raise ValidationFailed(f'unknown character {character_id!r} in the consistency record')
        return digest(
            {
                'character_id': spec.character_id,
                'name': spec.name,
                'appearance': sorted(spec.appearance),
                'wardrobe': sorted(spec.wardrobe),
                'palette': sorted(spec.palette),
            }
        )

    def location_fingerprint(self, location_id: str) -> str:
        """The stable fingerprint of one location's look."""
        spec = self.locations.get(location_id)
        if spec is None:
            raise ValidationFailed(f'unknown location {location_id!r} in the consistency record')
        return digest(
            {
                'location_id': spec.location_id,
                'name': spec.name,
                'environment': sorted(spec.environment),
                'time_of_day': spec.time_of_day,
                'weather': spec.weather,
            }
        )


class SceneSpec(BaseModel):
    """One scene of a script: a beat, its narration and its place on the timeline."""

    model_config = ConfigDict(extra='forbid')

    scene_id: str
    index: int = Field(ge=1)
    beat: str
    heading: str
    narration: str
    duration_seconds: float = Field(gt=0.0)
    start_seconds: float = Field(ge=0.0)
    location_id: str | None = None
    character_ids: tuple[str, ...] = ()


class ShotSpec(BaseModel):
    """One shot of a storyboard, with its timing and its consistency fingerprints."""

    model_config = ConfigDict(extra='forbid')

    shot_id: str
    scene_id: str
    index: int = Field(ge=1)
    shot_type: ShotType
    camera_movement: CameraMovement
    composition: Composition
    lighting: LightingStyle
    lens: LensType
    duration_seconds: float = Field(gt=0.0)
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(gt=0.0)
    prompt_text: str
    character_ids: tuple[str, ...] = ()
    location_id: str | None = None
    #: 'character:<id>' / 'location:<id>' -> fingerprint of the record used.
    consistency_fingerprints: dict[str, str] = Field(default_factory=dict)


class ScriptDocument(BaseModel):
    """A complete script: an ordered scene list with timings."""

    model_config = ConfigDict(extra='forbid')

    script_id: str
    title: str
    language: str = 'en'
    target_duration_seconds: float = Field(gt=0.0)
    scenes: tuple[SceneSpec, ...] = ()
    digest: str = ''

    @property
    def total_duration_seconds(self) -> float:
        """The sum of every scene duration."""
        return round(sum(scene.duration_seconds for scene in self.scenes), 3)


class Storyboard(BaseModel):
    """A complete storyboard: the shots that carry the script."""

    model_config = ConfigDict(extra='forbid')

    storyboard_id: str
    script_id: str
    script_digest: str
    shots: tuple[ShotSpec, ...] = ()
    digest: str = ''


class ProvenanceRecord(BaseModel):
    """Where an artifact came from and what it is allowed to be used for."""

    model_config = ConfigDict(extra='forbid')

    provider_id: str
    source: str
    license: LicenseKind = LicenseKind.ORIGINAL
    model: str | None = None
    cost: float = Field(default=0.0, ge=0.0)
    notes: str = ''


class MediaProbe(BaseModel):
    """Metadata about a media file.

    The fixture adapters supply this metadata themselves, because they know what they
    wrote. A probe is never invented for a file that was not produced here.
    """

    model_config = ConfigDict(extra='forbid')

    container: str = 'unknown'
    mime_type: str = 'application/octet-stream'
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    fps: float | None = Field(default=None, gt=0.0)
    duration_seconds: float | None = Field(default=None, gt=0.0)
    sample_rate: int | None = Field(default=None, gt=0)
    channels: int | None = Field(default=None, gt=0)
    codec: str | None = None
    #: False when the bytes are a deterministic fixture container, not a real codec
    #: stream. The capability report never claims a real video was produced.
    real_media: bool = False


class MediaArtifact(BaseModel):
    """A file on disk with a verified checksum and its provenance."""

    model_config = ConfigDict(extra='forbid')

    artifact_id: str
    kind: MediaKind
    path: str
    byte_length: int = Field(ge=0)
    checksum: str = Field(pattern=r'^[0-9a-f]{64}$')
    probe: MediaProbe
    provenance: ProvenanceRecord
    created_at: float


class VerificationCheck(BaseModel):
    """One named check performed on an artifact."""

    model_config = ConfigDict(extra='forbid')

    name: str
    ok: bool
    detail: str = ''


class VerificationReport(BaseModel):
    """The result of verifying one artifact."""

    model_config = ConfigDict(extra='forbid')

    artifact_id: str
    ok: bool
    checks: tuple[VerificationCheck, ...] = ()
    checksum: str | None = None
    byte_length: int | None = None
    observed_at: float


class CorpusEntry(BaseModel):
    """One item of a comparison corpus for the originality check."""

    model_config = ConfigDict(extra='forbid')

    corpus_id: str
    text: str
    source: str
    license: LicenseKind = LicenseKind.UNKNOWN
    url: str | None = None


class CopyrightFinding(BaseModel):
    """A similarity hit against a corpus entry."""

    model_config = ConfigDict(extra='forbid')

    corpus_id: str
    source: str
    license: LicenseKind
    similarity: float = Field(ge=0.0, le=1.0)
    matched_phrases: tuple[str, ...] = ()


class CopyrightReport(BaseModel):
    """The outcome of the originality and copyright review."""

    model_config = ConfigDict(extra='forbid')

    ok: bool
    threshold: float
    max_similarity: float = 0.0
    findings: tuple[CopyrightFinding, ...] = ()
    provenance: tuple[ProvenanceRecord, ...] = ()
    checked_at: float
