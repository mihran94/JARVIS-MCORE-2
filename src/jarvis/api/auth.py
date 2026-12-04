"""Owner session authentication for the loopback API.

Design, and why:

* **Bootstrap token, single use.** ``serve`` prints a one-time URL. Redeeming it creates a
  session and sets an ``HttpOnly; SameSite=Strict`` cookie. The token is stored only as a
  SHA-256 fingerprint, so the database never contains a usable credential.
* **CSRF header on every state change.** A cross-origin page cannot set a custom header
  without a CORS preflight, and this server returns no CORS headers, so the preflight
  fails. Combined with ``SameSite=Strict`` this blocks cross-site state changes.
* **Origin allow-list.** A request that carries an ``Origin`` header must carry an
  allowed one.
* **Host allow-list.** Binding to 127.0.0.1 is not enough on its own: a DNS-rebinding
  attack can point a hostname at loopback. The ``Host`` header must name loopback.
* **No remote exposure.** There is no configuration that binds a non-loopback address.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ..core.clock import now
from ..core.errors import Refused
from ..core.hashing import constant_time_eq
from ..core.ids import new_id, new_token, token_fingerprint
from ..storage.repositories import Repositories

SESSION_COOKIE = 'jmc_session'
CSRF_HEADER = 'X-Jarvis-CSRF'
SESSION_TTL_SECONDS = 8 * 3600.0
BOOTSTRAP_TTL_SECONDS = 600.0
LOOPBACK_HOSTS = frozenset({'127.0.0.1', 'localhost', '::1'})


def assert_loopback(host: str) -> None:
    if host not in LOOPBACK_HOSTS:
        raise Refused(
            f'Refusing to bind {host!r}. Phase 1 exposes loopback only; '
            f'allowed: {", ".join(sorted(LOOPBACK_HOSTS))}.'
        )


class SessionAuth:
    def __init__(self, repos: Repositories, *, port: int, owner_id: str = 'local-owner'):
        self.repos = repos
        self.owner_id = owner_id
        self.allowed_origins = frozenset(
            {f'http://127.0.0.1:{port}', f'http://localhost:{port}', f'http://[::1]:{port}'}
        )
        self.allowed_hosts = frozenset(
            {f'127.0.0.1:{port}', f'localhost:{port}', f'[::1]:{port}', '127.0.0.1', 'localhost'}
        )

    # ------------------------------------------------------------------ bootstrap
    def issue_bootstrap(self) -> str:
        """Create a single-use bootstrap token. Only its fingerprint is persisted."""
        token = new_token()
        stamp = now()
        self.repos.insert_bootstrap(
            fingerprint=token_fingerprint(token),
            created_at=stamp,
            expires_at=stamp + BOOTSTRAP_TTL_SECONDS,
        )
        return token

    def redeem_bootstrap(self, token: str) -> tuple[str, str] | None:
        """Consume the bootstrap token and open a session. Returns ``(session, csrf)``."""
        stamp = now()
        if not self.repos.consume_bootstrap(fingerprint=token_fingerprint(token), ts=stamp):
            return None
        session_token = new_token()
        csrf_token = new_token()
        self.repos.insert_session(
            session_id=new_id('ses'),
            owner_id=self.owner_id,
            token_fingerprint=token_fingerprint(session_token),
            csrf_token=csrf_token,
            created_at=stamp,
            expires_at=stamp + SESSION_TTL_SECONDS,
        )
        return session_token, csrf_token

    # -------------------------------------------------------------------- session
    def lookup(self, session_token: str | None) -> sqlite3.Row | None:
        if not session_token or not isinstance(session_token, str):
            return None
        row = self.repos.find_session(token_fingerprint(session_token))
        if row is None or row['revoked_at'] is not None or row['expires_at'] <= now():
            return None
        return row

    def revoke(self, session_id: str) -> None:
        self.repos.update_session(session_id, revoked_at=now())

    def csrf_matches(self, session: sqlite3.Row, presented: str | None) -> bool:
        if not presented or not isinstance(presented, str):
            return False
        return constant_time_eq(presented, session['csrf_token'])

    # --------------------------------------------------------------------- checks
    def host_ok(self, host_header: str | None) -> bool:
        return host_header in self.allowed_hosts

    def origin_ok(self, origin: str | None) -> bool:
        # A request without Origin is not a browser navigation or form post from another
        # site; the CSRF header requirement still applies to every state change.
        return origin is None or origin in self.allowed_origins

    def describe(self) -> dict[str, Any]:
        return {
            'cookie': SESSION_COOKIE,
            'csrf_header': CSRF_HEADER,
            'allowed_origins': sorted(self.allowed_origins),
            'allowed_hosts': sorted(self.allowed_hosts),
            'session_ttl_seconds': SESSION_TTL_SECONDS,
        }
