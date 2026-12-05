"""Groq voice adapter.

Groq is declared as a fast transcription and speech backend. It is not declared as a
live duplex audio backend, so it never claims live audio.
"""

from __future__ import annotations

from collections.abc import Callable

from ..base import BaseVoiceProvider
from ..credentials import CredentialStore
from ..models import CostClass, LatencyClass, VoiceCapabilities

GROQ_LANGUAGES: tuple[str, ...] = ('en', 'fr')

GROQ_CAPABILITIES = VoiceCapabilities(
    provider_id='groq',
    title='Groq speech and transcription',
    streaming_input=True,
    streaming_output=True,
    live_audio=False,
    transcription=True,
    languages=GROQ_LANGUAGES,
    echo_cancellation=False,
    noise_suppression=False,
    gain_control=False,
    network=False,
    cost_class=CostClass.LOW,
    latency_class=LatencyClass.FAST,
    evidence='declared from the vendor documentation; no live call was made in this build',
)


class GroqProvider(BaseVoiceProvider):
    """Groq adapter. Refuses to open a session without a credential."""

    requires_credential = True

    def __init__(
        self,
        *,
        credentials: CredentialStore | None = None,
        transport_factory: Callable[[object], object] | None = None,
        clock: Callable[[], float] | None = None,
    ):
        kwargs: dict[str, object] = {'credentials': credentials, 'transport_factory': transport_factory}
        if clock is not None:
            kwargs['clock'] = clock
        super().__init__(capabilities=GROQ_CAPABILITIES, **kwargs)
