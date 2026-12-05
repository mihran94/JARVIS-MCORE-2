"""Standard-library-only local HTTP boundary for the runtime and owner preflight."""

from __future__ import annotations

import json
from typing import Any

from .errors import Refused

LOOPBACK_HOSTS = frozenset({'127.0.0.1', '::1', 'localhost'})
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


def assert_loopback_host(host: str) -> str:
    """Return the host when it is a loopback address, otherwise refuse.

    Raises Refused for any other host, so a remote model runtime can never be
    configured.
    """
    candidate = str(host).strip().lower()
    if candidate not in LOOPBACK_HOSTS:
        raise Refused(
            'the local model runtime may only be reached on a loopback address; '
            f'got {host!r}'
        )
    return candidate


def loopback_json(
    method: str, path: str, payload: dict[str, Any] | None = None, *,
    host: str, port: int, timeout: float = 5.0, max_response_bytes: int | None = None,
) -> dict[str, Any]:
    """One bounded loopback request, with no inherited proxy or redirect."""
    host = assert_loopback_host(host)
    if max_response_bytes is None:
        max_response_bytes = MAX_RESPONSE_BYTES
    import urllib.error
    import urllib.request

    # A local runtime must not redirect a prompt to another destination or
    # forward it through a proxy inherited from the owner's environment.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise Refused('the local model runtime returned a redirect')

    if not path.startswith('/api/') or any(character in path for character in ('?', '#', '\\', '\r', '\n')):
        raise Refused('the local model runtime requires an API path')
    host = '[::1]' if host == '::1' else host
    url = f'http://{host}:{port}{path}'
    data = None
    headers = {'Accept': 'application/json'}
    if payload is not None:
        data = json.dumps(payload).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    request = urllib.request.Request(url, data=data, headers=headers, method=method)  # noqa: S310 - loopback only
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        body_bytes = response.read(max_response_bytes + 1)
    if len(body_bytes) > max_response_bytes:
        raise Refused('the local model runtime response exceeds the size limit')
    body = body_bytes.decode('utf-8', 'replace')
    try:
        parsed = json.loads(body)
    except ValueError:
        return {'raw': body}
    if isinstance(parsed, dict):
        return parsed
    return {'value': parsed}
