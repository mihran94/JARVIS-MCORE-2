"""Energy based voice activity detection."""

from __future__ import annotations

from jarvis.voice.models import AudioFrame, VadEventType
from jarvis.voice.vad import VadConfig, VoiceActivityDetector, frame_energy


class Clock:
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


def detector(**overrides) -> VoiceActivityDetector:
    config = VadConfig(
        frame_ms=20,
        energy_threshold=0.01,
        hangover_frames=3,
        min_speech_frames=2,
        sample_rate=16000,
    )
    return VoiceActivityDetector(config=config.model_copy(update=overrides) if overrides else config)


def test_the_energy_of_silence_is_zero():
    assert frame_energy((0,) * 320) == 0.0
    assert frame_energy(()) == 0.0


def test_the_energy_of_a_loud_frame_is_above_the_threshold():
    assert frame_energy((10000,) * 320) > 0.01


def test_speech_start_is_reported_after_the_minimum_frames():
    vad = detector()
    assert vad.process(frame([10000] * 320, index=0)) is None
    event = vad.process(frame([10000] * 320, index=1, timestamp=0.02))
    assert event is not None
    assert event.kind is VadEventType.SPEECH_START
    assert vad.speaking is True


def test_speech_end_is_reported_after_the_hangover():
    vad = detector()
    vad.process(frame([10000] * 320, index=0))
    vad.process(frame([10000] * 320, index=1, timestamp=0.02))
    assert vad.process(frame([0] * 320, index=2, timestamp=0.04)) is None
    assert vad.process(frame([0] * 320, index=3, timestamp=0.06)) is None
    event = vad.process(frame([0] * 320, index=4, timestamp=0.08))
    assert event is not None
    assert event.kind is VadEventType.SPEECH_END
    assert event.duration_ms == 60
    assert vad.speaking is False


def test_a_short_gap_inside_one_utterance_does_not_end_it():
    vad = detector()
    vad.process(frame([10000] * 320, index=0))
    vad.process(frame([10000] * 320, index=1, timestamp=0.02))
    assert vad.process(frame([0] * 320, index=2, timestamp=0.04)) is None
    assert vad.process(frame([0] * 320, index=3, timestamp=0.06)) is None
    assert vad.process(frame([10000] * 320, index=4, timestamp=0.08)) is None
    assert vad.speaking is True
    assert vad.events == 1


def test_silence_never_reports_a_start():
    vad = detector()
    for index in range(5):
        assert vad.process(frame([0] * 320, index=index)) is None
    assert vad.events == 0


def test_a_higher_threshold_ignores_a_quiet_frame():
    vad = detector(energy_threshold=0.5)
    for index in range(5):
        vad.process(frame([10000] * 320, index=index))
    assert vad.events == 0


def test_the_detector_can_be_reset():
    vad = detector()
    vad.process(frame([10000] * 320, index=0))
    vad.process(frame([10000] * 320, index=1))
    assert vad.speaking is True
    vad.reset()
    assert vad.speaking is False
