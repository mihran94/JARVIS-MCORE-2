"""JARVIS voice: intelligence and live voice (Phase 2).

The package is split into small, honest parts:

* 'providers'      one adapter contract, five backends, no network call
* 'selection'     explicit, recorded provider selection with a scoring function
* 'streaming'     typed chunk streams for audio in, audio out and transcripts
* 'wake'          the "Hey Jarvis" detector, with threshold, near misses and cooldown
* 'vad'           energy based speech start and stop with a hangover
* 'conversation'  the session state machine, barge-in and bounded interruptions
* 'devices'       device enumeration, selection, recovery and the capture gate
* 'audio_modes'   echo cancellation, noise suppression and gain modes
* 'language'      Tamil, Tanglish, English and French detection
* 'context'       bounded, redacted conversation context
* 'planning'      transcript to a typed plan request; executes nothing
* 'resilience'    bounded retries, recorded fallback and a hard stop
* 'costs'         per-provider spend ceilings and usage counters

Everything is deterministic: clocks, devices, transports and templates are injected,
and nothing here reads the wall clock or the network on its own.
"""

from __future__ import annotations

from .adapters import (
    GeminiLiveProvider,
    GroqProvider,
    LocalProvider,
    MiniMaxProvider,
    OpenAIRealtimeProvider,
    build_default_providers,
)
from .agent import (
    FixtureSpeaker,
    SessionSpeaker,
    Speaker,
    VoiceAgent,
    VoiceTurn,
)
from .audio_modes import (
    AudioMode,
    AudioProcessingPlan,
    AudioProcessingRequest,
    plan_audio_processing,
    supported_audio_modes,
)
from .base import (
    BaseVoiceProvider,
    VoiceProvider,
    VoiceTransport,
    VoiceTransportSession,
    make_session_spec,
)
from .capability import capability_report
from .context import assemble_context, context_text
from .conversation import (
    TERMINAL,
    TRANSITIONS,
    ConversationSession,
    PlaybackController,
    assert_transition,
    can_transition,
)
from .costs import CostGuard
from .credentials import (
    CREDENTIAL_ENV_VARS,
    CredentialStore,
    EnvironmentCredentialStore,
    InMemoryCredentialStore,
)
from .devices import (
    AudioDeviceBackend,
    AudioDeviceManager,
    CaptureGate,
    CountingCapture,
    FixtureAudioBackend,
)
from .language import SUPPORTED_LANGUAGES, detect_language, normalise_language
from .microphone import SoundDeviceBackend, sounddevice_backend
from .models import (
    AudioChunk,
    AudioDevice,
    AudioDeviceKind,
    AudioFrame,
    CapabilityState,
    ChunkKind,
    ContextEntry,
    ContextRole,
    ConversationContext,
    ConversationState,
    CostClass,
    CostPolicy,
    DeviceRecoveryOutcome,
    FallbackRecord,
    InterruptionRecord,
    LanguageDetection,
    LatencyClass,
    ProviderScore,
    ProviderStatus,
    RecoveryStatus,
    ResilienceOutcome,
    SelectionDecision,
    TranscriptDelta,
    TurnRecord,
    UsageCounter,
    VoiceCapabilities,
    VoiceHealth,
    VoicePlanRequest,
    VoiceSessionSpec,
    WakeEvent,
    deterministic_ids,
)
from .planning import (
    MAX_GOAL_CHARS,
    SUPPORTED_LOCALES,
    SUPPORTED_SOURCES,
    describe_plan,
    plan_from_transcript,
)
from .resilience import RetryPolicy, VoiceResilience
from .selection import (
    DEFAULT_WEIGHTS,
    DecisionRecorder,
    ProviderSelector,
    ScoreWeights,
    score_provider,
)
from .service import VoiceService
from .streaming import (
    ChunkStream,
    FixtureTransport,
    FixtureTransportSession,
    TranscriptAssembler,
    build_fixture_chunks,
    transcript_text,
)
from .transports import (
    GeminiLiveConfig,
    GeminiLiveTransport,
    GroqConfig,
    GroqTransport,
    LocalOfflineTransport,
    MiniMaxConfig,
    MiniMaxTransport,
    OpenAIRealtimeConfig,
    OpenAIRealtimeTransport,
    TransportState,
    TransportStatus,
    live_transports,
)
from .vad import VadConfig, VadEvent, VadEventType, VoiceActivityDetector, frame_energy
from .wake import WakeWordConfig, WakeWordDetector, WakeWordTemplate, normalised_correlation

