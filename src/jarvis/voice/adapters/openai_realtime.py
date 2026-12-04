"""OpenAI realtime voice adapter.

Declared capabilities only. The adapter never calls the vendor: it needs a credential
to be considered authorised and an injected transport to move any bytes.
"""

from __future__ import annotations

from collections.abc import Callable

from ..base import BaseVoiceProvider
from ..credentials import CredentialStore
from ..models import CostClass, LatencyClass, VoiceCapabilities

OPENAI_LANGUAGES: tuple[str, ...] = ('en', 'fr')

OPENAI_CAPABILITIES = VoiceCapabilities(
    provider_id='openai',
    title='OpenAI realtime voice',
    streaming_input=True,
    streaming_output=True,
    live_audio=True,
    transcription=True,
    languages=OPENAI_LANGUAGES,
    echo_cancellation=True,
    noise_suppression=True,
    gain_control=True,
    network=False,
    cost_class=CostClass.MEDIUM,
    latency_class=LatencyClass.REALTIME,
    evidence='declared from the vendor documentation; no live call was made in this build',
)


class OpenAIRealtimeProvider(BaseVoiceProvider):
    """OpenAI adapter. Refuses to open a session without a credential."""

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
        super().__init__(capabilities=OPENAI_CAPABILITIES, **kwargs)
