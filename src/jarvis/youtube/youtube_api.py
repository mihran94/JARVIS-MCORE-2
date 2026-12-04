"""The official YouTube API integration interface (YT-01 / F5-06).

Three rules define this module:

* **Private uploads only.** The upload path always sets the visibility to private and
  refuses a request for any other visibility. There is no switch that changes it.
* **Read-only analytics.** The only other operation is reading the analytics of a
  video that was already uploaded.
* **Disabled until authorised.** The client reports 'not_authorised' until the owner
  authorises it. The default transport refuses every call, so this build never
  contacts YouTube and never reads a credential unless the owner authorised the
  integration.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import Refused
from .models import VISIBILITY_PRIVATE


class ApiCapability(BaseModel):
    """The honest status of the YouTube integration."""

    model_config = ConfigDict(extra='forbid')

    provider_id: str = 'youtube'
    configured: bool = False
    available: bool = False
    status: str = 'not_authorised'
    detail: str = ''
    transport: str = 'none'
    visibility: str = VISIBILITY_PRIVATE
    analytics_mode: str = 'read_only'


class UploadResult(BaseModel):
    """What an upload returns."""

    model_config = ConfigDict(extra='forbid')

    video_id: str
    visibility: str = VISIBILITY_PRIVATE
    raw: dict[str, Any] = Field(default_factory=dict)


class UploadTransport(Protocol):
    """The narrow interface an integrator provides to reach the official API.

    An implementation lives in the deployment, not in this repository: this build
    never opens a socket.
    """

    def upload_private(self, *, path: Path, metadata: dict[str, Any]) -> UploadResult: ...

    def read_analytics(self, *, video_id: str) -> dict[str, Any]: ...


class DisabledTransport:
    """The default transport: it refuses everything and reaches nothing."""

    def upload_private(self, *, path: Path, metadata: dict[str, Any]) -> UploadResult:
        raise Refused('no upload transport is configured; this build never contacts YouTube')

    def read_analytics(self, *, video_id: str) -> dict[str, Any]:
        raise Refused('no analytics transport is configured; this build never contacts YouTube')


class YouTubeApiClient:
    """The client for the official YouTube API.

    The client itself performs no network call. It decides whether a call is allowed,
    forces the private visibility and hands the work to the injected transport.
    """

    def __init__(
        self,
        *,
        authorised: bool = False,
        credential_env: str = 'YOUTUBE_API_TOKEN',
        transport: UploadTransport | None = None,
        clock=now,
    ) -> None:
        self.authorised = authorised
        self.credential_env = credential_env
        self.transport = transport
        self.clock = clock

    @property
    def wired(self) -> bool:
        """True when a real transport has been injected."""
        return self.transport is not None and not isinstance(self.transport, DisabledTransport)

    def capability_status(self) -> ApiCapability:
        """Report whether an upload or an analytics read may be attempted."""
        if not self.authorised:
            return ApiCapability(
                configured=False,
                available=False,
                status='not_authorised',
                detail='the owner has not authorised the YouTube integration; nothing was sent',
                transport='none',
            )
        if not self.wired:
            return ApiCapability(
                configured=False,
                available=False,
                status='disabled',
                detail=(
                    'no upload transport is wired into this build, so it never contacts YouTube; '
                    'the owner must authorise and wire the official API client'
                ),
                transport='none',
            )
        if not os.environ.get(self.credential_env):
            return ApiCapability(
                configured=False,
                available=False,
                status='no_credential',
                detail=f'{self.credential_env} is not set in the local environment',
                transport='api',
            )
        return ApiCapability(
            configured=True,
            available=True,
            status='ready',
            detail='the official API client is authorised; uploads are private and analytics are read-only',
            transport='api',
        )

    def upload_private(self, *, path: Path, metadata: dict[str, Any]) -> UploadResult:
        """Upload a video as private.

        Refuses when the integration is not authorised or not wired, and refuses any
        visibility other than private.
        """
        status = self.capability_status()
        if not status.available:
            raise Refused(status.detail)
        requested = str(metadata.get('visibility', VISIBILITY_PRIVATE))
        if requested != VISIBILITY_PRIVATE:
            raise Refused(f'uploads are private only; the requested visibility {requested!r} was refused')
        payload = {**metadata, 'visibility': VISIBILITY_PRIVATE}
        assert self.transport is not None  # narrowed by capability_status
        return self.transport.upload_private(path=Path(path), metadata=payload)

    def read_analytics(self, *, video_id: str) -> dict[str, Any]:
        """Read the analytics of a video. Read-only, never a write."""
        status = self.capability_status()
        if not status.available:
            raise Refused(status.detail)
        assert self.transport is not None  # narrowed by capability_status
        return self.transport.read_analytics(video_id=video_id)
