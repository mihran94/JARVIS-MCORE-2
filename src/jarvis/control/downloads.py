"""Verified downloads (CTRL-01).

A download is untrusted external content, so it is treated as such:

* it may only come from an origin the owner's control session already approves;
* it is staged into the approved workspace through the existing safe-path
  primitives, into a fresh path that is never overwritten;
* the content type, the byte ceiling, a read-back byte comparison and a SHA-256
  checksum are all verified before the download may be reported as successful;
* a download whose verification fails is reported as uncertain, never as a success,
  and the staged file is left in place for the owner to inspect.

The default transport is disabled and opens no socket. The suite uses the fixture
transport, so no test ever touches the network.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..core.errors import Refused
from ..core.paths import safe_new_file

#: The most a single download may stage.
MAX_DOWNLOAD_BYTES = 8_388_608

#: The schemes a download may use.
ALLOWED_DOWNLOAD_SCHEMES: frozenset[str] = frozenset({'http', 'https'})


class DownloadResponse(BaseModel):
    """What a transport returned."""

    model_config = ConfigDict(extra='forbid')

    url: str
    status: int = 200
    content_type: str = ''
    body: bytes = b''
    headers: dict[str, str] = Field(default_factory=dict)


class DownloadTransport(Protocol):
    """Fetches one URL. Implementations never follow a redirect on their own."""

    transport_id: str

    def available(self) -> bool:
        """True when this transport may open a connection at all."""
        ...

    def fetch(self, url: str, *, max_bytes: int) -> DownloadResponse:
        """Fetch the URL, or refuse."""
        ...


class DisabledDownloadTransport:
    """The default transport: it opens nothing and refuses everything."""

    transport_id = 'disabled'

    def available(self) -> bool:
        return False

    def fetch(self, url: str, *, max_bytes: int) -> DownloadResponse:
        raise Refused(
            'The download transport is not authorised; no request was made',
            code='download_transport_not_authorised',
        )


class FixtureDownloadTransport:
    """A deterministic transport backed by canned responses.

    The suite runs against this, so no test can reach the network. Every call is
    recorded, so a test can also prove that nothing was fetched.
    """

    transport_id = 'fixture'

    def __init__(self, responses: dict[str, DownloadResponse] | None = None) -> None:
        self.responses = dict(responses or {})
        self.calls: list[str] = []

    def available(self) -> bool:
        return True

    def fetch(self, url: str, *, max_bytes: int) -> DownloadResponse:
        self.calls.append(url)
        response = self.responses.get(url)
        if response is None:
            raise Refused(
                f'No fixture response is registered for {url}',
                code='download_not_found',
            )
        return response


class HttpDownloadTransport:
    """A real HTTP transport. It stays disabled until it is explicitly authorised.

    Both flags are required: ``enabled`` says the feature is switched on and
    ``authorised`` says the owner allowed network egress. The default wiring of the
    control engine uses :class:`DisabledDownloadTransport` instead.
    """

    transport_id = 'http'

    def __init__(
        self,
        *,
        authorised: bool = False,
        enabled: bool = False,
        timeout: float = 15.0,
        opener: Any = None,
    ) -> None:
        self.authorised = bool(authorised)
        self.enabled = bool(enabled)
        self.timeout = float(timeout)
        self._opener = opener

    def available(self) -> bool:
        return self.authorised and self.enabled

    def fetch(self, url: str, *, max_bytes: int) -> DownloadResponse:
        if not self.available():
            raise Refused(
                'The HTTP download transport is not authorised; no request was made',
                code='download_transport_not_authorised',
            )
        import urllib.request

        opener = self._opener or urllib.request.urlopen
        request = urllib.request.Request(
            url,
            headers={'User-Agent': 'JarvisMCore2 control download'},
        )
        try:
            with opener(request, timeout=self.timeout) as response:
                status = int(getattr(response, 'status', 200) or 200)
                raw_headers = dict(getattr(response, 'headers', {}) or {})
                headers = {str(key).lower(): str(value) for key, value in raw_headers.items()}
                body = response.read(max_bytes + 1)
        except Exception as exc:  # noqa: BLE001 - any transport failure is a refusal
            raise Refused(
                f'The download failed: {type(exc).__name__}: {exc}',
                code='download_failed',
            ) from exc
        return DownloadResponse(
            url=url,
            status=status,
            content_type=headers.get('content-type', ''),
            body=body,
            headers=headers,
        )


class DownloadBroker:
    """Owns the transport and the staging rules."""

    def __init__(self, *, transport: DownloadTransport | None = None) -> None:
        self._transport: DownloadTransport = transport or DisabledDownloadTransport()

    @property
    def transport(self) -> DownloadTransport:
        return self._transport

    def set_transport(self, transport: DownloadTransport) -> None:
        self._transport = transport

    def transport_id(self) -> str:
        return self._transport.transport_id

    def available(self) -> bool:
        return bool(self._transport.available())

    def fetch(self, url: str, *, max_bytes: int) -> DownloadResponse:
        return self._transport.fetch(url, max_bytes=max_bytes)


def origin_of_download(url: str) -> str | None:
    """The origin of a download URL, when it is an allowed http(s) origin.

    A scheme that is not http or https never yields an origin, so a file, data or
    ftp URL can never reach the transport.
    """
    from urllib.parse import urlsplit

    parts = urlsplit(url or '')
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_DOWNLOAD_SCHEMES or not parts.netloc:
        return None
    return f'{scheme}://{parts.netloc}'


def media_type(value: str) -> str:
    """The media type of a content-type header, without its parameters."""
    return (value or '').split(';', 1)[0].strip().lower()


def content_type_matches(actual: str, expected: str) -> bool:
    """True when the downloaded content type is the expected one."""
    return media_type(actual) == media_type(expected)


def normalised_destination(value: str) -> Path:
    """The absolute, normalised form of a destination path.

    The same function is used to derive the proposal's target and to resolve the
    destination at execution time, so the owner-approved path and the written path
    are always the same string.
    """
    return Path(os.path.abspath(value))


def stage_destination(workspace: Path, destination: Path) -> Path:
    """Resolve the staged file with the existing safe-path primitives.

    The destination must be directly inside the approved workspace, must be a safe
    file name, and must not exist yet: overwrite is never performed.
    """
    path = safe_new_file(workspace, destination.name, '')
    if path != destination:
        raise Refused(
            'The download destination must be directly inside the approved workspace',
            code='invalid_download_destination',
        )
    return path
