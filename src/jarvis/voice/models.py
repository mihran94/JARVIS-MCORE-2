"""Typed records for the voice stack (JARVIS M-CORE 2.0, Phase 2).

Every record is a pydantic v2 model. Anything that can arrive from a microphone, from a
provider transport or from a fixture file is untrusted, so inputs are validated with
`extra='forbid'`: an unexpected field is refused rather than silently ignored.

Identifiers come from :func:`jarvis.core.ids.new_id` unless the caller injects a
deterministic factory, so a test or a reproducible run can assert exact identifiers.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

#: Longest transcript the voice planner accepts. Mirrors the task layer's goal ceiling.
MAX_TRANSCRIPT_CHARS = 2000


class ChunkKind(StrEnum):
    """The kind of payload a chunk carries."""

    AUDIO_IN = 'audio_in'
    AUDIO_OUT = 'audio_out'
    TRANSCRIPT = 'transcript'
    CONTROL = 'control'


class AudioDeviceKind(StrEnum):
    """Whether a device captures or plays back."""

    INPUT = 'input'
    OUTPUT = 'output'


class ProviderStatus(StrEnum):
    """Honest status of one voice provider adapter."""

    OK = 'ok'
    NOT_AUTHORISED = 'not_authorised'
    AUTHORISED_NO_TRANSPORT = 'authorised_no_transport'
    UNAVAILABLE = 'unavailable'
    NOT_CONFIGURED = 'not_configured'
    DISABLED = 'disabled'


class CapabilityState(StrEnum):
    """Honest status of one capability in :func:`jarvis.voice.capability_report`."""

    AVAILABLE = 'available'
    NOT_CONFIGURED = 'not_configured'
    NOT_AUTHORISED = 'not_authorised'
    NOT_TESTED = 'not_tested'
    UNAVAILABLE = 'unavailable'
    DISABLED = 'disabled'


class LatencyClass(StrEnum):
    """How fast a backend answers. Used by the provider score, never as a promise."""

    REALTIME = 'realtime'
    FAST = 'fast'
    STANDARD = 'standard'


class CostClass(StrEnum):
    """Relative price class of a backend. Used by the provider score."""

    FREE = 'free'
    LOW = 'low'
    MEDIUM = 'medium'
    HIGH = 'high'


class AudioChunk(BaseModel):
    """One typed chunk on a voice stream."""

    model_config = ConfigDict(extra='forbid')

    chunk_id: str
    seq: int = Field(ge=0)
    kind: ChunkKind
    timestamp: float
    payload: bytes = b''
    sample_rate: int = Field(default=16000, ge=8000, le=48000)
    channels: int = Field(default=1, ge=1, le=8)
    text: str | None = None
    final: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class AudioFrame(BaseModel):
    """One fixed block of captured audio, as signed 16-bit samples."""

    model_config = ConfigDict(extra='forbid')

    frame_id: str
    index: int = Field(ge=0)
    timestamp: float
    samples: tuple[int, ...] = ()
    sample_rate: int = Field(default=16000, ge=8000, le=48000)
    channels: int = Field(default=1, ge=1, le=8)


class TranscriptDelta(BaseModel):
    """An incremental transcript update from a backend."""

    model_config = ConfigDict(extra='forbid')

    delta_id: str
    session_id: str
    text: str
    is_final: bool = False
    timestamp: float
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    language: str | None = None


class VoiceCapabilities(BaseModel):
    """What a provider adapter can do. Declared by the adapter, never assumed."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str
    title: str
    streaming_input: bool
    streaming_output: bool
    live_audio: bool
    transcription: bool
    languages: tuple[str, ...] = ()
    echo_cancellation: bool = False
    noise_suppression: bool = False
    gain_control: bool = False
    network: bool = False
    cost_class: CostClass = CostClass.MEDIUM
    latency_class: LatencyClass = LatencyClass.STANDARD
    evidence: str = 'declared by the adapter; not exercised against the live backend'


class VoiceHealth(BaseModel):
    """The honest status of one provider adapter right now."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str
    status: ProviderStatus
    detail: str
    checked_at: float
    authorised: bool = False


class VoiceSessionSpec(BaseModel):
    """Everything a backend session needs to know before it is opened."""

    model_config = ConfigDict(extra='forbid')

    session_id: str
    provider_id: str
    languages: tuple[str, ...] = ()
    sample_rate: int = 16000
    channels: int = 1
    echo_cancellation: bool = False
    noise_suppression: bool = False
    gain_control: str = 'off'
    max_duration_seconds: float = 300.0
    created_at: float


class AudioDevice(BaseModel):
    """One enumerated audio device."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    device_id: str
    name: str
    kind: AudioDeviceKind
    channels: int = Field(default=1, ge=1, le=8)
    sample_rate: int = 16000
    available: bool = True
    backend: str = 'fixture'


class RecoveryStatus(StrEnum):
    """Outcome of a bounded device recovery attempt."""

    RECOVERED = 'recovered'
    UNAVAILABLE = 'unavailable'
    FAILED = 'failed'


class DeviceRecoveryOutcome(BaseModel):
    """What happened when a lost device was recovered (or not)."""

    model_config = ConfigDict(extra='forbid')

    device_id: str
    status: RecoveryStatus
    attempts: int
    detail: str
    recovered_device_id: str | None = None


