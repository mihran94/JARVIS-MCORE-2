"""Typed records for the YouTube Studio (YT-01).

The workflow is an explicit state machine over ten stages. Every stage records the
artifact it produced, the checksum of that artifact and its provenance, so a bundle
can be reviewed, audited and re-verified without the studio being available.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..core.errors import ValidationFailed

#: The scope an owner approval token may carry.
PUBLISH_SCOPE = 'publish_private'

#: The only visibility this studio may ever publish with.
VISIBILITY_PRIVATE = 'private'


def parse_model(model: type[BaseModel], data: Any) -> BaseModel:
    """Validate an untrusted payload into 'model'.

    Pydantic's error type is replaced with jarvis.core.errors.ValidationFailed so every
    refusal in the package carries the same machine-readable code.
    """
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        errors = exc.errors()
        first = errors[0] if errors else {}
        location = '.'.join(str(part) for part in first.get('loc', ()))
        message = first.get('msg', 'invalid payload')
        raise ValidationFailed(f'{model.__name__} validation failed at {location or "<root>"}: {message}') from exc


class Stage(StrEnum):
    """The stages of a YouTube bundle, in the order they must be completed."""

    RESEARCH = 'research'
    SCRIPT = 'script'
    STORYBOARD = 'storyboard'
    VOICEOVER = 'voiceover'
    VIDEO = 'video'
    EDITING = 'editing'
    THUMBNAIL = 'thumbnail'
    SEO = 'seo'
    QUALITY = 'quality'
    OWNER_APPROVAL = 'owner_approval'


#: The stage order. The workflow may only advance one stage at a time.
STAGE_ORDER: tuple[Stage, ...] = (
    Stage.RESEARCH,
    Stage.SCRIPT,
    Stage.STORYBOARD,
    Stage.VOICEOVER,
    Stage.VIDEO,
    Stage.EDITING,
    Stage.THUMBNAIL,
    Stage.SEO,
    Stage.QUALITY,
    Stage.OWNER_APPROVAL,
)


def stage_index(stage: Stage) -> int:
    """The position of a stage in the order."""
    return STAGE_ORDER.index(stage)


class StageStatus(StrEnum):
    """The state of one stage of a bundle."""

    PENDING = 'pending'
    COMPLETE = 'complete'
    SENT_BACK = 'sent_back'


class BundleStatus(StrEnum):
    """The state of a whole bundle."""

    IN_PROGRESS = 'in_progress'
    READY_FOR_REVIEW = 'ready_for_review'
    SENT_BACK = 'sent_back'
    PUBLISHED = 'published'


class StageArtifact(BaseModel):
    """One artifact produced by a stage, with its checksum and provenance."""

    model_config = ConfigDict(extra='forbid')

    artifact_id: str
    stage: Stage
    kind: str
    path: str
    checksum: str = Field(pattern=r'^[0-9a-f]{64}$')
    byte_length: int = Field(ge=0)
    provenance: dict[str, Any] = Field(default_factory=dict)
    created_at: float


class StageState(BaseModel):
    """The state of one stage."""

    model_config = ConfigDict(extra='forbid')

    stage: Stage
    status: StageStatus = StageStatus.PENDING
    artifact: StageArtifact | None = None
    detail: str = ''
    completed_at: float | None = None


class Bundle(BaseModel):
    """A YouTube bundle and the state of every one of its stages."""

    model_config = ConfigDict(extra='forbid')

    bundle_id: str
    title: str
    brief: str = ''
    status: BundleStatus = BundleStatus.IN_PROGRESS
    current_stage: Stage = Stage.RESEARCH
    stages: dict[str, StageState] = Field(default_factory=dict)
    created_at: float
    updated_at: float
    published_video_id: str | None = None
    visibility: str = VISIBILITY_PRIVATE

    def stage(self, stage: Stage) -> StageState:
        """The state of one stage.

        Raises ValidationFailed when the stage is not part of the bundle.
        """
        state = self.stages.get(str(stage))
        if state is None:
            raise ValidationFailed(f'the bundle has no stage {stage}')
        return state

    def is_complete(self, stage: Stage) -> bool:
        """True when a stage has been completed."""
        return self.stage(stage).status is StageStatus.COMPLETE

    def next_stage(self) -> Stage | None:
        """The first stage that is not complete, or None when the bundle is done."""
        for stage in STAGE_ORDER:
            if not self.is_complete(stage):
                return stage
        return None


class SeoMetadata(BaseModel):
    """The title, description and tags of a video.

    The limits are the ones YouTube itself applies, so an upload cannot be rejected
    for a length the studio could have caught.
    """

    model_config = ConfigDict(extra='forbid')

    title: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=5000)
    tags: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    disclosure: str = 'synthetic media: produced with AI assistance'


class QualityCheck(BaseModel):
    """One named check performed on a bundle."""

    model_config = ConfigDict(extra='forbid')

    name: str
    ok: bool
    detail: str = ''
    stage: Stage | None = None


class QualityReport(BaseModel):
    """The outcome of the quality verification of a bundle."""

    model_config = ConfigDict(extra='forbid')

    bundle_id: str
    ok: bool
    checks: tuple[QualityCheck, ...] = ()
    failing_stage: Stage | None = None
    checked_at: float


class ApprovalRecord(BaseModel):
    """An owner approval. Only the fingerprint of the token is ever stored."""

    model_config = ConfigDict(extra='forbid')

    approval_id: str
    bundle_id: str
    scope: str
    token_fingerprint: str
    owner_id: str
    issued_at: float
    expires_at: float
    consumed_at: float | None = None
    decision: str = 'approved'


class PublishResult(BaseModel):
    """The result of a publication, after the owner approved it."""

    model_config = ConfigDict(extra='forbid')

    bundle_id: str
    video_id: str
    visibility: str = VISIBILITY_PRIVATE
    approval_id: str
    published_at: float
