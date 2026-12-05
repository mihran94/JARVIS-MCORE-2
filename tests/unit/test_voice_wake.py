"""The "Hey Jarvis" wake word detector."""

from __future__ import annotations

import pytest

from jarvis.core.errors import ValidationFailed
from jarvis.voice.models import AudioFrame
from jarvis.voice.wake import (
    WakeWordConfig,
    WakeWordDetector,
    WakeWordTemplate,
    normalised_correlation,
)

#: The correlation window used by the tests: 100 ms at 16 kHz.
WINDOW = 1600
TEMPLATE_SAMPLES = (1000,) * 64


class Clock:
    """A clock the test moves by hand."""

    def __init__(self, start: float = 0.0):
        self.now = start

    def __call__(self) -> float:
        return self.now


def frame(values, *, index: int = 0, timestamp: float = 0.0) -> AudioFrame:
    return AudioFrame(
        frame_id=f'frm_{index}',
        index=index,
        timestamp=timestamp,
        samples=tuple(values),
        sample_rate=16000,
    )


def tone(count: int, value: int = 1000) -> list[int]:
    return [value] * count


def detector(clock: Clock | None = None, **overrides) -> WakeWordDetector:
    config = WakeWordConfig(
        threshold=0.6,
        near_miss_margin=0.15,
        min_consecutive_frames=2,
        cooldown_seconds=2.0,
        window_ms=100,
        sample_rate=16000,
    )
    return WakeWordDetector(
        [WakeWordTemplate(phrase='hey jarvis', samples=TEMPLATE_SAMPLES)],
        config=config.model_copy(update=overrides) if overrides else config,
        clock=clock or Clock(),
    )


def test_the_detector_needs_a_template():
    with pytest.raises(ValidationFailed):
        WakeWordDetector([])


def test_a_matching_phrase_triggers_after_two_frames():
    clock = Clock()
    wake = detector(clock)
    assert wake.process(frame(tone(WINDOW), index=0)) is None
    event = wake.process(frame(tone(WINDOW), index=1))
    assert event is not None
    assert event.phrase == 'hey jarvis'
    assert event.confidence == pytest.approx(1.0)
    assert wake.stats()['triggers'] == 1


def test_silence_never_triggers():
    wake = detector()
    for index in range(5):
        assert wake.process(frame(tone(WINDOW, 0), index=index)) is None
    assert wake.stats()['triggers'] == 0


def test_a_near_miss_is_counted_but_never_triggers():
    wake = detector()
    pattern = [1000, 0, 0, 0] * (WINDOW // 4)
    for index in range(4):
        assert wake.process(frame(pattern, index=index)) is None
    stats = wake.stats()
    assert stats['triggers'] == 0
    assert stats['near_misses'] >= 1


def test_a_higher_threshold_rejects_a_weak_match():
    wake = detector(threshold=0.95)
    pattern = [1000, 0, 0, 0] * (WINDOW // 4)
    for index in range(4):
        wake.process(frame(pattern, index=index))
    assert wake.stats()['triggers'] == 0


def test_a_trigger_inside_the_cooldown_is_suppressed():
    clock = Clock()
    wake = detector(clock)
    wake.process(frame(tone(WINDOW), index=0))
    assert wake.process(frame(tone(WINDOW), index=1)) is not None

    clock.now = 1.0
    wake.process(frame(tone(WINDOW), index=2))
    assert wake.process(frame(tone(WINDOW), index=3)) is None
    assert wake.stats()['suppressed'] == 1
    assert wake.stats()['triggers'] == 1


def test_a_trigger_after_the_cooldown_is_allowed_again():
    clock = Clock()
    wake = detector(clock)
    wake.process(frame(tone(WINDOW), index=0))
    wake.process(frame(tone(WINDOW), index=1))

    clock.now = 5.0
    wake.process(frame(tone(WINDOW), index=2))
    event = wake.process(frame(tone(WINDOW), index=3))
    assert event is not None
    assert wake.stats()['triggers'] == 2


def test_the_energy_gate_ignores_quiet_frames():
    wake = detector(energy_gate=0.02)
    for index in range(4):
        wake.process(frame(tone(WINDOW, 100), index=index))
    assert wake.stats()['triggers'] == 0


def test_the_detector_can_be_reset():
    wake = detector()
    wake.process(frame(tone(WINDOW), index=0))
    wake.process(frame(tone(WINDOW), index=1))
    wake.reset()
    assert wake.stats()['triggers'] == 0


def test_the_correlation_of_a_signal_with_itself_is_one():
    assert normalised_correlation(TEMPLATE_SAMPLES, TEMPLATE_SAMPLES) == pytest.approx(1.0)


def test_the_correlation_of_silence_is_zero():
    assert normalised_correlation((0,) * 64, (0,) * 64) == 0.0
    assert normalised_correlation((0,) * 64, TEMPLATE_SAMPLES) == 0.0


def test_mismatched_lengths_do_not_correlate():
    assert normalised_correlation((1, 2), (1, 2, 3)) == 0.0
