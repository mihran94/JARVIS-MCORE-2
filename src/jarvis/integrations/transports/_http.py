"""Shared HTTP plumbing for the real transports.

Everything that touches a network lives behind this module: the rate limiter, the
daily call ceiling, the redaction of secrets and the mapping of a provider answer
onto a typed refusal.

The httpx package is an optional dependency here. When it is missing the transport
reports itself unavailable instead of making the whole package unimportable, so the
integrations keep working in their disabled state.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ...core.errors import Refused
from ...core.redaction import MASK, redact_text

try:  # pragma: no cover - the fallback is exercised by the absence of the dependency
    import httpx
except ModuleNotFoundError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

#: True when the optional HTTP dependency is importable.
HTTPX_AVAILABLE = httpx is not None

#: The transport errors of httpx. Empty when the dependency is absent.
HTTPX_ERRORS: tuple[type[BaseException], ...] = (httpx.HTTPError,) if httpx is not None else ()

#: Query parameters whose value never appears in a message or a log line.
SENSITIVE_QUERY_KEYS = frozenset(
    {
        'access_token',
        'apikey',
        'api_key',
        'assertion',
        'client_id',
        'client_secret',
        'code',
        'code_verifier',
        'credential',
        'id_token',
        'key',
        'password',
        'refresh_token',
        'secret',
        'sig',
        'signature',
        'state',
        'token',
    }
)

#: The shortest secret that is replaced verbatim. Below this a secret would match
#: too much unrelated text.
MINIMUM_SECRET_LENGTH = 6


def require_httpx():
    """Return the httpx module, or refuse honestly when it is not installed."""
    if httpx is None:
        raise Refused(
            'The HTTP transport needs httpx, which is not installed',
            code='httpx_unavailable',
        )
    return httpx


def redact_url(url: str) -> str:
    """Mask every sensitive query parameter of a URL.

    A token that travelled in a query string is a token that leaks into a log, an
    error message and a screenshot. The masked URL keeps the shape, so a reader can
    still tell which call failed.
    """
    if not url:
        return ''
    try:
        parts = urlsplit(url)
    except ValueError:
        return redact_text(url)
    netloc = parts.netloc
    if '@' in netloc:
        netloc = f'{MASK}@{netloc.rsplit("@", 1)[1]}'
    query = parts.query
    if query:
        pairs = parse_qsl(query, keep_blank_values=True)
        query = urlencode(
            [
                (key, MASK if key.lower() in SENSITIVE_QUERY_KEYS else redact_text(value))
                for key, value in pairs
            ]
        )
    fragment = redact_text(parts.fragment) if parts.fragment else ''
    return redact_text(urlunsplit((parts.scheme, netloc, parts.path, query, fragment)))


class SecretScrubber:
    """Replaces the secrets a transport knows about with a mask.

    The generic redaction of the core only recognises secret shapes. A transport
    knows its own secrets, so it removes them verbatim wherever they appear.
    """

    def __init__(self, secrets: Iterable[str] = ()):
        self._secrets: set[str] = set()
        for secret in secrets:
            self.add(secret)

    def add(self, secret: str | None) -> None:
        """Remember one secret. It is never kept anywhere else."""
        if secret and len(secret) >= MINIMUM_SECRET_LENGTH:
            self._secrets.add(secret)

    def scrub(self, text: str) -> str:
        """Mask the known secrets and then the secret shapes in a text."""
        if not text:
            return text
        for secret in self._secrets:
            text = text.replace(secret, MASK)
        return redact_text(text)

    def scrub_url(self, url: str) -> str:
        """Mask a URL: the known secrets first, then the sensitive parameters."""
        return self.scrub(redact_url(url))


class TransportError(Refused):
    """A provider call failed. The message is redacted before it leaves the module."""

    def __init__(
        self,
        message: str,
        *,
        code: str = 'provider_error',
        status: int | None = None,
        service: str = '',
    ):
        super().__init__(message, code=code)
        self.status = status
        self.service = service


@dataclass
class ServiceBudget:
    """The rate limit and the daily call ceiling of one service.

    The clock, the monotonic clock and the sleep function are injected, so a test can
    exercise the limiter without waiting for a wall clock.
    """

    service: str = 'service'
    min_interval: float = 0.0
    daily_ceiling: int = 1000
    clock: Callable[[], float] = time.time
    monotonic: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    _calls: dict[int, int] = field(default_factory=dict, repr=False)
    _total: int = field(default=0, repr=False)
    _last_call: float | None = field(default=None, repr=False)

    def _day(self) -> int:
        return int(self.clock() // 86_400)

    def calls_today(self) -> int:
        """The calls made in the current day."""
        return self._calls.get(self._day(), 0)

    def total_calls(self) -> int:
        """Every call this budget allowed."""
        return self._total

    def _wait_time(self) -> float:
        if self._last_call is None or self.min_interval <= 0:
            return 0.0
        elapsed = self.monotonic() - self._last_call
        return max(0.0, self.min_interval - elapsed)

    def acquire(self) -> None:
        """Reserve one call. Refuses when the daily ceiling is reached."""
        day = self._day()
        used = self._calls.get(day, 0)
        if used >= self.daily_ceiling:
            raise Refused(
                f'The daily call ceiling of {self.service} is reached; no further call is made today',
                code='daily_call_ceiling_reached',
            )
        wait = self._wait_time()
        if wait > 0:
            self.sleep(wait)
        self._last_call = self.monotonic()
        self._calls[day] = used + 1
        self._total += 1


def safe_json(response: Any) -> dict:
    """The JSON body of a response, or an empty mapping when it cannot be read."""
    try:
        payload = response.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def safe_text(response: Any, *, limit: int = 500) -> str:
    """The body of a response as text, bounded and redacted."""
    try:
        text = response.text
    except Exception:  # noqa: BLE001 - a broken body must not hide the status code
        return ''
    text = text or ''
    if len(text) > limit:
        text = text[:limit]
    return text


def provider_error(
    response: Any,
    *,
    service: str,
    scrubber: SecretScrubber | None = None,
) -> TransportError:
    """Turn a provider answer into a typed refusal with an honest reason."""
    status = int(response.status_code)
    payload = safe_json(response)
    error = payload.get('error')
    detail = ''
    reason = ''
    if isinstance(error, dict):
        detail = str(error.get('message') or '')
        reason = str(error.get('status') or '')
        for item in error.get('errors') or []:
            if isinstance(item, dict) and item.get('reason'):
                reason = reason or str(item['reason'])
    elif isinstance(error, str):
        detail = error
    body = detail or safe_text(response)
    marker = f'{reason} {body}'.lower()
    if status == 401:
        code = 'provider_auth_failed'
        guidance = 'The provider rejected the authorisation; authorise the account again.'
    elif status == 403 and ('quota' in marker or 'ratelimit' in marker or 'resource_exhausted' in marker):
        code = 'provider_quota_exceeded'
        guidance = 'The provider quota of this account is exhausted.'
    elif status == 403:
        code = 'provider_forbidden'
        guidance = 'The provider refused the call; the granted scopes may be too narrow.'
    elif status == 404:
        code = 'provider_not_found'
        guidance = 'The provider does not know the requested resource.'
    elif status == 429:
        code = 'provider_rate_limited'
        guidance = 'The provider is rate limiting this client.'
    elif status >= 500:
        code = 'provider_unavailable'
        guidance = 'The provider is not available at the moment.'
    else:
        code = 'provider_error'
        guidance = 'The provider refused the call.'
    scrub = scrubber.scrub if scrubber is not None else redact_text
    url = ''
    with contextlib.suppress(Exception):
        url = scrub(redact_url(str(response.request.url)))
    message = f'{service} request failed ({status}): {guidance} {scrub(body)}'.strip()
    if url:
        message = f'{message} [{url}]'
    return TransportError(message, code=code, status=status, service=service)


__all__ = [
    'HTTPX_AVAILABLE',
    'HTTPX_ERRORS',
    'MINIMUM_SECRET_LENGTH',
    'SENSITIVE_QUERY_KEYS',
    'SecretScrubber',
    'ServiceBudget',
    'TransportError',
    'provider_error',
    'redact_url',
    'require_httpx',
    'safe_json',
    'safe_text',
]
