"""The remote creative transports (CRE-01 / F5-04).

The studio ships with five transports: image, video, voiceover, music and sound
effect. They are registered by default so the capability report can name them, and
they are **unauthorised by default**: without a credential and an explicit
authorisation flag they refuse every call, hold no HTTP client and open no socket.

A deployment wires them once:

    from jarvis.creative.transports import build_transports

    providers = build_transports(
        credential=secret,
        authorised=True,
        endpoint='https://gateway.example/v1/media',
        allowed_root=workspace,
    )
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...core.clock import now
from .base import DEFAULT_ENDPOINT, MEDIA_PAYLOAD_KEYS, RemoteTransport, TransportUsage
from .media import ImageTransport, MusicTransport, SfxTransport, VideoTransport, VoiceTransport

__all__ = [
    'DEFAULT_ENDPOINT',
    'MEDIA_PAYLOAD_KEYS',
    'ImageTransport',
    'MusicTransport',
    'RemoteTransport',
    'SfxTransport',
    'TransportUsage',
    'VideoTransport',
    'VoiceTransport',
    'build_transports',
    'default_transports',
]

#: The transports the studio ships with, in the order they are registered.
TRANSPORT_CLASSES: tuple[type[RemoteTransport], ...] = (
    ImageTransport,
    VideoTransport,
    VoiceTransport,
    MusicTransport,
    SfxTransport,
)


def default_transports() -> dict[str, Any]:
    """The transports the studio ships with.

    Every one of them is unauthorised: it holds no credential, it reports
    'not_authorised' and it refuses every call. The studio can therefore name the
    capability without ever being able to reach it.
    """
    return {transport.provider_id: transport() for transport in TRANSPORT_CLASSES}


def build_transports(
    *,
    credential: str | None = None,
    authorised: bool = False,
    endpoint: str | None = None,
    cost_ceiling: float = 1.0,
    allowed_root: Path | None = None,
    client_factory: Callable[[], Any] | None = None,
    clock=now,
) -> dict[str, Any]:
    """Build the five transports against one generation gateway.

    The caller owns the credential and the authorisation flag. Without both, the
    transports stay unreachable: they report 'not_authorised' and refuse to do
    anything.
    """
    return {
        transport.provider_id: transport(
            endpoint=endpoint,
            credential=credential,
            authorised=authorised,
            cost_ceiling=cost_ceiling,
            allowed_root=allowed_root,
            client_factory=client_factory,
            clock=clock,
        )
        for transport in TRANSPORT_CLASSES
    }
