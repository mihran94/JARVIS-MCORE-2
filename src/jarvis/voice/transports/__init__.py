"""The live voice transports.

A transport is the only component in the voice stack that may move bytes. Every
transport here shares one contract and one gate:

* a credential in the injected credential store, and
* the explicit live_authorised flag on its configuration.

Both must be present before a socket is opened. The default wiring opens nothing.
"""

from __future__ import annotations

from .base import (
    BaseTransport,
    ModuleConnector,
    RealtimeSession,
    RealtimeTransportConfig,
    TransportState,
    TransportStatus,
    WebsocketConnection,
    WebsocketConnector,
    WebsocketRealtimeTransport,
    auth_target,
    validate_endpoint,
)
from .gemini_live import (
    GEMINI_LIVE_ENDPOINT,
    GEMINI_LIVE_INPUT_RATE,
    GEMINI_LIVE_MODEL,
    GEMINI_LIVE_OUTPUT_RATE,
    GeminiLiveConfig,
    GeminiLiveSession,
    GeminiLiveTransport,
)
from .groq import GROQ_TRANSCRIPTION_ENDPOINT, GROQ_TRANSCRIPTION_MODEL, GroqConfig, GroqSession, GroqTransport
from .local import LocalOfflineTransport
from .minimax import MINIMAX_T2A_ENDPOINT, MINIMAX_T2A_MODEL, MiniMaxConfig, MiniMaxSession, MiniMaxTransport
from .openai_realtime import (
    OPENAI_REALTIME_ENDPOINT,
    OPENAI_REALTIME_MODEL,
    OpenAIRealtimeConfig,
    OpenAIRealtimeSession,
    OpenAIRealtimeTransport,
)
from .wiring import live_transports

__all__ = [
    'GEMINI_LIVE_ENDPOINT',
    'GEMINI_LIVE_INPUT_RATE',
    'GEMINI_LIVE_MODEL',
    'GEMINI_LIVE_OUTPUT_RATE',
    'GROQ_TRANSCRIPTION_ENDPOINT',
    'GROQ_TRANSCRIPTION_MODEL',
    'MINIMAX_T2A_ENDPOINT',
    'MINIMAX_T2A_MODEL',
    'OPENAI_REALTIME_ENDPOINT',
    'OPENAI_REALTIME_MODEL',
    'BaseTransport',
    'GeminiLiveConfig',
    'GeminiLiveSession',
    'GeminiLiveTransport',
    'GroqConfig',
    'GroqSession',
    'GroqTransport',
    'LocalOfflineTransport',
    'MiniMaxConfig',
    'MiniMaxSession',
    'MiniMaxTransport',
    'ModuleConnector',
    'OpenAIRealtimeConfig',
    'OpenAIRealtimeSession',
    'OpenAIRealtimeTransport',
    'RealtimeSession',
    'RealtimeTransportConfig',
    'TransportState',
    'TransportStatus',
    'WebsocketConnection',
    'WebsocketConnector',
    'WebsocketRealtimeTransport',
    'auth_target',
    'live_transports',
    'validate_endpoint',
]
