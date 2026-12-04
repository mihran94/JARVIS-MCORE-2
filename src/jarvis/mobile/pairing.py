"""Device pairing, short-lived credentials and revocation.

The pairing handshake has three deliberate steps:

1. the device asks to be paired and receives nothing but a request id;
2. the *owner* approves the request and receives a single-use pairing code;
3. the device exchanges that code for a short-lived credential.

Only the fingerprint of a code or a credential is stored, never the secret itself.
Revocation is written to the database, so it survives a restart and blocks the
device immediately and permanently.
"""

from __future__ import annotations

from collections.abc import Callable

from ..core.clock import now
from ..core.errors import NotFound, Refused
from ..core.hashing import constant_time_eq
from ..core.ids import new_id, new_token, token_fingerprint
from .models import DeviceStatus, MobileScope, PairedDevice
from .store import MobileStore


def _normalize_scopes(scopes: object) -> tuple[MobileScope, ...]:
    """Accept a scope, a scope name or a sequence of them, and return a tuple."""
    if scopes is None:
        return DEFAULT_SCOPES
    candidates = [scopes] if isinstance(scopes, (MobileScope, str)) else list(scopes)  # type: ignore[arg-type]
    normalized: list[MobileScope] = []
    for candidate in candidates:
        if isinstance(candidate, MobileScope):
            normalized.append(candidate)
            continue
        try:
            normalized.append(MobileScope(str(candidate)))
        except ValueError as exc:
            raise Refused(f'unknown mobile scope: {candidate!r}') from exc
    return tuple(normalized)

#: How long a pairing request and its code stay usable.
DEFAULT_PAIRING_TTL = 120.0
#: How long a device credential stays usable.
DEFAULT_CREDENTIAL_TTL = 900.0

MAX_LABEL_CHARS = 64
DEFAULT_SCOPES: tuple[MobileScope, ...] = (MobileScope.READ_TASKS,)


