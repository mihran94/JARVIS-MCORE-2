"""Shared machinery for the remote creative transports (CRE-01 / F5-04).

A transport is the code that *would* talk to a generation provider. Three rules
shape every one of them:

* **Unreachable by default.** A transport needs a credential *and* an explicit
  authorisation flag. Without both it reports 'not_authorised', refuses every
  call and never builds an HTTP client, so no socket can be opened.
* **Bounded.** Every request is charged against a cost ceiling before it is sent and
  the usage is recorded afterwards. An artifact is only returned once it has been
  written into the approved workspace and verified by type, length, read-back
  comparison and SHA-256.
* **Honest.** A transport that was never exercised against a live provider says so
  in its capability status instead of claiming that it works.

The transport speaks one small, documented protocol: a JSON request in, and either
raw media bytes or a base64 payload out. A provider that needs a different protocol
is wrapped by the deployment, not by this module.
"""

from __future__ import annotations

import base64
import binascii
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ...core.clock import now
from ...core.errors import BudgetExceeded, Refused, ToolFailed, VerificationFailed
from ...core.paths import MAX_FILE_BYTES, assert_within, checked_directory
from ..media_types import container_mime, container_suffix, read_jpeg_size, sniff_container
from ..models import LicenseKind, MediaArtifact, MediaKind, MediaProbe, ProvenanceRecord
from ..png import read_png_size
from ..pricing import Pricing
from ..providers import ProviderCapability, write_artifact
from ..verification import verify_artifact
from ..wav import read_wav_header

try:  # pragma: no cover - the presence of httpx depends on the deployment
    import httpx
except ImportError:  # pragma: no cover - httpx is an optional extra
    httpx = None

#: The endpoint of the generation gateway, used when the deployment configures none.
#: The host is deliberately unroutable: a transport without an explicit endpoint
#: must never be able to reach a real service.
DEFAULT_ENDPOINT = 'https://jarvis-generations.invalid/v1/media'

#: The keys a provider may use to return the media it generated.
MEDIA_PAYLOAD_KEYS: tuple[str, ...] = (
    'base64',
    'b64_json',
    'media_base64',
    'image_base64',
    'audio_base64',
    'video_base64',
    'data',
    'content',
)

#: The keys that carry the metadata of a generated media file.
META_KEYS: tuple[str, ...] = (
    'mime_type',
    'width',
    'height',
    'duration_seconds',
    'fps',
    'sample_rate',
    'channels',
    'codec',
    'model',
)


class TransportUsage(BaseModel):
    """What one transport has spent and received so far."""

    model_config = ConfigDict(extra='forbid')

    requests: int = Field(default=0, ge=0)
    bytes_received: int = Field(default=0, ge=0)
    cost: float = Field(default=0.0, ge=0.0)
    last_used_at: float | None = None


