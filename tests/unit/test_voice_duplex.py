"""Contract tests for the M-CORE local duplex guard; no microphone or provider."""

from jarvis.voice.devices import CaptureGate, CountingCapture
from jarvis.voice.models import AudioFrame, ConversationState
from jarvis.voice.service import VoiceService
from jarvis.voice.vad import VadConfig, VoiceActivityDetector
from jarvis.voice.wake import WakeWordConfig, WakeWordDetector, WakeWordTemplate

ECHO = (1500, -1500, 1500, -1500) * 400
OWNER = (1200, 1200, -1200, -1200) * 400


def frame(samples=ECHO, *, timestamp=0, **kwargs):
    return AudioFrame(frame_id='test', index=0, timestamp=timestamp, samples=samples, **kwargs)


def setup(*frames):
    time = [0.0]
    capture = CountingCapture('mic', frames)
    gate = CaptureGate(capture)
    stops = []
    service = VoiceService.create(clock=lambda: time[0])
    wake = WakeWordDetector(
        [WakeWordTemplate(samples=ECHO)], config=WakeWordConfig(window_ms=100, min_consecutive_frames=1),
        clock=lambda: time[0],
    )
    vad = VoiceActivityDetector(config=VadConfig(min_speech_frames=2))
    duplex = service.guard_duplex(gate, wake=wake, vad=vad, abort_output=lambda: stops.append(True), clock=lambda: time[0])
    return service.conversation, duplex, capture, gate, stops, time


def speak(conversation):
    conversation.start()
    conversation.begin_turn()
    conversation.speak()


def test_reference_echo_and_reverberation_do_not_wake():
    conversation, duplex, _, _, stops, time = setup(*(frame() for _ in range(4)))
    speak(conversation)
    assert duplex.read(aligned_reference=frame()).interruption is None
    conversation.finish_turn()
    time[0] = 0.1
    assert duplex.read().wake is None
    time[0] = 0.2
    assert duplex.read().wake is None
    time[0] = 0.5
    assert duplex.read().wake is not None
    assert stops == []


def test_overlapping_speech_stops_output_once_without_waking():
    mixed = frame(tuple(e // 2 + o for e, o in zip(ECHO, OWNER, strict=True)))
    conversation, duplex, _, _, stops, _ = setup(frame(tuple(e // 2 for e in ECHO)), mixed, mixed, mixed)
    speak(conversation)
    reference = frame()
    assert duplex.read(aligned_reference=reference).interruption is None
    assert duplex.read(aligned_reference=reference).interruption is None
    result = duplex.read(aligned_reference=reference)
    assert result.wake is None and result.interruption is not None
    assert conversation.state == ConversationState.INTERRUPTED
    assert conversation.playback.cancelled
    assert duplex.read(aligned_reference=reference).interruption is None
    assert stops == [True]


def test_missing_or_mismatched_playback_reference_does_not_guess():
    conversation, duplex, _, _, stops, _ = setup(*(frame(OWNER) for _ in range(4)))
    speak(conversation)
    for reference in (None, frame(sample_rate=48000), frame((0,) * len(ECHO)), frame(timestamp=0.1)):
        result = duplex.read(aligned_reference=reference)
        assert result.wake is None and result.interruption is None
    assert conversation.playback.playing and not stops


def test_mute_reads_no_frames_and_resets_interrupt_debounce():
    conversation, duplex, capture, gate, stops, _ = setup(*(frame(OWNER) for _ in range(3)))
    speak(conversation)
    assert duplex.read(aligned_reference=frame()).interruption is None
    gate.set_muted(True)
    assert duplex.read(aligned_reference=frame()).interruption is None
    assert capture.read_count == 1
    gate.set_muted(False)
    assert duplex.read(aligned_reference=frame()).interruption is None
    assert duplex.read(aligned_reference=frame()).interruption is not None
    assert stops == [True]


def test_final_buffered_output_inhibits_wake_even_without_capture_during_playback():
    conversation, duplex, _, _, _, time = setup(frame(), frame())
    speak(conversation)
    duplex.note_playback()
    conversation.finish_turn()
    time[0] = 0.3
    assert duplex.read().wake is None
    time[0] = 0.4
    assert duplex.read().wake is not None
