"""Camera, lighting and composition settings (CRE-01 / F5-03).

The settings are a closed set of typed enums plus a small number of numeric rules that
a studio would actually enforce. Validation failures are raised as pydantic errors and
translated into jarvis.core.errors.ValidationFailed by the caller.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .models import (
    AspectRatio,
    CameraMovement,
    Composition,
    LensType,
    LightingStyle,
    ShotType,
)

#: Frame rates the studio is able to compose against.
SUPPORTED_FPS: tuple[int, ...] = (24, 25, 30, 50, 60)

#: Shortest and longest single shot, in seconds.
MIN_SHOT_SECONDS = 0.5
MAX_SHOT_SECONDS = 600.0

#: An orbit needs enough screen time to read as an orbit.
MIN_ORBIT_SECONDS = 4.0


class CreativeSettings(BaseModel):
    """The render settings for one shot or one project.

    Refuses a frame rate the studio cannot produce, a shot outside the duration
    bounds, an orbit that is too short to read, and a handheld overhead shot, which is
    a contradictory instruction rather than a creative choice.
    """

    model_config = ConfigDict(extra='forbid')

    camera_movement: CameraMovement = CameraMovement.STATIC
    lighting: LightingStyle = LightingStyle.NATURAL
    composition: Composition = Composition.RULE_OF_THIRDS
    lens: LensType = LensType.STANDARD_35MM
    shot_type: ShotType = ShotType.MEDIUM
    aspect_ratio: AspectRatio = AspectRatio.SIXTEEN_NINE
    fps: int = Field(default=30)
    duration_seconds: float = Field(default=5.0)

    @field_validator('fps')
    @classmethod
    def _fps_is_supported(cls, value: int) -> int:
        if value not in SUPPORTED_FPS:
            supported = ', '.join(str(item) for item in SUPPORTED_FPS)
            raise ValueError(f'fps must be one of {supported}; got {value}')
        return value

    @field_validator('duration_seconds')
    @classmethod
    def _duration_is_bounded(cls, value: float) -> float:
        if not MIN_SHOT_SECONDS <= value <= MAX_SHOT_SECONDS:
            raise ValueError(
                f'duration_seconds must be between {MIN_SHOT_SECONDS} and {MAX_SHOT_SECONDS}; got {value}'
            )
        return value

    @model_validator(mode='after')
    def _combination_is_coherent(self) -> CreativeSettings:
        if self.camera_movement is CameraMovement.ORBIT and self.duration_seconds < MIN_ORBIT_SECONDS:
            raise ValueError(
                f'an orbit shot needs at least {MIN_ORBIT_SECONDS} seconds to read; got {self.duration_seconds}'
            )
        if self.camera_movement is CameraMovement.HANDHELD and self.shot_type is ShotType.OVERHEAD:
            raise ValueError('a handheld camera cannot be mounted overhead; pick one')
        return self

    @property
    def width(self) -> int:
        """The pixel width implied by the aspect ratio."""
        return self.aspect_ratio.dimensions[0]

    @property
    def height(self) -> int:
        """The pixel height implied by the aspect ratio."""
        return self.aspect_ratio.dimensions[1]
