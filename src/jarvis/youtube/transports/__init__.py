"""The YouTube transports (YT-01 / F5-06).

The official YouTube Data API transport lives here: a resumable, private upload
and a read-only analytics read, and nothing else. It is unauthorised by default,
so the studio can name the capability without ever being able to reach it.

A deployment wires it once:

    from jarvis.youtube.transports import YouTubeDataApiTransport

    transport = YouTubeDataApiTransport(credential=secret, authorised=True)
    studio = build_youtube_studio(db=db, workspace=workspace, transport=transport)
"""

from __future__ import annotations

from .data_api import (
    ANALYTICS_ENDPOINT,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_METRICS,
    UPLOAD_ENDPOINT,
    VIDEO_ID_PATTERN,
    YouTubeDataApiTransport,
)

__all__ = [
    'ANALYTICS_ENDPOINT',
    'DEFAULT_CHUNK_SIZE',
    'DEFAULT_METRICS',
    'UPLOAD_ENDPOINT',
    'VIDEO_ID_PATTERN',
    'YouTubeDataApiTransport',
    'default_transport',
]


def default_transport() -> YouTubeDataApiTransport:
    """The transport the studio ships with: unauthorised and unreachable.

    It holds no credential, it reports 'not_authorised' and it refuses every call.
    """
    return YouTubeDataApiTransport()
