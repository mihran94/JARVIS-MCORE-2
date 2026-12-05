"""Echo cancellation, noise suppression and gain modes.

A backend declares which of the three it can do. A request for a mode the backend
cannot honour is refused before anything is started: the voice stack never claims a
mode it does not have.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from ..core.errors import Refused
from .models import VoiceCapabilities


class AudioMode(StrEnum):
    """The strength of an audio processing mode."""

    OFF = 'off'
    AUTO = 'auto'
    STRONG = 'strong'


class AudioProcessingRequest(BaseModel):
    """What the caller asks the backend to do to the audio."""

    model_config = ConfigDict(extra='forbid')

    echo_cancellation: bool = False
    noise_suppression: bool = False
    gain_control: AudioMode = AudioMode.OFF


class AudioProcessingPlan(BaseModel):
    """What the backend will actually do."""

    model_config = ConfigDict(extra='forbid')

    provider_id: str
    echo_cancellation: bool
    noise_suppression: bool
    gain_control: AudioMode
    applied: tuple[str, ...] = ()
    refused: tuple[str, ...] = ()
    detail: str = ''


def supported_audio_modes(capabilities: VoiceCapabilities) -> dict[str, bool]:
    """Which audio modes this backend supports."""
    return {
        'echo_cancellation': bool(capabilities.echo_cancellation),
        'noise_suppression': bool(capabilities.noise_suppression),
        'gain_control': bool(capabilities.gain_control),
    }


def plan_audio_processing(
    request: AudioProcessingRequest,
    capabilities: VoiceCapabilities,
    *,
    provider_id: str | None = None,
) -> AudioProcessingPlan:
    """Turn a request into a plan the backend can honour.

    Raises :class:`jarvis.core.errors.Refused` when the request asks for a mode the
    backend does not support. The refusal happens before any session is opened, so no
    session ever runs with a mode that is only pretended.
    """
    provider = provider_id or capabilities.provider_id
    unsupported: list[str] = []
    if request.echo_cancellation and not capabilities.echo_cancellation:
        unsupported.append('echo_cancellation')
    if request.noise_suppression and not capabilities.noise_suppression:
        unsupported.append('noise_suppression')
    if request.gain_control != AudioMode.OFF and not capabilities.gain_control:
        unsupported.append('gain_control')

    if unsupported:
        raise Refused(
            f'Voice provider {provider!r} does not support: ' + ', '.join(unsupported)
        )

    applied = []
    if request.echo_cancellation:
        applied.append('echo_cancellation')
    if request.noise_suppression:
        applied.append('noise_suppression')
    if request.gain_control != AudioMode.OFF:
        applied.append(f'gain_control={request.gain_control.value}')

    return AudioProcessingPlan(
        provider_id=provider,
        echo_cancellation=request.echo_cancellation,
        noise_suppression=request.noise_suppression,
        gain_control=request.gain_control,
        applied=tuple(applied),
        refused=(),
        detail='requested modes are supported by this backend',
    )