__all__ = [
    'AudioChunk',
    'GeminiLiveConfig',
    'GeminiLiveTransport',
    'GroqConfig',
    'GroqTransport',
    'LocalOfflineTransport',
    'MiniMaxConfig',
    'MiniMaxTransport',
    'OpenAIRealtimeConfig',
    'OpenAIRealtimeTransport',
    'SoundDeviceBackend',
    'TransportState',
    'TransportStatus',
    'live_transports',
    'sounddevice_backend',
    'AudioDevice',
    'AudioDeviceBackend',
    'AudioDeviceKind',
    'AudioDeviceManager',
    'AudioFrame',
    'AudioMode',
    'AudioProcessingPlan',
    'AudioProcessingRequest',
    'BaseVoiceProvider',
    'CREDENTIAL_ENV_VARS',
    'CapabilityState',
    'CaptureGate',
    'ChunkKind',
    'ChunkStream',
    'ContextEntry',
    'ContextRole',
    'ConversationContext',
    'ConversationSession',
    'ConversationState',
    'CostClass',
    'CostGuard',
    'CostPolicy',
    'CountingCapture',
    'CredentialStore',
    'DEFAULT_WEIGHTS',
    'DecisionRecorder',
    'DeviceRecoveryOutcome',
    'EnvironmentCredentialStore',
    'FallbackRecord',
    'FixtureAudioBackend',
    'FixtureTransport',
    'FixtureTransportSession',
    'GeminiLiveProvider',
    'GroqProvider',
    'InMemoryCredentialStore',
    'InterruptionRecord',
    'LatencyClass',
    'LanguageDetection',
    'LocalProvider',
    'MAX_GOAL_CHARS',
    'MiniMaxProvider',
    'OpenAIRealtimeProvider',
    'PlaybackController',
    'ProviderScore',
    'ProviderSelector',
    'ProviderStatus',
    'RecoveryStatus',
    'ResilienceOutcome',
    'RetryPolicy',
    'SUPPORTED_LANGUAGES',
    'SUPPORTED_LOCALES',
    'SUPPORTED_SOURCES',
    'ScoreWeights',
    'SelectionDecision',
    'TERMINAL',
    'TRANSITIONS',
    'TranscriptAssembler',
    'TranscriptDelta',
    'TurnRecord',
    'UsageCounter',
    'VadConfig',
    'VadEvent',
    'VadEventType',
    'VoiceActivityDetector',
    'VoiceCapabilities',
    'VoiceHealth',
    'VoicePlanRequest',
    'VoiceProvider',
    'VoiceResilience',
    'VoiceService',
    'VoiceAgent',
    'VoiceTurn',
    'Speaker',
    'FixtureSpeaker',
    'SessionSpeaker',
    'VoiceSessionSpec',
    'VoiceTransport',
    'VoiceTransportSession',
    'WakeEvent',
    'WakeWordConfig',
    'WakeWordDetector',
    'WakeWordTemplate',
    'assemble_context',
    'assert_transition',
    'build_default_providers',
    'build_fixture_chunks',
    'can_transition',
    'capability_report',
    'context_text',
    'describe_plan',
    'deterministic_ids',
    'detect_language',
    'frame_energy',
    'make_session_spec',
    'normalise_language',
    'normalised_correlation',
    'plan_audio_processing',
    'plan_from_transcript',
    'score_provider',
    'supported_audio_modes',
    'transcript_text',
]
