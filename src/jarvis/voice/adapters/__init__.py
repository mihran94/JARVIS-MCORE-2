"""The voice provider adapters.

Five adapters share one contract: Gemini Live, OpenAI, MiniMax, Groq and an offline
local adapter. The four remote adapters need a credential in an injected credential
store and have no transport in this build, so they report `not_authorised` or
`authorised_no_transport` and refuse to open a session. None of them performs a
network call.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from ..credentials import CredentialStore
from ..models import AudioChunk, VoiceSessionSpec
from ..streaming import FixtureTransport
from .gemini_live import GeminiLiveProvider
from .groq import GroqProvider
from .local import LocalProvider
from .minimax import MiniMaxProvider
from .openai_realtime import OpenAIRealtimeProvider

__all__ = [
    'GeminiLiveProvider',
    'GroqProvider',
    'LocalProvider',
    'MiniMaxProvider',
    'OpenAIRealtimeProvider',
    'build_default_providers',
]

#: A transport factory: given a session spec it returns a live transport session.
TransportFactory = Callable[[VoiceSessionSpec], object]


def build_default_providers(
    *,
    credentials: CredentialStore | None = None,
    transports: Mapping[str, TransportFactory] | None = None,
    local_chunks: Sequence[AudioChunk] = (),
    clock: Callable[[], float] | None = None,
) -> dict[str, object]:
    """Build the standard provider registry.

    `transports` maps a provider id to a transport factory. A provider without a
    transport stays unauthorised in practice: it can be inspected, scored and reported,
    but it cannot open a session.
    """
    factory_map: Mapping[str, TransportFactory] = transports or {}

    def local_transport(spec: VoiceSessionSpec):
        return FixtureTransport(local_chunks).open(spec)

    kwargs: dict[str, object] = {'credentials': credentials}
    if clock is not None:
        kwargs['clock'] = clock

    providers: dict[str, object] = {
        'gemini_live': GeminiLiveProvider(transport_factory=factory_map.get('gemini_live'), **kwargs),
        'openai': OpenAIRealtimeProvider(transport_factory=factory_map.get('openai'), **kwargs),
        'minimax': MiniMaxProvider(transport_factory=factory_map.get('minimax'), **kwargs),
        'groq': GroqProvider(transport_factory=factory_map.get('groq'), **kwargs),
        'local': LocalProvider(transport_factory=factory_map.get('local', local_transport), **kwargs),
    }
    return providers
