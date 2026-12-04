"""Echo cancellation, noise suppression and gain modes."""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused
from jarvis.voice.adapters import GeminiLiveProvider, GroqProvider, LocalProvider, MiniMaxProvider
from jarvis.voice.audio_modes import (
    AudioMode,
    AudioProcessingRequest,
    plan_audio_processing,
    supported_audio_modes,
)


def test_the_supported_modes_are_declared_by_the_backend():
    modes = supported_audio_modes(GeminiLiveProvider().capabilities())
    assert modes == {'echo_cancellation': True, 'noise_suppression': True, 'gain_control': True}
    assert supported_audio_modes(LocalProvider().capabilities()) == {
        'echo_cancellation': False,
        'noise_suppression': False,
        'gain_control': False,
    }


def test_a_supported_request_is_planned():
    request = AudioProcessingRequest(
        echo_cancellation=True,
        noise_suppression=True,
        gain_control=AudioMode.AUTO,
    )
    plan = plan_audio_processing(request, GeminiLiveProvider().capabilities())
    assert plan.echo_cancellation is True
    assert plan.noise_suppression is True
    assert plan.gain_control is AudioMode.AUTO
    assert set(plan.applied) == {'echo_cancellation', 'noise_suppression', 'gain_control=auto'}
    assert plan.refused == ()


def test_everything_off_is_always_allowed():
    request = AudioProcessingRequest()
    plan = plan_audio_processing(request, LocalProvider().capabilities())
    assert plan.applied == ()
    assert plan.echo_cancellation is False


def test_an_unsupported_echo_cancellation_is_refused():
    request = AudioProcessingRequest(echo_cancellation=True)
    with pytest.raises(Refused) as excinfo:
        plan_audio_processing(request, LocalProvider().capabilities())
    assert 'echo_cancellation' in str(excinfo.value)


def test_an_unsupported_noise_suppression_is_refused():
    request = AudioProcessingRequest(noise_suppression=True)
    with pytest.raises(Refused):
        plan_audio_processing(request, GroqProvider().capabilities())


def test_an_unsupported_gain_mode_is_refused():
    request = AudioProcessingRequest(gain_control=AudioMode.AUTO)
    with pytest.raises(Refused):
        plan_audio_processing(request, MiniMaxProvider().capabilities())


def test_the_refusal_names_every_unsupported_mode():
    request = AudioProcessingRequest(
        echo_cancellation=True,
        noise_suppression=True,
        gain_control=AudioMode.STRONG,
    )
    with pytest.raises(Refused) as excinfo:
        plan_audio_processing(request, LocalProvider().capabilities())
    message = str(excinfo.value)
    assert 'echo_cancellation' in message
    assert 'noise_suppression' in message
    assert 'gain_control' in message


def test_the_plan_names_the_provider():
    plan = plan_audio_processing(AudioProcessingRequest(), GeminiLiveProvider().capabilities())
    assert plan.provider_id == 'gemini_live'
