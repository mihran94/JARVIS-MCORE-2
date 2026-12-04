"""Mobile companion prototype (F6-03).

A phone can be paired explicitly, holds a short-lived credential for a narrow set
of scopes, can read task state and can ask for work. It can never approve an
action, and the owner can revoke it at any time.

The transport is loopback only. There is no LAN listener, no public listener, no
tunnel, no APK, no installer and no packaging.
"""

from __future__ import annotations

from .models import DeviceStatus, MobileScope, MobileTaskView, PairedDevice, PairingRequest
from .pairing import DEFAULT_CREDENTIAL_TTL, DEFAULT_PAIRING_TTL, PairingService
from .schema import MIGRATIONS
from .service import MobileCompanion, build_mobile_companion, capability_report
from .store import MobileStore
from .transport import LOOPBACK_HOSTS, TransportPolicy, assert_loopback, transport_policy

__all__ = [
    'DEFAULT_CREDENTIAL_TTL',
    'DEFAULT_PAIRING_TTL',
    'DeviceStatus',
    'LOOPBACK_HOSTS',
    'MIGRATIONS',
    'MobileCompanion',
    'MobileScope',
    'MobileTaskView',
    'MobileStore',
    'PairedDevice',
    'PairingRequest',
    'PairingService',
    'TransportPolicy',
    'assert_loopback',
    'build_mobile_companion',
    'capability_report',
    'transport_policy',
]
