"""Energy-based voice activity detection.

Speech is detected from frame energy: a frame whose RMS energy reaches the threshold
counts as speech. A start is reported after `min_speech_frames` consecutive speech
frames; a stop is reported after `hangover_frames` consecutive silent frames, so a
short gap inside one utterance does not end it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from .models import AudioFrame, VadEvent, VadEventType, deterministic_ids


class VadConfig(BaseModel):
    """How the detector behaves."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    #: Length of one frame in milliseconds.
    frame_ms: int = Field(default=20, ge=1, le=1000)
    #: RMS energy at or above which a frame counts as speech.
    energy_threshold: float = Field(default=0.01, ge=0.0, le=1.0)
    #: Silent frames needed before the speech is reported as finished.
    hangover_frames: int = Field(default=10, ge=1, le=100)
    #: Consecutive speech frames needed before speech is reported as started.
    min_speech_frames: int = Field(default=3, ge=1, le=100)
    sample_rate: int = 16000


def frame_energy(samples: Sequence[int]) -> float:
    """RMS energy of signed 16-bit samples, normalised to 0..1."""
    if not samples:
        return 0.0
    total = 0
    for value in samples:
        total += value * value
    return math.sqrt(total / len(samples)) / 32768.0


class VoiceActivityDetector:
    """Reports speech start and speech end from a stream of captured frames."""

    def __init__(
        self,
        *,
        config: VadConfig | None = None,
        clock: Callable[[], float] = now,
        id_factory: Callable[[], str] | None = None,
    ):
        self._config = config or VadConfig()
        self._clock = clock
        self._ids = id_factory or deterministic_ids('vad')
        self._speaking = False
        self._speech_frames = 0
        self._silent_frames = 0
        self._started_at: float | None = None
        self._events = 0

    @property
    def config(self) -> VadConfig:
        """The detector's configuration."""
        return self._config

    @property
    def speaking(self) -> bool:
        """True while speech is in progress."""
        return self._speaking

    @property
    def events(self) -> int:
        """How many boundaries have been reported."""
        return self._events

    def process(self, frame: AudioFrame) -> VadEvent | None:
        """Feed one captured frame. Returns a boundary event or `None`."""
        energy = frame_energy(frame.samples)
        if energy >= self._config.energy_threshold:
            self._speech_frames += 1
            self._silent_frames = 0
            if not self._speaking and self._speech_frames >= self._config.min_speech_frames:
                self._speaking = True
                self._started_at = frame.timestamp
                self._events += 1
                return VadEvent(
                    event_id=self._ids(),
                    kind=VadEventType.SPEECH_START,
                    at=frame.timestamp,
                    energy=round(energy, 6),
                )
            return None

        self._silent_frames += 1
        self._speech_frames = 0
        if self._speaking and self._silent_frames >= self._config.hangover_frames:
            self._speaking = False
            duration_ms = None
            if self._started_at is not None:
                duration_ms = int(round((frame.timestamp - self._started_at) * 1000))
            self._started_at = None
            self._events += 1
            return VadEvent(
                event_id=self._ids(),
                kind=VadEventType.SPEECH_END,
                at=frame.timestamp,
                energy=round(energy, 6),
                duration_ms=duration_ms,
            )
        return None

    def reset(self) -> None:
        """Forget the current utterance."""
        self._speaking = False
        self._speech_frames = 0
        self._silent_frames = 0
        self._started_at = None
