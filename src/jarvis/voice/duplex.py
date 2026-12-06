"""Local wake suppression and reference-assisted barge-in for an explicit audio session.

The caller supplies a time-aligned speaker reference in the capture format, stamped at the same
point on the capture timeline. This
is a conservative gate, not a room echo canceller or a speaker recognizer. An
unqualified reference cannot authorize automatic barge-in. No frame is retained
by this gate, logged, or sent to a provider.
"""

from __future__ import annotations

from collections.abc import Callable
from math import isfinite
from time import monotonic

from pydantic import BaseModel, ConfigDict

from .conversation import ConversationSession
from .devices import CaptureGate
from .models import AudioFrame, ConversationState, InterruptionRecord, VadEventType, WakeEvent
from .vad import VoiceActivityDetector
from .wake import WakeWordDetector

# At most 100 ms of 48 kHz mono samples per decision.
_MAX_SAMPLES = 4800
_PLAYBACK_TAIL_SECONDS = 0.35


class DuplexEvents(BaseModel):
    """Only control events; no microphone payload leaves this local gate."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    wake: WakeEvent | None = None
    interruption: InterruptionRecord | None = None


def _residual(frame: AudioFrame, reference: AudioFrame | None) -> AudioFrame | None:
    if (
        reference is None
        or frame.channels != 1
        or reference.channels != 1
        or frame.sample_rate != reference.sample_rate
        or not isfinite(frame.timestamp)
        or not isfinite(reference.timestamp)
        or abs(frame.timestamp - reference.timestamp) > 0.005
        or not 0 < len(frame.samples) == len(reference.samples) <= _MAX_SAMPLES
        or any(not -32768 <= n <= 32767 for n in frame.samples)
        or any(not -32768 <= n <= 32767 for n in reference.samples)
    ):
        return None
    energy = sum(x * x for x in reference.samples)
    if not energy:
        return None
    pairs = zip(frame.samples, reference.samples, strict=True)
    gain = sum(x * y for x, y in pairs) / energy
    # Fit the single linear projection of reference into capture. It removes an
    # aligned copy even if the speaker volume or polarity differs.
    samples = tuple(
        max(-32768, min(32767, round(x - gain * y)))
        for x, y in zip(frame.samples, reference.samples, strict=True)
    )
    return frame.model_copy(update={'samples': samples})


class DuplexGuard:
    """Defaults to no automatic wake during playback and its bounded tail."""

    def __init__(
        self,
        capture: CaptureGate,
        *,
        wake: WakeWordDetector,
        vad: VoiceActivityDetector,
        conversation: ConversationSession,
        abort_output: Callable[[], None],
        clock: Callable[[], float] = monotonic,
    ):
        self._capture = capture
        self._wake = wake
        self._vad = vad
        self._conversation = conversation
        self._abort_output = abort_output
        self._clock = clock
        self._tail_until: float | None = None

    def note_playback(self) -> None:
        """Call after output is queued, including the final buffered block."""
        self._tail_until = self._clock() + _PLAYBACK_TAIL_SECONDS
        self._wake.clear_pending()

    def read(self, *, aligned_reference: AudioFrame | None = None) -> DuplexEvents:
        """Read at most one frame through the existing consent/mute gate."""
        state = self._conversation.state
        playing = self._conversation.playback.playing
        if playing:
            self.note_playback()
        frame = self._capture.read_frame()
        if frame is None:
            self._wake.clear_pending()
            self._vad.reset()
            return DuplexEvents()
        if playing and state == ConversationState.SPEAKING:
            residual = _residual(frame, aligned_reference)
            if residual is None or residual.sample_rate != self._vad.config.sample_rate:
                self._vad.reset()
                return DuplexEvents()
            event = self._vad.process(residual)
            if event is not None and event.kind == VadEventType.SPEECH_START:
                interrupted = self._conversation.interrupt(reason='speech over playback', source='duplex_vad')
                self.note_playback()
                self._abort_output()
                return DuplexEvents(interruption=interrupted)
            return DuplexEvents()
        self._vad.reset()
        if (
            state not in (ConversationState.IDLE, ConversationState.LISTENING)
            or (self._tail_until is not None and self._clock() < self._tail_until)
            or frame.channels != 1
            or frame.sample_rate != self._wake.config.sample_rate
            or len(frame.samples) > _MAX_SAMPLES
        ):
            self._wake.clear_pending()
            return DuplexEvents()
        return DuplexEvents(wake=self._wake.process(frame))
