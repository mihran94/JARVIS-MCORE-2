"""The official YouTube Data API transport (YT-01 / F5-06).

Three rules define this transport:

* **Private, resumable uploads only.** The upload always starts a resumable session
  and always sends the private visibility. There is no argument, no metadata key
  and no configuration that can express another one: a request that names another
  visibility is refused before anything is sent.
* **No upload without the owner approval.** The upload carries the owner approval
  record that authorised it. A record that is missing, that was not consumed, that
  was not approved or that belongs to another bundle is refused before anything is
  sent, so no code path can publish without the single-use owner approval token.
* **Read-only analytics.** The only other operation is a read of the analytics of a
  video that was already uploaded. There is no write path for analytics.
* **Unreachable by default.** The transport needs a credential *and* an explicit
  authorisation flag. Without both it reports 'not_authorised', refuses every call
  and never builds an HTTP client, so no socket can be opened.

The HTTP client is created on first use and nowhere else.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from ...core.errors import BudgetExceeded, Refused, ToolFailed, ValidationFailed
from ...core.paths import MAX_FILE_BYTES
from ..models import PUBLISH_SCOPE, VISIBILITY_PRIVATE, ApprovalRecord
from ..youtube_api import ApiCapability, UploadResult

try:  # pragma: no cover - the presence of httpx depends on the deployment
    import httpx
except ImportError:  # pragma: no cover - httpx is an optional extra
    httpx = None

#: Where a resumable upload session is started.
UPLOAD_ENDPOINT = 'https://www.googleapis.com/upload/youtube/v3/videos'

#: Where the analytics reports are read.
ANALYTICS_ENDPOINT = 'https://youtubeanalytics.googleapis.com/v2/reports'

#: The largest chunk the transport puts on the wire in one request.
DEFAULT_CHUNK_SIZE = 8 * 1024 * 1024

#: The only identifier shape the analytics filter accepts.
VIDEO_ID_PATTERN = re.compile(r'^[A-Za-z0-9_-]{1,64}$')

#: The metrics the analytics read asks for when the caller names none.
DEFAULT_METRICS: tuple[str, ...] = ('views', 'estimatedMinutesWatched')

#: The key the owner approval travels under in the upload metadata.
APPROVAL_KEY = 'approval'


class YouTubeDataApiTransport:
    """The transport that talks to the official YouTube Data API."""

    provider_id = 'youtube'

    def __init__(
        self,
        *,
        credential: str | None = None,
        authorised: bool = False,
        credential_env: str = 'YOUTUBE_API_TOKEN',
        upload_endpoint: str = UPLOAD_ENDPOINT,
        analytics_endpoint: str = ANALYTICS_ENDPOINT,
        timeout: float = 120.0,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        client_factory: Callable[[], Any] | None = None,
        today: Callable[[], datetime] | None = None,
    ) -> None:
        self._credential = credential or None
        self.authorised = bool(authorised)
        self.credential_env = credential_env
        self.upload_endpoint = upload_endpoint
        self.analytics_endpoint = analytics_endpoint
        self.timeout = float(timeout)
        self.chunk_size = max(1, int(chunk_size))
        self._client_factory = client_factory
        self._client: Any = None
        self._today = today if today is not None else (lambda: datetime.now(UTC))

    def __repr__(self) -> str:
        """A representation that can never leak the credential."""
        state = 'authorised' if self.authorised else 'not_authorised'
        return f'{type(self).__name__}(provider_id={self.provider_id!r}, {state}, credential=[redacted])'

    # ------------------------------------------------------------- capabilities
    @property
    def credential(self) -> str | None:
        """The credential in use: the injected one, or the one in the environment."""
        if self._credential:
            return self._credential
        return os.environ.get(self.credential_env) or None

    def capability_status(self) -> ApiCapability:
        """The honest status of the transport.

        Without a credential, or without the explicit authorisation flag, the
        transport reports 'not_authorised' and holds no HTTP client.
        """
        if not self.credential:
            return ApiCapability(
                provider_id=self.provider_id,
                configured=False,
                available=False,
                status='not_authorised',
                detail='no credential was injected; nothing was sent and no socket was opened',
                transport='none',
            )
        if not self.authorised:
            return ApiCapability(
                provider_id=self.provider_id,
                configured=True,
                available=False,
                status='not_authorised',
                detail='the owner has not authorised the YouTube integration; nothing was sent',
                transport='none',
            )
        if httpx is None:
            return ApiCapability(
                provider_id=self.provider_id,
                configured=True,
                available=False,
                status='unavailable',
                detail='httpx is not installed, so this transport cannot reach the API',
                transport='none',
            )
        return ApiCapability(
            provider_id=self.provider_id,
            configured=True,
            available=True,
            status='ready',
            detail='the official API client is authorised; uploads are private and analytics are read-only',
            transport='api',
        )

    # ------------------------------------------------------------------ guards
    def _guard(self) -> str:
        """Refuse every call unless the transport is authorised and credentialed."""
        status = self.capability_status()
        if not status.available:
            raise Refused(f'the YouTube transport is not_authorised: {status.detail}')
        credential = self.credential
        if credential is None:
            raise Refused('the YouTube transport is not_authorised: no credential is available')
        return credential

    def _http(self) -> Any:
        """The HTTP client, built on first use.

        The client is created here and nowhere else, so an unauthorised transport
        cannot hold one and cannot open a socket.
        """
        if httpx is None:
            raise Refused('httpx is not installed; the YouTube transport is unavailable')
        if self._client is None:
            if self._client_factory is not None:
                self._client = self._client_factory()
            else:
                self._client = httpx.Client(timeout=self.timeout, follow_redirects=False)
        return self._client

    def _headers(self, credential: str) -> dict[str, str]:
        """The headers every request carries."""
        return {
            'Authorization': f'Bearer {credential}',
            'Accept': 'application/json',
        }

    # ------------------------------------------------------------------ upload
    def _upload_body(self, metadata: dict[str, Any]) -> dict[str, Any]:
        """The body of the upload.

        The visibility is decided here and nowhere else: it is always the private
        one. A caller that names another visibility is refused.
        """
        requested = str(metadata.get('visibility', VISIBILITY_PRIVATE)).strip().lower()
        if requested != VISIBILITY_PRIVATE:
            raise Refused(
                f'only the {VISIBILITY_PRIVATE} visibility is supported; the requested visibility was refused'
            )
        title = str(metadata.get('title', '')).strip()
        if not title:
            raise ValidationFailed('an upload needs a title')
        description = str(metadata.get('description', '')).strip()[:5000]
        raw_tags = metadata.get('tags', ())
        if not isinstance(raw_tags, (list, tuple)):
            raw_tags = ()
        tags = [str(tag)[:500] for tag in raw_tags if str(tag).strip()][:30]
        snippet: dict[str, Any] = {'title': title[:100], 'description': description}
        if tags:
            snippet['tags'] = tags
        status = {
            'privacyStatus': VISIBILITY_PRIVATE,
            'selfDeclaredMadeForKids': False,
            'license': 'youtube',
        }
        return {'snippet': snippet, 'status': status}

    def _approval_proof(self, metadata: dict[str, Any]) -> ApprovalRecord:
        """The owner approval the upload is authorised by.

        The upload has to carry the approval record of a consumed, approved owner
        token. A record that is missing, that was never consumed, that was not
        approved or that belongs to another bundle is refused, so the transport
        cannot be used to publish around the owner approval.
        """
        record = metadata.get(APPROVAL_KEY)
        if not isinstance(record, ApprovalRecord):
            raise Refused('the upload carries no owner approval; nothing was sent')
        if record.scope != PUBLISH_SCOPE:
            raise Refused(f'the owner approval does not carry the {PUBLISH_SCOPE} scope')
        if record.decision != 'approved':
            raise Refused('the owner did not approve this upload')
        if record.consumed_at is None:
            raise Refused('the owner approval was not consumed; nothing was sent')
        bundle_id = metadata.get('bundle_id')
        if isinstance(bundle_id, str) and bundle_id and record.bundle_id != bundle_id:
            raise Refused('the owner approval was issued for a different bundle')
        return record

    def upload_private(self, *, path: Path, metadata: dict[str, Any]) -> UploadResult:
        """Upload a video as private, over a resumable session.

        The session is started with the private visibility, the file is then sent in
        chunks, and the video id of the finished resource is returned. Nothing else
        is uploaded: the transport has no other write path.

        The upload is refused unless the metadata carries the owner approval record
        of a consumed, approved owner token.
        """
        credential = self._guard()
        self._approval_proof(metadata)
        source = Path(path)
        if not source.exists() or not source.is_file():
            raise Refused(f'the video to upload does not exist: {source}')
        size = source.stat().st_size
        if size <= 0:
            raise Refused('the video to upload is empty')
        if size > MAX_FILE_BYTES:
            raise BudgetExceeded(
                f'the video to upload is {size} bytes, above the {MAX_FILE_BYTES} byte ceiling'
            )
        body = self._upload_body(metadata)

        client = self._http()
        headers = {
            **self._headers(credential),
            'Content-Type': 'application/json; charset=UTF-8',
            'X-Upload-Content-Type': 'video/mp4',
            'X-Upload-Content-Length': str(size),
        }
        try:
            response = client.post(
                self.upload_endpoint,
                params={'uploadType': 'resumable', 'part': 'snippet,status'},
                headers=headers,
                json=body,
            )
        except Exception as exc:
            raise ToolFailed(f'the upload session could not be started: {exc}') from exc
        status_code = int(getattr(response, 'status_code', 0))
        if status_code not in (200, 201):
            raise ToolFailed(f'the upload session was refused with HTTP {status_code}')
        session = response.headers.get('location') or response.headers.get('Location')
        if not isinstance(session, str) or not session:
            raise ToolFailed('the provider returned no upload session address')

        return self._send_file(client, credential=credential, session=session, source=source, size=size)

    def _send_file(
        self,
        client: Any,
        *,
        credential: str,
        session: str,
        source: Path,
        size: int,
    ) -> UploadResult:
        """Send the file over the resumable session, chunk by chunk."""
        offset = 0
        with source.open('rb') as handle:
            while offset < size:
                chunk = handle.read(self.chunk_size)
                if not chunk:
                    break
                end = offset + len(chunk) - 1
                headers = {
                    **self._headers(credential),
                    'Content-Range': f'bytes {offset}-{end}/{size}',
                    'Content-Length': str(len(chunk)),
                }
                try:
                    response = client.put(session, headers=headers, content=chunk)
                except Exception as exc:
                    raise ToolFailed(f'the upload failed: {exc}') from exc
                status_code = int(getattr(response, 'status_code', 0))
                if status_code == 308:
                    offset += len(chunk)
                    continue
                if status_code in (200, 201):
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ToolFailed('the provider returned a payload that is not an object')
                    video_id = payload.get('id')
                    if not isinstance(video_id, str) or not video_id:
                        raise ToolFailed('the provider returned no video id')
                    return UploadResult(video_id=video_id, visibility=VISIBILITY_PRIVATE, raw=payload)
                raise ToolFailed(f'the upload failed with HTTP {status_code}')
        raise ToolFailed('the upload ended before the whole file was transferred')

    # --------------------------------------------------------------- analytics
    def read_analytics(
        self,
        *,
        video_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
        metrics: tuple[str, ...] = DEFAULT_METRICS,
    ) -> dict[str, Any]:
        """Read the analytics of a video. Read-only, never a write."""
        credential = self._guard()
        if not isinstance(video_id, str) or not VIDEO_ID_PATTERN.fullmatch(video_id):
            raise ValidationFailed('the video id is not a valid identifier')
        today = self._today().date()
        params = {
            'ids': 'channel==MINE',
            'startDate': start_date or (today - timedelta(days=28)).isoformat(),
            'endDate': end_date or today.isoformat(),
            'metrics': ','.join(metrics),
            'filters': f'video=={video_id}',
        }
        client = self._http()
        try:
            response = client.get(self.analytics_endpoint, headers=self._headers(credential), params=params)
        except Exception as exc:
            raise ToolFailed(f'the analytics read failed: {exc}') from exc
        status_code = int(getattr(response, 'status_code', 0))
        if status_code != 200:
            raise ToolFailed(f'the analytics read failed with HTTP {status_code}')
        payload = response.json()
        if not isinstance(payload, dict):
            raise ToolFailed('the analytics read returned a payload that is not an object')
        return payload
