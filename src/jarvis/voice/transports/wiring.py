"""Wiring the live transports into the provider registry.

The helper builds the transport factories an app hands to
:func:'jarvis.voice.adapters.build_default_providers'. It opens nothing: the transports
are inert until a credential and the explicit authorisation flag are both present.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any

from ...core.clock import now
from ..credentials import CredentialStore
from ..models import AudioChunk
from .base import WebsocketConnector
from .gemini_live import GeminiLiveConfig, GeminiLiveTransport
from .groq import GroqConfig, GroqTransport
from .local import LocalOfflineTransport
from .minimax import MiniMaxConfig, MiniMaxTransport
from .openai_realtime import OpenAIRealtimeConfig, OpenAIRealtimeTransport


def live_transports(
    credentials: CredentialStore | None = None,
    *,
    authorise: bool = False,
    gemini: GeminiLiveConfig | None = None,
    openai: OpenAIRealtimeConfig | None = None,
    minimax: MiniMaxConfig | None = None,
    groq: GroqConfig | None = None,
    local_chunks: Sequence[AudioChunk] = (),
    connector: WebsocketConnector | None = None,
    clock: Callable[[], float] = now,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Build the transport factories for every provider.

    'authorise' is the explicit authorisation switch. With the default False every
    remote transport refuses to open a session, even when a credential is present:
    a live session needs the credential and the flag.

    A configuration passed in is used as it is, except for the authorisation switch,
    which this helper applies to every transport it builds.
    """
    configs = {
        'gemini_live': gemini if gemini is not None else GeminiLiveConfig(),
        'openai': openai if openai is not None else OpenAIRealtimeConfig(),
        'minimax': minimax if minimax is not None else MiniMaxConfig(),
        'groq': groq if groq is not None else GroqConfig(),
    }
    applied = {provider_id: config.model_copy(update={'live_authorised': authorise}) for provider_id, config in configs.items()}
    return {
        'gemini_live': GeminiLiveTransport(
            credentials=credentials, config=applied['gemini_live'], connector=connector, clock=clock, sleep=sleep
        ),
        'openai': OpenAIRealtimeTransport(
            credentials=credentials, config=applied['openai'], connector=connector, clock=clock, sleep=sleep
        ),
        'minimax': MiniMaxTransport(
            credentials=credentials, config=applied['minimax'], connector=connector, clock=clock, sleep=sleep
        ),
        'groq': GroqTransport(credentials=credentials, config=applied['groq'], clock=clock, sleep=sleep),
        'local': LocalOfflineTransport(local_chunks),
    }