class PairingService:
    """Pairing, authentication and revocation for companion devices."""

    def __init__(
        self,
        store: MobileStore,
        *,
        owner_id: str = 'local-owner',
        clock: Callable[[], float] = now,
        pairing_ttl: float = DEFAULT_PAIRING_TTL,
        credential_ttl: float = DEFAULT_CREDENTIAL_TTL,
    ) -> None:
        self.store = store
        self.owner_id = owner_id
        self.clock = clock
        self.pairing_ttl = float(pairing_ttl)
        self.credential_ttl = float(credential_ttl)

    # ------------------------------------------------------------------ requesting
    def request_pairing(self, label: str, *, scopes: tuple[MobileScope, ...] = DEFAULT_SCOPES) -> PairedDevice:
        """Step one: the device asks to be paired.

        No credential is issued here. The request waits for the owner.
        """
        name = str(label).strip()
        if not name or len(name) > MAX_LABEL_CHARS:
            raise Refused(f'the device label must be 1 to {MAX_LABEL_CHARS} characters')
        stamp = self.clock()
        request = self.store.create_request(
            request_id=new_id('mpr'),
            label=name,
            scopes=_normalize_scopes(scopes),
            created_at=stamp,
            expires_at=stamp + self.pairing_ttl,
        )
        return PairedDevice(
            device_id=request.request_id,
            label=request.label,
            status=DeviceStatus.REQUESTED,
            scopes=request.scopes,
            created_at=request.created_at,
            expires_at=request.expires_at,
        )

    # ------------------------------------------------------------------ approving
    def approve_pairing(
        self,
        request_id: str,
        *,
        scopes: tuple[MobileScope, ...] = DEFAULT_SCOPES,
    ) -> dict[str, object]:
        """Step two: the owner approves the request and receives a single-use code.

        The code is shown once and is never stored in plain text.
        """
        request = self.store.get_request(request_id)
        if request is None:
            raise NotFound(f'Unknown pairing request: {request_id!r}')
        if request.status is not DeviceStatus.REQUESTED:
            raise Refused(f'the pairing request is {request.status.value} and cannot be approved')
        stamp = self.clock()
        if request.expires_at <= stamp:
            raise Refused('the pairing request has expired')
        code = new_token()
        granted = _normalize_scopes(scopes)
        if not self.store.approve_request(
            request_id,
            code_fingerprint=token_fingerprint(code),
            scopes=granted,
            expires_at=stamp + self.pairing_ttl,
        ):
            raise Refused('the pairing request could not be approved')
        return {
            'request_id': request_id,
            'label': request.label,
            'code': code,
            'scopes': [scope.value for scope in granted],
            'expires_at': stamp + self.pairing_ttl,
            'note': 'this code is shown once and can be used only once',
        }

    # ------------------------------------------------------------------ completing
    def complete_pairing(self, request_id: str, code: str) -> dict[str, object]:
        """Step three: the device exchanges the owner code for a credential.

        The credential is short lived and is returned exactly once.
        """
        request = self.store.get_request(request_id)
        if request is None:
            raise NotFound(f'Unknown pairing request: {request_id!r}')
        if request.status is not DeviceStatus.APPROVED:
            raise Refused(f'the pairing request is {request.status.value} and cannot be completed')
        stamp = self.clock()
        if request.expires_at <= stamp:
            raise Refused('the pairing request has expired')
        stored = self.store.request_code_fingerprint(request_id)
        if stored is None or not constant_time_eq(stored, token_fingerprint(str(code))):
            raise Refused('the pairing code is not valid', code='pairing_code_invalid')

        device_token = new_token()
        device = PairedDevice(
            device_id=new_id('mdev'),
            label=request.label,
            status=DeviceStatus.PAIRED,
            scopes=request.scopes,
            token_fingerprint=token_fingerprint(device_token),
            created_at=stamp,
            expires_at=stamp + self.credential_ttl,
        )
        self.store.upsert_device(device)
        if not self.store.consume_request(request_id, consumed_at=stamp):
            raise Refused('the pairing request could not be consumed')
        return {
            'device_id': device.device_id,
            'label': device.label,
            'device_token': device_token,
            'scopes': [scope.value for scope in device.scopes],
            'expires_at': device.expires_at,
            'note': 'this credential is shown once and expires; pair again to continue',
        }

    # -------------------------------------------------------------- authenticating
    def authenticate(self, device_id: str, token: str) -> PairedDevice:
        """Validate a credential and return the device.

        Raises Refused for an unknown, unpaired, revoked, expired or wrong
        credential. A revoked device is refused before its credential is even
        compared, so revocation always wins.
        """
        device = self.store.get_device(device_id)
        if device is None:
            raise Refused('the device is not paired', code='device_unknown')
        if device.status is DeviceStatus.REVOKED:
            raise Refused('the device has been revoked', code='device_revoked')
        if device.status is not DeviceStatus.PAIRED:
            raise Refused(f'the device is {device.status.value} and cannot authenticate', code='device_not_paired')
        stamp = self.clock()
        if device.expires_at <= stamp:
            raise Refused('the device credential has expired', code='credential_expired')
        if not constant_time_eq(device.token_fingerprint, token_fingerprint(str(token))):
            raise Refused('the device credential is not valid', code='credential_invalid')
        self.store.touch_device(device_id, seen_at=stamp)
        return device.model_copy(update={'last_seen_at': stamp})

    # ------------------------------------------------------------------- revoking
    def revoke(self, device_id: str) -> dict[str, object]:
        """Revoke a device. It can never authenticate again."""
        device = self.store.get_device(device_id)
        if device is None:
            raise NotFound(f'Unknown device: {device_id!r}')
        stamp = self.clock()
        self.store.revoke_device(device_id, revoked_at=stamp)
        return {
            'device_id': device_id,
            'status': DeviceStatus.REVOKED.value,
            'revoked_at': stamp,
            'note': 'the device credential is refused from now on',
        }

    def devices(self) -> list[PairedDevice]:
        """Every device known to the store."""
        return self.store.list_devices()


__all__ = [
    'DEFAULT_CREDENTIAL_TTL',
    'DEFAULT_PAIRING_TTL',
    'DEFAULT_SCOPES',
    'PairingService',
]
