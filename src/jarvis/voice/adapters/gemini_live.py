"""Gemini Live: the first candidate backend for live voice.

The adapter declares what Gemini Live is documented to offer. It cannot verify that
claim from this machine, so the declaration is labelled as such in the capability
report, and the adapter refuses to open a session without a credential.
"""

from __future__ import annotations

from collections.abc import Callable

from ..base import BaseVoiceProvider
from ..credentials import CredentialStore
from ..models import CostClass, LatencyClass, VoiceCapabilities

#: Languages Gemini Live is declared to handle. Tanglish is not claimed: it is a
#: romanised Tamil and is handled by the local language detector, not by the backend.
GEMINI_LIVE_LANGUAGES: tuple[str, ...] = ('en', 'fr', 'ta')

GEMINI_LIVE_CAPABILITIES = VoiceCapabilities(
    provider_id='gemini_live',
    title='Gemini Live (Google)',
    streaming_input=True,
    streaming_output=True,
    live_audio=True,
    transcription=True,
    languages=GEMINI_LIVE_LANGUAGES,
    echo_cancellation=True,
    noise_suppression=True,
    gain_control=True,
    network=False,
    cost_class=CostClass.MEDIUM,
    latency_class=LatencyClass.REALTIME,
    evidence='declared from the vendor documentation; no live call was made in this build',
)


class GeminiLiveProvider(BaseVoiceProvider):
    """Gemini Live adapter. Refuses to open a session without a credential."""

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
        super().__init__(capabilities=GEMINI_LIVE_CAPABILITIES, **kwargs)
