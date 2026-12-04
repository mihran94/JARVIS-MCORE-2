"""The authenticated client for the Google APIs.

The client owns the access token, the rate limit, the daily call ceiling and the
redaction of the provider answers. A rejected token is refreshed once and the call
is tried again exactly once.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...core.clock import now as clock_now
from ...core.errors import Refused
from ._http import HTTPX_ERRORS, SecretScrubber, ServiceBudget, provider_error, require_httpx, safe_json
from .credentials import REFRESH_MARGIN_SECONDS
from .oauth import GoogleOAuthClient


class GoogleTokenProvider:
    """The access token of the Google APIs.

    The token is fetched from the credential store, refreshed two minutes before it
    expires and never kept here.
    """

    def __init__(
        self,
        *,
        oauth: GoogleOAuthClient,
        account: str | None = None,
        clock: Callable[[], float] = clock_now,
    ):
        self.oauth = oauth
        self.account = account or oauth.account
        self.clock = clock
        self._force_refresh = False

    def token(self) -> str:
        """A valid access token, refreshed when it is about to expire."""
        if self._force_refresh:
            self._force_refresh = False
            return self.oauth.refresh(account=self.account).access_token
        stored = self.oauth.stored_token(self.account)
        if stored is None:
            raise Refused(
                'The Google account is not authorised',
                code='google_not_authorised',
            )
        if stored.needs_refresh(self.clock(), REFRESH_MARGIN_SECONDS):
            return self.oauth.refresh(account=self.account).access_token
        return stored.access_token

    def invalidate(self) -> None:
        """The provider rejected the token, so the next call needs a fresh one."""
        self._force_refresh = True


class GoogleApiClient:
    """The JSON client of the Google APIs."""

    def __init__(
        self,
        *,
        token_provider: GoogleTokenProvider,
        budget: ServiceBudget | None = None,
        http: Any | None = None,
        clock: Callable[[], float] = clock_now,
        base_url: str = 'https://www.googleapis.com',
        timeout: float = 30.0,
        service: str = 'Google',
    ):
        self.token_provider = token_provider
        self.budget = budget if budget is not None else ServiceBudget(service='google')
        self.base_url = base_url
        self.timeout = timeout
        self.clock = clock
        self.service = service
        self._http = http
        self._owns_http = False
        self._scrubber = SecretScrubber()

    def _client(self) -> Any:
        if self._http is None:
            require_httpx()
            import httpx

            self._http = httpx.Client(timeout=self.timeout)
            self._owns_http = True
        return self._http

    def get_json(self, path: str, *, params: dict[str, Any] | None = None) -> dict:
        """A read call."""
        return self._request('GET', path, params=params)

    def post_json(self, path: str, *, json_body: dict[str, Any]) -> dict:
        """A write call."""
        return self._request('POST', path, json_body=json_body)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict:
        """One call, with a single retry after a rejected token."""
        url = f'{self.base_url}{path}'
        response = self._perform(method, url, params=params, json_body=json_body)
        if response.status_code == 401:
            self.token_provider.invalidate()
            response = self._perform(method, url, params=params, json_body=json_body)
        if response.status_code >= 400:
            raise provider_error(response, service=self.service, scrubber=self._scrubber)
        return safe_json(response)

    def _perform(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None,
        json_body: dict[str, Any] | None,
    ) -> Any:
        """One HTTP call, with the budget and the token applied.

        The budget is reserved before the token is fetched, so a refusal at the
        ceiling happens before any request leaves the machine.
        """
        self.budget.acquire()
        token = self.token_provider.token()
        self._scrubber.add(token)
        headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/json'}
        client = self._client()
        try:
            if method == 'GET':
                return client.get(url, params=params, headers=headers)
            return client.post(url, json=json_body, headers=headers)
        except HTTPX_ERRORS as exc:
            raise Refused(
                f'{self.service} could not be reached: {self._scrubber.scrub(str(exc))}',
                code='provider_unreachable',
            ) from None

    def close(self) -> None:
        """Close the HTTP client."""
        if self._http is not None and self._owns_http:
            close = getattr(self._http, 'close', None)
            if callable(close):
                close()
        self._http = None
        self._owns_http = False


__all__ = ['GoogleApiClient', 'GoogleTokenProvider']
