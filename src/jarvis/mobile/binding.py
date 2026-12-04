"""How the companion API may bind to a socket.

The companion is reached over the loopback interface. A non-loopback bind is
possible only when the owner has explicitly authorised that exact address, the
authorisation is recorded in the database, and it has neither expired nor been
revoked. There is no tunnel and there is no public listener: both are refused
outright rather than merely left disabled.

``jarvis.mobile.transport.TransportPolicy`` states how the companion is
*reached* (loopback only, always). This module states how the companion API
server may *bind*, and it adds the single escape hatch the owner is allowed:
one recorded, revocable authorisation for one exact address. The authorisation
is recorded by the owner in the desktop application, never over the companion
API, so a phone cannot widen its own reach.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.errors import Refused
from .transport import LOOPBACK_HOSTS


class BindAuthorisation(BaseModel):
    """A recorded owner authorisation for one non-loopback bind address.

    The record is durable: it survives a restart and it is revoked explicitly.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    bind_host: str
    owner_id: str
    reason: str
    authorised_at: float = 0.0
    expires_at: float = 0.0
    revoked_at: float | None = None

    def is_active(self, *, now: float) -> bool:
        """True when the authorisation may still be used."""
        if self.revoked_at is not None:
            return False
        expired = bool(self.expires_at) and self.expires_at <= now
        return not expired

    def describe(self) -> dict[str, Any]:
        """The JSON shape reported to the HUD and the API."""
        return self.model_dump(mode='json')


class BindPolicy(BaseModel):
    """The bind policy of the companion API server.

    ``bind_host`` is loopback by default. A non-loopback host needs a recorded
    owner authorisation. ``tunnel`` and ``public_exposure`` are not implemented
    at all: setting them is refused, not ignored.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    bind_host: str = '127.0.0.1'
    bind_port: int = Field(default=8765, ge=1, le=65535)
    public_exposure: bool = False
    tunnel: bool = False

    def describe(self) -> dict[str, Any]:
        """The JSON shape reported to the HUD and the API."""
        return self.model_dump(mode='json')


def is_loopback(host: str) -> bool:
    """True when the host is one of the loopback addresses."""
    return str(host).strip().lower() in LOOPBACK_HOSTS


def assert_bind_allowed(
    policy: BindPolicy,
    *,
    authorisation: BindAuthorisation | None = None,
    now: float = 0.0,
) -> str:
    """Return the host that may be bound, or refuse.

    A loopback host is always allowed. Any other host needs a recorded, active
    owner authorisation for that exact address. A tunnel or a public listener
    is refused outright: neither exists in this product.
    """
    if policy.tunnel:
        raise Refused(
            'no tunnel is implemented for the mobile companion; it is reached over loopback only',
            code='tunnel_not_implemented',
        )
    if policy.public_exposure:
        raise Refused(
            'public exposure is not implemented for the mobile companion',
            code='public_exposure_refused',
        )
    host = str(policy.bind_host).strip().lower()
    if not host:
        raise Refused('a bind host is required', code='bind_host_required')
    if is_loopback(host):
        return host
    if authorisation is None:
        raise Refused(
            f'a non-loopback bind ({host}) needs a recorded owner authorisation for that address',
            code='bind_not_authorised',
        )
    if authorisation.bind_host.strip().lower() != host:
        raise Refused(
            f'the recorded owner authorisation covers {authorisation.bind_host}, not {host}',
            code='bind_not_authorised',
        )
    if not authorisation.is_active(now=now):
        raise Refused(
            f'the owner authorisation for {host} is expired or revoked',
            code='bind_authorisation_inactive',
        )
    return host


__all__ = [
    'BindAuthorisation',
    'BindPolicy',
    'assert_bind_allowed',
    'is_loopback',
]
