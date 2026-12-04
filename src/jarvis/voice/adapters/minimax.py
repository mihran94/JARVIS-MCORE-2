"""MiniMax voice adapter.

Declared capabilities only. MiniMax is declared to handle Tamil and French as well as
English; that claim is not verified from this machine.
"""

from __future__ import annotations

from collections.abc import Callable

from ..base import BaseVoiceProvider
from ..credentials import CredentialStore
from ..models import CostClass, LatencyClass, VoiceCapabilities

MINIMAX_LANGUAGES: tuple[str, ...] = ('en', 'fr', 'ta')

MINIMAX_CAPABILITIES = VoiceCapabilities(
    provider_id='minimax',
    title='MiniMax realtime voice',
    streaming_input=True,
    streaming_output=True,
    live_audio=True,
    transcription=True,
    languages=MINIMAX_LANGUAGES,
    echo_cancellation=False,
    noise_suppression=True,
    gain_control=False,
    network=False,
    cost_class=CostClass.LOW,
    latency_class=LatencyClass.REALTIME,
    evidence='declared from the vendor documentation; no live call was made in this build',
)


class MiniMaxProvider(BaseVoiceProvider):
    """MiniMax adapter. Refuses to open a session without a credential."""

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
        super().__init__(capabilities=MINIMAX_CAPABILITIES, **kwargs)
