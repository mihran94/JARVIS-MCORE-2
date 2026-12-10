"""Request and response schemas for the local API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StrictBool

from ..control.models import ControlTarget
from ..offline.local_speech import MAX_WAV_BASE64


class LocalSpeechRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    audio: str = Field(min_length=1, max_length=MAX_WAV_BASE64)
    language: Literal['auto', 'en', 'fr', 'ta'] = 'auto'


class LocalQuietHoursRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    enabled: StrictBool
    start: str = Field(pattern=r'^(?:[01][0-9]|2[0-3]):[0-5][0-9]$')
    end: str = Field(pattern=r'^(?:[01][0-9]|2[0-3]):[0-5][0-9]$')


class MobilePairReviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    confirmed_request_id: str = Field(min_length=1, max_length=128)


class LocalReminderRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    title: str = Field(min_length=1, max_length=160)
    due_at: FiniteFloat
    recurrence: Literal['none', 'daily', 'weekly'] = 'none'
    timezone: str | None = Field(default=None, min_length=1, max_length=80)


class LocalReminderSeenRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    due_at: FiniteFloat


class LocalAudioPreferenceRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    enabled: StrictBool


class EngineObserveRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    adapter_id: str = Field(default='windows', min_length=1, max_length=64)
    target: ControlTarget
    operation: Literal['inspect', 'tree', 'capture', 'ocr'] = 'inspect'


class SubmitTaskRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    goal: str = Field(min_length=1, max_length=2000)
    locale: str = Field(default='en')
    source: str = Field(default='api')


class MicrophoneCheckRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    device_id: str = Field(min_length=1, max_length=128)


class MemoryNoteRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    content: str = Field(min_length=1, max_length=4000)


class MemoryNoteSearchRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    query: str = Field(min_length=1, max_length=200)


class ApproveActionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    action_hash: str = Field(min_length=64, max_length=64, pattern=r'^[0-9a-f]{64}$')


class ErrorResponse(BaseModel):
    error_code: str
    message: str


# ------------------------------------------------------------------------- dot
class DotPreviewRequest(BaseModel):
    """One owner-supplied private chat link and the owner's own goal.

    The link is the only destination in the request. It is validated, never fetched
    and never parsed.
    """

    model_config = ConfigDict(extra='forbid')

    link: str = Field(min_length=1, max_length=2048)
    goal: str = Field(default='', max_length=4000)
    mission_id: str | None = Field(default=None, max_length=64)


class DotOpenRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    link: str = Field(min_length=1, max_length=2048)


class DotReplyRequest(BaseModel):
    """A reply the owner pasted back from the private chat.

    It is untrusted advice. The request never runs anything and never activates
    anything; it asks for a review and, optionally, a throwaway worktree.
    """

    model_config = ConfigDict(extra='forbid')

    handoff_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=262144)
    allowed_paths: list[str] = Field(default_factory=list)
    task_id: str | None = Field(default=None, max_length=64)


class DotFallbackRequest(BaseModel):
    """The alternatives the owner may choose from.

    A reported limit stops the run. Nothing is switched and nothing is retried here.
    """

    model_config = ConfigDict(extra='forbid')

    reason: str = Field(default='the clarification was not answered', max_length=1000)
    current_provider_id: str = Field(default='mock', max_length=64)
    request_text: str = Field(default='', max_length=8000)
    limit_reported: bool = False


class SessionResponse(BaseModel):
    owner_id: str
    csrf_token: str
    expires_at: float


# --------------------------------------------------------------------- control
class ProviderSettingsRequest(BaseModel):
    """What the owner changes about one provider.

    The credential is written to an owner-private file and is never answered back,
    never logged and never put in a URL. Every other field is a switch or a ceiling.
    """

    model_config = ConfigDict(extra='forbid')

    #: The owner's switch. A provider the owner has not enabled is never used.
    owner_enabled: bool | None = None
    #: The spending ceiling. Zero means nothing may be sent.
    spending_cap: float | None = Field(default=None, ge=0.0, le=1000.0)
    #: The credential itself, when the owner is entering one.
    credential: str | None = Field(default=None, max_length=4096)
    #: Whether to forget the stored credential.
    clear_credential: bool = False


class ControlSessionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    allowed_apps: list[str] = Field(default_factory=list, max_length=64)
    allowed_origins: list[str] = Field(default_factory=list, max_length=64)
    allowed_categories: list[str] = Field(default_factory=list, max_length=8)
    ttl_seconds: float = Field(default=300.0, gt=0, le=1800)
    max_actions: int = Field(default=200, ge=1, le=2000)


class ControlActionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    tool_id: str = Field(max_length=64)
    typed_args: dict[str, Any] = Field(default_factory=dict)
    source: str = Field(default='control', max_length=32)


# -------------------------------------------------------------------- selfdev
class SelfDevRunRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    gap_id: str | None = Field(default=None, max_length=64)
    provider_id: str = Field(default='mock', max_length=32)
    max_retries: int = Field(default=1, ge=0, le=3)
    max_runtime_seconds: float = Field(default=120.0, gt=0, le=600)


# ------------------------------------------------------------------- missions
class MissionRequest(BaseModel):
    """A mission the owner wants tracked."""

    model_config = ConfigDict(extra='forbid')

    goal: str = Field(min_length=1, max_length=2000)
    checkpoints: list[str] = Field(default_factory=list, max_length=64)
    notes: str | None = Field(default=None, max_length=2000)


class MissionAdvanceRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    expected_plan_version: int = Field(ge=1)
    checkpoint_id: str = Field(min_length=1, max_length=64)


class MissionCheckpointRequest(BaseModel):
    """One checkpoint of a mission."""

    model_config = ConfigDict(extra='forbid')

    title: str | None = Field(default=None, min_length=1, max_length=500)
    status: str | None = Field(default=None, max_length=32)
    detail: str | None = Field(default=None, max_length=2000)
    task_id: str | None = Field(default=None, max_length=64)
    evidence_count: int | None = Field(default=None, ge=0, le=100000)


class MissionReasonRequest(BaseModel):
    """A reason, where a reason is required."""

    model_config = ConfigDict(extra='forbid')

    reason: str = Field(min_length=1, max_length=2000)


# ------------------------------------------------------------------ workflows
class WorkflowRequest(BaseModel):
    """A workflow candidate proposed for review."""

    model_config = ConfigDict(extra='forbid')

    name: str = Field(min_length=1, max_length=200)
    steps: list[str] = Field(default_factory=list, max_length=100)
    source: str = Field(default='owner', max_length=64)
    notes: str | None = Field(default=None, max_length=2000)


class WorkflowVersionRequest(BaseModel):
    """A new published version of a workflow."""

    model_config = ConfigDict(extra='forbid')

    steps: list[str] | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    expected_version: int | None = Field(default=None, ge=1)


class WorkflowOwnerRequest(BaseModel):
    """The owner identity, where an owner decision is required."""

    model_config = ConfigDict(extra='forbid')

    owner_id: str = Field(default='local-owner', min_length=1, max_length=64)
    reason: str | None = Field(default=None, max_length=2000)
    expected_version: int | None = Field(default=None, ge=1)


class VoiceTurnRequest(BaseModel):
    """One typed voice turn.

    The text is the transcript. The wake gate is decided by the phrase inside the
    text unless the owner overrides it, and the override is how the gate is
    proved rather than assumed.
    """

    model_config = ConfigDict(extra='forbid')

    text: str = Field(min_length=1, max_length=2000)
    wake: str = Field(default='auto', pattern=r'^(auto|always|never)$')


class MobileBindAuthorisationRequest(BaseModel):
    """One owner authorisation for a non-loopback bind address.

    The address and the reason are both required: an authorisation that says
    nothing about why it exists is not one the owner can review later.
    """

    model_config = ConfigDict(extra='forbid')

    host: str = Field(min_length=1, max_length=255)
    reason: str = Field(min_length=1, max_length=500)
    ttl_seconds: float = Field(default=3600.0, gt=0, le=86400)


class MobileBindRevokeRequest(BaseModel):
    """The address whose authorisation is revoked."""

    model_config = ConfigDict(extra='forbid')

    host: str = Field(min_length=1, max_length=255)


class GeminiAttachment(BaseModel):
    model_config = ConfigDict(extra='forbid')

    name: str = Field(min_length=1, max_length=180)
    text: str = Field(min_length=1, max_length=8000)


class GeminiTurnRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    turn_id: str | None = Field(default=None, min_length=1, max_length=64)
    text: str = Field(default='', max_length=4000)
    device_id: str | None = Field(default=None, min_length=1, max_length=256)
    live: bool = False
    hold: StrictBool = False
    attachments: list[GeminiAttachment] = Field(default_factory=list, max_length=8)


class GeminiCancelRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    turn_id: str = Field(min_length=1, max_length=64)


class PluginStateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    enabled: bool