class WakeEvent(BaseModel):
    """A wake-word trigger."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    event_id: str
    phrase: str
    detected_at: float
    confidence: float = Field(ge=0.0, le=1.0)
    sample_offset: int = Field(ge=0)
    suppressed: bool = False


class VadEventType(StrEnum):
    """Speech boundaries reported by the activity detector."""

    SPEECH_START = 'speech_start'
    SPEECH_END = 'speech_end'


class VadEvent(BaseModel):
    """One speech boundary."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    event_id: str
    kind: VadEventType
    at: float
    energy: float
    duration_ms: int | None = None


class LanguageDetection(BaseModel):
    """The result of a language detection attempt.

    `language` is `None` when the detector found no signal. A language is never
    claimed without a confidence and a stated reason.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    language: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    method: str = 'none'
    reason: str = ''
    scores: dict[str, float] = Field(default_factory=dict)


class ContextRole(StrEnum):
    """Who said a context entry."""

    SYSTEM = 'system'
    USER = 'user'
    ASSISTANT = 'assistant'


class ContextEntry(BaseModel):
    """One turn of conversation context."""

    model_config = ConfigDict(extra='forbid')

    role: ContextRole
    text: str
    at: float
    language: str | None = None
    importance: int = Field(default=0, ge=0, le=10)


class ConversationContext(BaseModel):
    """The assembled, redacted and character-capped context."""

    model_config = ConfigDict(extra='forbid')

    entries: tuple[ContextEntry, ...] = ()
    max_chars: int = Field(ge=0)
    used_chars: int = Field(ge=0)
    truncated: bool = False
    dropped_entries: int = Field(default=0, ge=0)
    redacted: bool = False


class VoicePlanRequest(BaseModel):
    """A plan request produced from a spoken turn.

    It carries no tool, no action and no effect. Handing it to the task layer is a
    separate, explicit step performed by the caller.
    """

    model_config = ConfigDict(extra='forbid')

    goal: str
    locale: str
    source: str = 'voice'
    utterance_id: str
    transcript: str
    language: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    locale_source: str = 'detected'
    wake_triggered: bool = False
    created_at: float


class ConversationState(StrEnum):
    """The states of a natural conversation."""

    IDLE = 'idle'
    LISTENING = 'listening'
    THINKING = 'thinking'
    SPEAKING = 'speaking'
    INTERRUPTED = 'interrupted'
    ENDED = 'ended'


class TurnRecord(BaseModel):
    """One conversation turn, from the first word to the reply."""

    model_config = ConfigDict(extra='forbid')

    turn_id: str
    index: int = Field(ge=0)
    started_at: float
    ended_at: float | None = None
    transcript: str = ''
    language: str | None = None
    from_state: ConversationState
    to_state: ConversationState
    plan: VoicePlanRequest | None = None


class InterruptionRecord(BaseModel):
    """One barge-in: why playback was cancelled, and what it cost."""

    model_config = ConfigDict(extra='forbid')

    interruption_id: str
    at: float
    reason: str
    source: str = 'vad'
    dropped_chunks: int = Field(default=0, ge=0)
    cancelled_playback: bool = False


class CostPolicy(BaseModel):
    """The spend ceiling for one provider.

    The default ceiling is `0.0`: nothing may be spent until the owner raises it.
    """

    model_config = ConfigDict(extra='forbid')

    provider_id: str
    max_cost: float = Field(default=0.0, ge=0.0)
    max_cost_per_minute: float | None = Field(default=None, ge=0.0)
    max_audio_seconds: float | None = Field(default=None, ge=0.0)


class UsageCounter(BaseModel):
    """Usage accumulated for one provider."""

    model_config = ConfigDict(extra='forbid')

    provider_id: str
    requests: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    audio_seconds: float = Field(default=0.0, ge=0.0)
    cost: float = Field(default=0.0, ge=0.0)
    window_cost: float = Field(default=0.0, ge=0.0)
    window_started_at: float | None = None
    last_used_at: float | None = None


class FallbackRecord(BaseModel):
    """An explicit move from one provider to another, with the reason."""

    model_config = ConfigDict(extra='forbid')

    from_provider_id: str
    to_provider_id: str
    reason: str
    at: float
    automatic: bool = False


class ResilienceOutcome(BaseModel):
    """The outcome of a bounded, retrying provider call."""

    model_config = ConfigDict(extra='forbid')

    provider_id: str
    status: str
    attempts: int = Field(ge=0)
    elapsed_seconds: float = Field(default=0.0, ge=0.0)
    reason: str = ''
    result: Any = None
    fallbacks: tuple[FallbackRecord, ...] = ()
    hard_stop: bool = False


class ProviderScore(BaseModel):
    """The score of one provider, with the parts that produced it."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str
    total: float
    parts: dict[str, float] = Field(default_factory=dict)
    eligible: bool = False
    reason: str = ''


class SelectionDecision(BaseModel):
    """A recorded provider selection.

    Every selection is recorded: the explicit choice, the automatic choice and every
    fallback. A provider is never switched without one of these records.
    """

    model_config = ConfigDict(extra='forbid')

    decision_id: str
    provider_id: str
    selected_at: float
    explicit: bool
    automatic: bool = False
    score: ProviderScore
    considered: tuple[ProviderScore, ...] = ()
    fallback_from: str | None = None
    fallback_reason: str | None = None
    required_languages: tuple[str, ...] = ()


def deterministic_ids(prefix: str) -> Callable[[], str]:
    """A reproducible id factory.

    The ids keep the shape of :func:`jarvis.core.ids.new_id` (lower-case prefix and 32
    hex digits) so :func:`jarvis.core.ids.is_id` still accepts them, but they are
    generated from a counter instead of a random source.
    """
    counter = itertools.count(1)
    return lambda: f'{prefix}_{next(counter):032x}'
