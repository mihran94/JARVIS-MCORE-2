"""The offline local adapter.

This adapter is the one that works without a credential: it is a fixture-driven,
local-only backend with no network, no model and no cost. It is what the HUD shows as
the provider that can actually be exercised today.
"""

from __future__ import annotations

from collections.abc import Callable

from ..base import BaseVoiceProvider
from ..credentials import CredentialStore
from ..models import CostClass, LatencyClass, VoiceCapabilities

LOCAL_LANGUAGES: tuple[str, ...] = ('en', 'fr', 'ta', 'tanglish')

LOCAL_CAPABILITIES = VoiceCapabilities(
    provider_id='local',
    title='Offline local voice (fixtures only, no model)',
    streaming_input=True,
    streaming_output=True,
    live_audio=True,
    transcription=True,
    languages=LOCAL_LANGUAGES,
    echo_cancellation=False,
    noise_suppression=False,
    gain_control=False,
    network=False,
    cost_class=CostClass.FREE,
    latency_class=LatencyClass.STANDARD,
    evidence='exercised locally against deterministic fixtures',
)


class LocalProvider(BaseVoiceProvider):
    """The offline fixture adapter. Needs no credential and makes no network call."""

    requires_credential = False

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
        super().__init__(capabilities=LOCAL_CAPABILITIES, **kwargs)
