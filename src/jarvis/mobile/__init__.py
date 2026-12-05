"""Mobile companion prototype (F6-03).

A phone can be paired explicitly, holds a short-lived credential for a narrow set
of scopes, can read task state and can ask for work. It can never approve an
action, and the owner can revoke it at any time.

The transport is loopback only. There is no LAN listener, no public listener, no
tunnel, no APK, no installer and no packaging.

:mod:`jarvis.mobile.api` adds the HTTP surface of that companion: a
framework-agnostic router, a FastAPI adapter (``mount()``) and the device
credential with its signed, single-use state changes.
"""

from __future__ import annotations

from .api import (
    DEFAULT_SIGNATURE_SKEW,
    DEVICE_ID_HEADER,
    DEVICE_NONCE_HEADER,
    DEVICE_SIGNATURE_HEADER,
    DEVICE_TIMESTAMP_HEADER,
    DEVICE_TOKEN_HEADER,
    OWNER_COOKIE,
    OWNER_CSRF_HEADER,
    STATE_CHANGING_METHODS,
    ApiRequest,
    ApiResponse,
    AuthKind,
    MobileRouter,
    NullTransport,
    OwnerAuthoriser,
    RequestContext,
    Route,
    SessionOwnerAuthoriser,
    Transport,
    mount,
    sign_request,
)
from .api import capability_report as api_capability_report
from .binding import BindAuthorisation, BindPolicy, assert_bind_allowed, is_loopback
from .models import DeviceStatus, MobileScope, MobileTaskView, PairedDevice, PairingRequest
from .pairing import DEFAULT_CREDENTIAL_TTL, DEFAULT_PAIRING_TTL, PairingService
from .schema import MIGRATIONS
from .service import MobileCompanion, build_mobile_companion, capability_report
from .store import MobileStore
from .transport import LOOPBACK_HOSTS, TransportPolicy, assert_loopback, transport_policy

__all__ = [
    'DEFAULT_CREDENTIAL_TTL',
    'DEFAULT_PAIRING_TTL',
    'DEFAULT_SIGNATURE_SKEW',
    'DEVICE_ID_HEADER',
    'DEVICE_NONCE_HEADER',
    'DEVICE_SIGNATURE_HEADER',
    'DEVICE_TIMESTAMP_HEADER',
    'DEVICE_TOKEN_HEADER',
    'LOOPBACK_HOSTS',
    'MIGRATIONS',
    'OWNER_COOKIE',
    'OWNER_CSRF_HEADER',
    'STATE_CHANGING_METHODS',
    'ApiRequest',
    'ApiResponse',
    'AuthKind',
    'BindAuthorisation',
    'BindPolicy',
    'DeviceStatus',
    'MobileCompanion',
    'MobileRouter',
    'MobileScope',
    'MobileTaskView',
    'MobileStore',
    'NullTransport',
    'OwnerAuthoriser',
    'PairedDevice',
    'PairingRequest',
    'PairingService',
    'RequestContext',
    'Route',
    'SessionOwnerAuthoriser',
    'Transport',
    'TransportPolicy',
    'api_capability_report',
    'assert_bind_allowed',
    'assert_loopback',
    'build_mobile_companion',
    'capability_report',
    'is_loopback',
    'mount',
    'sign_request',
    'transport_policy',
]