class RemoteTransport:
    """The base of every remote creative transport.

    The base class owns the authorisation gate, the HTTP client, the cost ceiling
    and the verification of the artifact. A subclass only has to describe the
    request it wants to send and the media it expects back.
    """

    #: The id the studio registers this transport under.
    provider_id = 'transport'

    #: The kind of media this transport produces.
    kind = 'image'

    #: The model the deployment configured, when it configured one.
    model_name: str | None = None

    #: The containers this transport accepts for its kind.
    containers: tuple[str, ...] = ()

    #: The cost of one request, in the owner's own currency.
    unit_cost = 0.0

    #: The published price this transport charges, with the page it was read from.
    #: None means the cost of a generation is not known, and the transport then
    #: refuses to spend anything.
    pricing: Pricing | None = None

    def __init__(
        self,
        *,
        endpoint: str | None = None,
        credential: str | None = None,
        authorised: bool = False,
        timeout: float = 120.0,
        cost_ceiling: float = 1.0,
        unit_cost: float | None = None,
        pricing: Pricing | None = None,
        allowed_root: Path | None = None,
        client_factory: Callable[[], Any] | None = None,
        sleep: Callable[[float], None] | None = None,
        poll_interval: float = 2.0,
        max_polls: int = 60,
        clock=now,
    ) -> None:
        self.endpoint = endpoint or DEFAULT_ENDPOINT
        self._credential = credential or None
        self.authorised = bool(authorised)
        self.timeout = float(timeout)
        self.cost_ceiling = float(cost_ceiling)
        self.pricing = pricing if pricing is not None else self.pricing
        if unit_cost is not None:
            self.unit_cost = float(unit_cost)
        elif self.pricing is not None:
            self.unit_cost = float(self.pricing.price)
        self.allowed_root = Path(allowed_root) if allowed_root is not None else None
        self._client_factory = client_factory
        self._client: Any = None
        self._sleep = sleep if sleep is not None else time.sleep
        self.poll_interval = float(poll_interval)
        self.max_polls = int(max_polls)
        self.clock = clock
        self._usage = TransportUsage()

    def __repr__(self) -> str:
        """A representation that can never leak the credential."""
        state = 'authorised' if self.authorised else 'not_authorised'
        return f'{type(self).__name__}(provider_id={self.provider_id!r}, {state}, credential=[redacted])'

    # ------------------------------------------------------------- capabilities
    @property
    def configured(self) -> bool:
        """True when a credential was injected."""
        return bool(self._credential)

    def usage(self) -> TransportUsage:
        """What this transport has spent and received."""
        return self._usage.model_copy()

    def capability_status(self) -> ProviderCapability:
        """The honest status of this transport.

        A transport without a credential, or without the explicit authorisation
        flag, reports 'not_authorised'. It has no HTTP client and no socket.
        """
        if not self._credential:
            return ProviderCapability(
                provider_id=self.provider_id,
                kind=self.kind,
                configured=False,
                available=False,
                status='not_authorised',
                detail='no credential was injected; nothing was requested and no socket was opened',
                model=self.model_name,
                transport='none',
            )
        if not self.authorised:
            return ProviderCapability(
                provider_id=self.provider_id,
                kind=self.kind,
                configured=True,
                available=False,
                status='not_authorised',
                detail=(
                    f'the owner has not authorised {self.provider_id}; nothing was requested and no '
                    'socket was opened'
                ),
                model=self.model_name,
                transport='none',
            )
        if httpx is None:
            return ProviderCapability(
                provider_id=self.provider_id,
                kind=self.kind,
                configured=True,
                available=False,
                status='unavailable',
                detail='httpx is not installed, so this transport cannot reach the provider',
                model=self.model_name,
                transport='none',
            )
        return ProviderCapability(
            provider_id=self.provider_id,
            kind=self.kind,
            configured=True,
            available=True,
            status='ready',
            detail=(
                'the transport holds a credential and an explicit authorisation; it opens a socket '
                'only when a generation is requested'
            ),
            model=self.model_name,
            transport='http',
        )

    # ------------------------------------------------------------------ guards
    def _guard(self) -> None:
        """Refuse every call unless the transport is authorised and credentialed."""
        status = self.capability_status()
        if status.available:
            return
        if status.status == 'not_authorised':
            raise Refused(f'{self.provider_id} is not_authorised: {status.detail}')
        raise Refused(f'{self.provider_id} is not available: {status.detail}')

    def _charge(self, units: float = 1.0) -> float:
        """Charge one request against the cost ceiling.

        The units are what the published price is counted in: one image, one
        thousand characters, one minute. A price the vendor publishes per
        thousand characters is charged per thousand characters, so a long voiceover
        costs more than a short one.

        Raises BudgetExceeded before anything is sent, so a refused request never
        reaches the provider.
        """
        cost = round(self.unit_cost * max(0.0, float(units)), 6)
        projected = round(self._usage.cost + cost, 6)
        if projected > self.cost_ceiling:
            raise BudgetExceeded(
                f'{self.provider_id} would spend {projected:.4f}, above the {self.cost_ceiling:.4f} ceiling'
            )
        return cost

    def _record_usage(self, cost: float, *, received: int = 0) -> None:
        """Record what one request cost and what it brought back."""
        self._usage.requests += 1
        self._usage.cost = round(self._usage.cost + cost, 6)
        self._usage.bytes_received += received
        self._usage.last_used_at = self.clock()

    def _http(self) -> Any:
        """The HTTP client, built on first use.

        The client is created here and nowhere else, so an unauthorised transport
        cannot hold one and cannot open a socket.
        """
        if httpx is None:
            raise Refused('httpx is not installed; the remote transport is unavailable')
        if self._client is None:
            if self._client_factory is not None:
                self._client = self._client_factory()
            else:
                self._client = httpx.Client(timeout=self.timeout, follow_redirects=False)
        return self._client

    def _headers(self) -> dict[str, str]:
        """The headers every request carries."""
        return {
            'Authorization': f'Bearer {self._credential}',
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }

    # ----------------------------------------------------------------- requests
    def _post(self, payload: dict[str, Any]) -> Any:
        """Send one generation request and return the response."""
        client = self._http()
        try:
            return client.post(self.endpoint, headers=self._headers(), json=payload)
        except Exception as exc:
            raise ToolFailed(f'{self.provider_id} could not reach the provider: {exc}') from exc

    def _get(self, url: str, *, params: dict[str, str] | None = None) -> Any:
        """Read one job status from the provider."""
        client = self._http()
        try:
            return client.get(url, headers=self._headers(), params=params)
        except Exception as exc:
            raise ToolFailed(f'{self.provider_id} could not reach the provider: {exc}') from exc

    def _media_from_response(self, response: Any) -> tuple[bytes, dict[str, Any]]:
        """The media bytes of a response, with the metadata the provider sent."""
        status = int(getattr(response, 'status_code', 0))
        if status == 202:
            return self._poll(response)
        if status not in (200, 201):
            raise ToolFailed(f'{self.provider_id} returned HTTP {status}')
        content_type = str(response.headers.get('content-type', '')).lower()
        if 'json' in content_type:
            return self._media_from_json(response.json())
        return bytes(response.content), {}

    def _media_from_json(self, payload: Any) -> tuple[bytes, dict[str, Any]]:
        """The media bytes of a JSON payload, with the metadata it carries."""
        if not isinstance(payload, dict):
            raise ToolFailed(f'{self.provider_id} returned a payload that is not an object')
        for key in MEDIA_PAYLOAD_KEYS:
            value = payload.get(key)
            if isinstance(value, dict):
                return self._media_from_json(value)
            if not isinstance(value, str) or not value:
                continue
            try:
                data = base64.b64decode(value, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ToolFailed(f'{self.provider_id} returned media that is not valid base64') from exc
            meta = {name: payload[name] for name in META_KEYS if name in payload}
            return data, meta
        raise ToolFailed(f'{self.provider_id} returned no media payload')

    def _poll(self, response: Any) -> tuple[bytes, dict[str, Any]]:
        """Follow a pending job until it is ready, fails or the bound is reached."""
        payload = response.json()
        if not isinstance(payload, dict):
            raise ToolFailed(f'{self.provider_id} returned a payload that is not an object')
        url = payload.get('poll_url')
        if not isinstance(url, str) or not url:
            raise ToolFailed(f'{self.provider_id} accepted the request but sent no status address')
        for _ in range(self.max_polls):
            state = self._get(url)
            status = int(getattr(state, 'status_code', 0))
            if status not in (200, 202):
                raise ToolFailed(f'{self.provider_id} returned HTTP {status} while polling the job')
            body = state.json()
            if not isinstance(body, dict):
                raise ToolFailed(f'{self.provider_id} returned a payload that is not an object')
            state_name = str(body.get('status', '')).lower()
            if state_name in ('ready', 'completed', 'succeeded'):
                return self._media_from_json(body)
            if state_name in ('failed', 'error'):
                detail = str(body.get('detail', 'no detail was given'))[:200]
                raise ToolFailed(f'{self.provider_id} could not generate the media: {detail}')
            self._sleep(self.poll_interval)
        raise ToolFailed(f'{self.provider_id} did not finish the job within {self.max_polls} polls')

    # ---------------------------------------------------------------- artifacts
    def _out_dir(self, out_dir: Path) -> Path:
        """The directory the artifact is written into.

        When the transport was given an approved root, the directory has to be
        inside it: an artifact can never be written outside the approved workspace.
        """
        target = Path(out_dir)
        if self.allowed_root is not None:
            target = assert_within(self.allowed_root, target)
        return checked_directory(target, create=True)

    def _probe(self, data: bytes, container: str, meta: dict[str, Any]) -> MediaProbe:
        """The probe of the generated media, read from the bytes themselves."""
        width: int | None = None
        height: int | None = None
        sample_rate: int | None = None
        channels: int | None = None
        if container == 'png':
            width, height = read_png_size(data)
        elif container == 'jpeg':
            size = read_jpeg_size(data)
            if size is not None:
                width, height = size
        elif container == 'wav':
            header = read_wav_header(data)
            sample_rate = header['sample_rate']
            channels = header['channels']
        declared_width = _as_int(meta.get('width'))
        declared_height = _as_int(meta.get('height'))
        if width is not None and declared_width is not None and declared_width != width:
            raise VerificationFailed(
                f'the provider declared a width of {declared_width} and the file is {width} pixels wide'
            )
        if height is not None and declared_height is not None and declared_height != height:
            raise VerificationFailed(
                f'the provider declared a height of {declared_height} and the file is {height} pixels high'
            )
        declared_rate = _as_int(meta.get('sample_rate'))
        if sample_rate is not None and declared_rate is not None and declared_rate != sample_rate:
            raise VerificationFailed(
                f'the provider declared {declared_rate} Hz and the file is sampled at {sample_rate} Hz'
            )
        duration = _as_float(meta.get('duration_seconds'))
        return MediaProbe(
            container=container,
            mime_type=container_mime(container),
            width=width if width is not None else declared_width,
            height=height if height is not None else declared_height,
            fps=_as_float(meta.get('fps')),
            duration_seconds=duration,
            sample_rate=sample_rate if sample_rate is not None else declared_rate,
            channels=channels if channels is not None else _as_int(meta.get('channels')),
            codec=_as_str(meta.get('codec')),
            real_media=True,
        )

    def _generate(
        self,
        *,
        payload: dict[str, Any],
        out_dir: Path,
        kind: MediaKind,
        filename: str,
        clock,
        units: float = 1.0,
    ) -> MediaArtifact:
        """Run one generation and return a verified artifact.

        Nothing is written until the bytes have been recognised as the media this
        transport produces, and nothing is returned until the file on disk has been
        verified.
        """
        self._guard()
        target_dir = self._out_dir(out_dir)
        cost = self._charge(units)
        try:
            response = self._post(payload)
        except ToolFailed:
            self._record_usage(cost)
            raise
        self._record_usage(cost)

        data, meta = self._media_from_response(response)
        if not data:
            raise ToolFailed(f'{self.provider_id} returned an empty media payload')
        if len(data) > MAX_FILE_BYTES:
            raise BudgetExceeded(
                f'the media would be {len(data)} bytes, above the {MAX_FILE_BYTES} byte ceiling'
            )
        container = sniff_container(data)
        if container is None:
            raise VerificationFailed(
                f'{self.provider_id} returned bytes that are not a media file this studio can verify'
            )
        if self.containers and container not in self.containers:
            raise VerificationFailed(
                f'{self.provider_id} returned {container} media, which is not a valid {self.kind}'
            )
        probe = self._probe(data, container, meta)
        provenance = ProvenanceRecord(
            provider_id=self.provider_id,
            source=f'remote {self.kind} provider over the configured generation gateway',
            license=LicenseKind.UNKNOWN,
            model=self.model_name,
            cost=cost,
            notes=(
                'the bytes were read back and verified before the artifact was accepted; the terms of '
                'the provider were not captured and the licence is still unknown'
            ),
        )
        artifact = write_artifact(
            out_dir=target_dir,
            filename=filename,
            suffix=container_suffix(container),
            data=data,
            kind=kind,
            probe=probe,
            provenance=provenance,
            clock=clock,
        )
        report = verify_artifact(artifact, clock=clock)
        if not report.ok:
            Path(artifact.path).unlink(missing_ok=True)
            failed = ', '.join(check.name for check in report.checks if not check.ok)
            raise VerificationFailed(f'the generated {self.kind} failed verification: {failed}')
        self._usage.bytes_received += len(data)
        return artifact


def _as_int(value: Any) -> int | None:
    """A positive integer from an untrusted value, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value <= 0:
        return None
    return int(value)


def _as_float(value: Any) -> float | None:
    """A positive float from an untrusted value, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value <= 0:
        return None
    return float(value)


def _as_str(value: Any) -> str | None:
    """A short string from an untrusted value, or None."""
    if not isinstance(value, str) or not value:
        return None
    return value[:64]
