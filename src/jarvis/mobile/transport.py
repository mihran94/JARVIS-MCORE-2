"""Transport rules for the mobile companion.

The companion reaches the local API over the loopback interface only. There is no
LAN listener, no public listener and no tunnel: the phone talks to the same
loopback API as the HUD, through a reviewed and revocable credential.

No installer, APK or packaging exists. This module only describes and enforces
the transport boundary.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from ..core.errors import Refused

#: The only hosts the companion may be reached on.
LOOPBACK_HOSTS = frozenset({'127.0.0.1', '::1', 'localhost'})


def assert_loopback(host: str) -> str:
    """Return the host when it is a loopback address, otherwise refuse.

    Raises Refused for any other address, so a LAN or public bind can never be
    configured.
    """
    candidate = str(host).strip().lower()
    if candidate not in LOOPBACK_HOSTS:
        raise Refused(
            'the mobile companion may only be reached on a loopback address; ' f'got {host!r}'
        )
    return candidate


class TransportPolicy(BaseModel):
    """How the companion is allowed to connect."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    bind_host: str = '127.0.0.1'
    bind_port: int = 8765
    lan_exposure: bool = False
    public_exposure: bool = False
    encryption_required: bool = True
    credential_ttl_seconds: float = 900.0
    review_required_for_exposure: bool = True

    def validate(self) -> None:
        """Refuse any policy that would expose the API beyond loopback."""
        assert_loopback(self.bind_host)
        if self.lan_exposure or self.public_exposure:
            raise Refused(
                'LAN and public exposure are not permitted for the mobile companion; '
                'it is reached on the loopback interface only'
            )

    def describe(self) -> dict[str, Any]:
        """The JSON shape reported to the HUD and the API."""
        return self.model_dump(mode='json')


def transport_policy() -> TransportPolicy:
    """The default, reviewed transport policy."""
    policy = TransportPolicy()
    policy.validate()
    return policy


__all__ = ['LOOPBACK_HOSTS', 'TransportPolicy', 'assert_loopback', 'transport_policy']
