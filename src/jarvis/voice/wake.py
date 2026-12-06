"""Wake-word detection for "Hey Jarvis".

The detector correlates the trailing window of captured samples against a template. It
is thresholded, energy-gated and cooldown-limited: a trigger is only reported when the
correlation reaches the configured threshold for the configured number of consecutive
frames. A trigger inside the cooldown window is counted and suppressed rather than
reported, and a near miss is counted so an operator can see how close a false positive
came.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import ValidationFailed
from .models import AudioFrame, WakeEvent, deterministic_ids

DEFAULT_PHRASE = 'hey jarvis'


class WakeWordTemplate(BaseModel):
    """One acoustic template for the wake phrase."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    phrase: str = DEFAULT_PHRASE
    samples: tuple[int, ...]
    sample_rate: int = Field(default=16000, ge=8000, le=48000)


class WakeWordConfig(BaseModel):
    """How the detector behaves."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    #: How close a score may be to the threshold and still count as a near miss.
    near_miss_margin: float = Field(default=0.15, ge=0.0, le=1.0)
    #: Consecutive frames above the threshold needed before a trigger is reported.
    min_consecutive_frames: int = Field(default=2, ge=1, le=20)
    #: Seconds during which a further trigger is suppressed.
    cooldown_seconds: float = Field(default=2.0, ge=0.0)
    #: Length of the correlation window in milliseconds.
    window_ms: int = Field(default=800, ge=100, le=5000)
    sample_rate: int = 16000
    #: Frames quieter than this gate energy are ignored entirely.
    energy_gate: float = Field(default=0.0, ge=0.0)


def normalised_correlation(left: Sequence[int], right: Sequence[int]) -> float:
    """Normalised cross-correlation of two equal-length sample sequences.

    Returns `0.0` when either sequence is silent, so silence never correlates.
    """
    if len(left) != len(right) or not left:
        return 0.0
    numerator = 0.0
    left_energy = 0.0
    right_energy = 0.0
    for a, b in zip(left, right, strict=True):
        numerator += a * b
        left_energy += a * a
        right_energy += b * b
    denominator = math.sqrt(left_energy * right_energy)
    if denominator == 0.0:
        return 0.0
    return numerator / denominator


class WakeWordDetector:
    """Detects the wake phrase in a stream of captured frames.

    The detector never raises for ordinary input: a frame that is too short, silent or
    below the threshold simply produces no event.
    """

    def __init__(
        self,
        templates: Sequence[WakeWordTemplate],
        *,
        config: WakeWordConfig | None = None,
        clock: Callable[[], float] = now,
        id_factory: Callable[[], str] | None = None,
    ):
        if not templates:
            raise ValidationFailed('At least one wake-word template is required')
        self._templates = tuple(templates)
        self._config = config or WakeWordConfig()
        self._clock = clock
        self._ids = id_factory or deterministic_ids('wke')
        self._buffer: list[int] = []
        self._consecutive = 0
        self._last_trigger_at: float | None = None
        self._triggers = 0
        self._near_misses = 0
        self._suppressed = 0
        self._samples_seen = 0

    @property
    def config(self) -> WakeWordConfig:
        """The detector's configuration."""
        return self._config

    def process(self, frame: AudioFrame) -> WakeEvent | None:
        """Feed one captured frame. Returns a trigger event or `None`.

        A trigger is reported only when the correlation reaches the threshold for
        `min_consecutive_frames` consecutive frames and the cooldown has expired.
        """
        window = self._window_size()
        self._buffer.extend(frame.samples[-window:])
        if len(self._buffer) > window:
            del self._buffer[:-window]
        self._samples_seen += len(frame.samples)
        if len(self._buffer) < window:
            return None
        tail = self._buffer[-window:]

        energy = _rms(tail)
        if energy < self._config.energy_gate:
            self._consecutive = 0
            return None

        correlation = self._best_correlation(tail)
        stamp = self._clock()

        if correlation >= self._config.threshold:
            self._consecutive += 1
            if self._consecutive < self._config.min_consecutive_frames:
                return None
            if self._last_trigger_at is not None:
                elapsed = stamp - self._last_trigger_at
                if elapsed < self._config.cooldown_seconds:
                    self._suppressed += 1
                    self._consecutive = 0
                    return None
            self._last_trigger_at = stamp
            self._triggers += 1
            self._consecutive = 0
            self._buffer = []
            return WakeEvent(
                event_id=self._ids(),
                phrase=self._templates[0].phrase,
                detected_at=stamp,
                confidence=round(min(1.0, max(0.0, correlation)), 4),
                sample_offset=self._samples_seen,
            )

        self._consecutive = 0
        if correlation >= self._config.threshold - self._config.near_miss_margin:
            self._near_misses += 1
        return None

    def stats(self) -> dict[str, float | int]:
        """How the detector has behaved so far.

        `near_misses` counts frames that scored just below the threshold, and
        `suppressed` counts triggers that arrived inside the cooldown window.
        """
        return {
            'triggers': self._triggers,
            'near_misses': self._near_misses,
            'suppressed': self._suppressed,
            'samples_seen': self._samples_seen,
        }

    def clear_pending(self) -> None:
        """Drop partial audio and detection streak without altering cooldown or counters."""
        self._buffer.clear()
        self._consecutive = 0

    def reset(self) -> None:
        """Forget the buffer and the counters, but keep the cooldown."""
        self._buffer = []
        self._consecutive = 0
        self._triggers = 0
        self._near_misses = 0
        self._suppressed = 0
        self._samples_seen = 0

    # ------------------------------------------------------------------ internals
    def _window_size(self) -> int:
        longest = max(len(template.samples) for template in self._templates)
        window = int(self._config.window_ms * self._config.sample_rate / 1000)
        return max(longest, window)

    def _best_correlation(self, tail: Sequence[int]) -> float:
        best = 0.0
        for template in self._templates:
            samples = template.samples
            if not samples or len(tail) < len(samples):
                continue
            score = normalised_correlation(tail[-len(samples) :], samples)
            best = max(best, score)
        return best


def _rms(samples: Sequence[int]) -> float:
    """Root mean square of signed 16-bit samples, normalised to 0..1."""
    if not samples:
        return 0.0
    total = 0
    for value in samples:
        total += value * value
    return math.sqrt(total / len(samples)) / 32768.0
