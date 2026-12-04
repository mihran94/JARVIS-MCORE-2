"""Typed records for the mobile companion (F6-03).

The companion is a *client* of the local API, not a second control plane. A phone
holds a short-lived credential for a narrow set of scopes, and the owner can
revoke the device at any time.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DeviceStatus(StrEnum):
    """The lifecycle of a paired device."""

    REQUESTED = 'requested'
    APPROVED = 'approved'
    PAIRED = 'paired'
    REVOKED = 'revoked'
    EXPIRED = 'expired'


class MobileScope(StrEnum):
    """What a paired device may do.

    The default grant is the narrowest one: reading task state.
    """

    READ_TASKS = 'read:tasks'
    REQUEST_TASK = 'request:task'
    REQUEST_APPROVAL = 'request:approval'


class PairedDevice(BaseModel):
    """One paired device.

    The credential itself is never stored. Only its SHA-256 fingerprint is kept,
    so a stolen database does not hand over a usable token.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    device_id: str
    label: str
    status: DeviceStatus
    scopes: tuple[MobileScope, ...] = ()
    token_fingerprint: str = ''
    created_at: float = 0.0
    expires_at: float = 0.0
    revoked_at: float | None = None
    last_seen_at: float | None = None

    def has_scope(self, scope: MobileScope) -> bool:
        """True when the device was granted the scope."""
        return scope in self.scopes

    def describe(self) -> dict[str, Any]:
        """The safe projection of the device. The fingerprint is never included."""
        return {
            'device_id': self.device_id,
            'label': self.label,
            'status': self.status.value,
            'scopes': [scope.value for scope in self.scopes],
            'created_at': self.created_at,
            'expires_at': self.expires_at,
            'revoked_at': self.revoked_at,
            'last_seen_at': self.last_seen_at,
        }


class PairingRequest(BaseModel):
    """A pairing request, and its single-use owner code."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    request_id: str
    label: str
    status: DeviceStatus
    scopes: tuple[MobileScope, ...] = ()
    created_at: float = 0.0
    expires_at: float = 0.0
    consumed_at: float | None = None


class MobileTaskView(BaseModel):
    """The redacted task projection a device is allowed to see."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    task_id: str
    goal: str
    status: str
    created_at: float
    updated_at: float
    error_code: str | None = None
    actions: list[dict[str, Any]] = Field(default_factory=list)


__all__ = [
    'DeviceStatus',
    'MobileScope',
    'MobileTaskView',
    'PairedDevice',
    'PairingRequest',
]
