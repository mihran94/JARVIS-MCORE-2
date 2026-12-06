"""The voice service: the one object the app, the API and the HUD talk to.

It owns the provider registry, the selector, the cost guard, the device manager and
the conversation session, and it exposes the capability report.

The service never executes a task. It produces a plan request and hands it to the
caller, which decides whether to pass it to the task layer.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from math import isfinite
from time import monotonic
from typing import Any

from ..core.clock import now
from ..core.errors import Refused
from ..core.ids import new_id
from .adapters import build_default_providers
from .audio_modes import AudioProcessingRequest, plan_audio_processing
from .base import make_session_spec
from .capability import capability_report
from .context import ConversationContext, assemble_context
from .conversation import ConversationSession
from .costs import CostGuard
from .credentials import CredentialStore
from .devices import AudioDeviceManager, CaptureGate, DeviceBackendState, DeviceBackendStatus
from .duplex import DuplexGuard
from .language import LanguageDetection, detect_language
from .models import AudioChunk, SelectionDecision, VoicePlanRequest
from .planning import plan_from_transcript
from .selection import DecisionRecorder, ProviderSelector
from .streaming import ChunkStream, TranscriptAssembler
from .vad import VoiceActivityDetector
from .wake import WakeWordDetector


class VoiceService:
    """The voice stack, assembled and ready to use."""

    def __init__(
        self,
        *,
        providers: Mapping[str, object],
        selector: ProviderSelector,
        cost_guard: CostGuard,
        devices: AudioDeviceManager,
        conversation: ConversationSession,
        credentials: CredentialStore | None = None,
        clock: Callable[[], float] = now,
    ):
        self.providers = dict(providers)
        #: The credential store, so the owner-facing settings can report presence
        #: without ever reading a value.
        self.credentials = credentials
        self.selector = selector
        self.cost_guard = cost_guard
        self.devices = devices
        self.conversation = conversation
        self._clock = clock

    @classmethod
    def create(
        cls,
        *,
        credentials: CredentialStore | None = None,
        transports: Mapping[str, Callable[[Any], Any]] | None = None,
        local_chunks: Sequence[AudioChunk] = (),
        devices: AudioDeviceManager | None = None,
        cost_policies: Mapping[str, Any] | None = None,
        recorder: DecisionRecorder | None = None,
        clock: Callable[[], float] = now,
        max_turns: int = 12,
        max_interruptions: int = 3,
        session_id: str | None = None,
    ) -> VoiceService:
        """Build the standard voice service.

        Everything that touches the outside world is injected: the credential store,
        the transports, the devices and the clock. Without a credential the remote
        providers stay 'not_authorised'.
        """
        providers = build_default_providers(
            credentials=credentials,
            transports=transports,
            local_chunks=local_chunks,
            clock=clock,
        )
        selector = ProviderSelector(providers, recorder=recorder, clock=clock)
        cost_guard = CostGuard(policies=cost_policies, clock=clock)
        conversation = ConversationSession(
            session_id=session_id,
            max_turns=max_turns,
            max_interruptions=max_interruptions,
            clock=clock,
            recorder=recorder,
        )
        return cls(
            providers=providers,
            selector=selector,
            cost_guard=cost_guard,
            devices=devices if devices is not None else AudioDeviceManager(_EmptyDeviceBackend()),
            conversation=conversation,
            credentials=credentials,
            clock=clock,
        )

    # ------------------------------------------------------------------ provider
    def provider_ids(self) -> tuple[str, ...]:
        """Every registered provider id, sorted."""
        return self.selector.provider_ids()

    def select_provider(
        self,
        *,
        provider_id: str | None = None,
        required_languages: tuple[str, ...] = (),
    ) -> SelectionDecision:
        """Select a provider and record the decision."""
        return self.selector.select(provider_id=provider_id, required_languages=required_languages)

    def open_session(
        self,
        *,
        provider_id: str | None = None,
        languages: tuple[str, ...] = (),
        sample_rate: int = 16000,
        audio: AudioProcessingRequest | None = None,
        estimated_cost: float | None = None,
        session_id: str | None = None,
    ):
        """Open a streaming session with the selected provider.

        The provider is selected and recorded first, the spend is checked against the
        ceiling, and the audio modes are checked against the backend's capabilities.
        A refusal happens before any session is opened.
        """
        decision = self.select_provider(provider_id=provider_id, required_languages=languages)
        provider = self.providers[decision.provider_id]
        capabilities = provider.capabilities()

        # A caller's omitted/zero estimate is not proof of a free, non-billable
        # vendor stream. No remote free entitlement is verified by this service.
        if estimated_cost is not None and (
            isinstance(estimated_cost, bool)
            or not isinstance(estimated_cost, (int, float))
            or not isfinite(estimated_cost)
        ):
            raise Refused('A finite session cost estimate is required')
        # The capability flag describes observed network readiness; an injected
        # transport can open a socket before that flag is true. Only the known
        # offline provider is exempt from the remote estimate requirement.
        local_only = decision.provider_id == 'local' and not capabilities.network
        if not local_only and (estimated_cost is None or estimated_cost <= 0):
            raise Refused('Live voice requires a positive cost estimate and an owner-approved budget')
        self.cost_guard.check(
            decision.provider_id, estimated_cost=0.0 if estimated_cost is None else estimated_cost,
        )

        echo = False
        noise = False
        gain = 'off'
        if audio is not None:
            plan = plan_audio_processing(audio, capabilities, provider_id=decision.provider_id)
            echo = plan.echo_cancellation
            noise = plan.noise_suppression
            gain = plan.gain_control.value

        spec = make_session_spec(
            decision.provider_id,
            session_id=session_id or new_id('ses'),
            created_at=self._clock(),
            languages=languages,
            sample_rate=sample_rate,
            echo_cancellation=echo,
            noise_suppression=noise,
            gain_control=gain,
        )
        return provider.open_session(spec)

    def guard_duplex(
        self,
        capture: CaptureGate,
        *,
        wake: WakeWordDetector,
        vad: VoiceActivityDetector,
        abort_output: Callable[[], None],
        clock: Callable[[], float] = monotonic,
    ) -> DuplexGuard:
        """Attach local control logic to an explicitly opened audio session.

        This does not open a device, authorize a provider or start a loop.
        """
        return DuplexGuard(
            capture, wake=wake, vad=vad, conversation=self.conversation, abort_output=abort_output, clock=clock,
        )

    # ------------------------------------------------------------------- speech
    def transcribe(self, chunks: Sequence[AudioChunk], *, session_id: str = 'ses_voice') -> str:
        """Assemble the transcript of a chunk sequence."""
        assembler = TranscriptAssembler(session_id=session_id)
        for chunk in chunks:
            assembler.feed(chunk)
        return assembler.text

    def detect(self, transcript: str | None, metadata: Mapping[str, Any] | None = None) -> LanguageDetection:
        """Detect the language of a transcript or of a chunk."""
        return detect_language(transcript, metadata)

    def plan(
        self,
        transcript: str,
        *,
        language: str | None = None,
        confidence: float = 1.0,
        wake_triggered: bool = False,
    ) -> VoicePlanRequest:
        """Turn a transcript into a plan request. Executes nothing."""
        return plan_from_transcript(
            transcript,
            language=language,
            confidence=confidence,
            wake_triggered=wake_triggered,
        )

    def context(self, entries, *, max_chars: int = 4000, system_prompt: str | None = None) -> ConversationContext:
        """Assemble the bounded, redacted context."""
        return assemble_context(entries, max_chars=max_chars, system_prompt=system_prompt, clock=self._clock)

    # ------------------------------------------------------------------- reports
    def capability_report(self) -> dict[str, Any]:
        """The honest status of every voice capability."""
        return capability_report(providers=self.providers, devices=self.devices, clock=self._clock)

    def usage(self) -> dict[str, Any]:
        """The spend of every provider against its ceiling."""
        return self.cost_guard.report()

    def stream(self, chunks) -> ChunkStream:
        """Wrap a chunk sequence in a stream."""
        return ChunkStream(chunks)

    def records(self) -> dict[str, Any]:
        """A summary of the voice stack for the HUD."""
        return {
            'providers': self.provider_ids(),
            'conversation': self.conversation.records(),
            'selections': len(self.selector.history()),
            'usage': self.usage(),
        }


class _EmptyDeviceBackend:
    """A device backend with no devices. The default until one is injected."""

    def list_devices(self) -> tuple:
        """No devices are configured."""
        return ()

    def open_capture(self, device_id: str):
        """Refuses: there is no device backend."""
        raise Refused('No audio device backend is configured')

    def status(self) -> DeviceBackendStatus:
        """Reports that there is no backend at all."""
        return DeviceBackendStatus(
            backend='none',
            state=DeviceBackendState.UNAVAILABLE,
            detail='no audio device backend is configured',
            device_count=0,
        )
