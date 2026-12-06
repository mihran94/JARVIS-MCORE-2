"""The versioned adapter contract (blueprint section 8).

Every adapter in JARVIS - a voice backend, a reasoning provider, an external
integration, a control adapter - answers the same questions, and the answers are
recorded with a contract version so a change in the contract is visible instead of
silent.

The contract is deliberately small and deliberately versioned:

* an adapter declares an **identity**: its id, its family, and the contract version
  it implements;
* it declares its **capabilities**: streaming, structured actions, deadlines,
  cancellation, usage reporting, typed errors, and whether it reaches the network;
* it reports **health**, honestly, including when it is not authorised;
* it reports **usage**: an estimate before the call and the actual after it.

Three rules hold for every adapter, whatever its family:

1. An adapter that declares a contract version this build does not support is
   **refused**, not silently tolerated.
2. An adapter never approves its own call and never owns operating-system
   permission. It proposes; the policy gateway and the tool broker decide.
3. No silent fallback. Moving data to another adapter needs the owner's
   authorisation, so the family and the authorisation state are part of the
   identity and are always reported.

This module is dependency-free on purpose: it is imported by every family and must
never drag a family into another one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

#: The contract version this build implements.
CONTRACT_VERSION = '1.0'

#: Every contract version this build can speak. An adapter declaring anything else
#: is refused at registration time.
SUPPORTED_CONTRACT_VERSIONS: tuple[str, ...] = ('1.0',)


class AdapterFamily(StrEnum):
    """Which family an adapter belongs to.

    The family decides who may authorise it. A voice adapter and a reasoning
    provider carry different consent, so they are never pooled.
    """

    VOICE = 'voice'
    PROVIDER = 'provider'
    INTEGRATION = 'integration'
    CONTROL = 'control'
    CREATIVE = 'creative'


class AdapterErrorCode(StrEnum):
    """The typed failures an adapter can report."""

    NOT_AUTHORISED = 'adapter_not_authorised'
    UNAVAILABLE = 'adapter_unavailable'
    UNSUPPORTED_CONTRACT_VERSION = 'adapter_unsupported_contract_version'
    DUPLICATE_ADAPTER_ID = 'adapter_duplicate_id'
    DEADLINE_EXCEEDED = 'adapter_deadline_exceeded'
    CANCELLED = 'adapter_cancelled'
    INVALID_RESPONSE = 'adapter_invalid_response'
    UNSUPPORTED_CAPABILITY = 'adapter_unsupported_capability'


class AdapterError(Exception):
    """A typed adapter failure.

    It carries a stable code so a caller can branch on the failure instead of
    matching on a message.
    """

    def __init__(self, code: AdapterErrorCode | str, message: str = ''):
        self.code = str(getattr(code, 'value', code))
        self.message = message or self.code
        super().__init__(self.message)


@dataclass(frozen=True)
class AdapterIdentity:
    """Who the adapter is and which contract it speaks."""

    adapter_id: str
    family: AdapterFamily
    title: str
    contract_version: str = CONTRACT_VERSION
    implementation_version: str = '1.0.0'
    #: The owner's authorisation switch, when the family has one.
    authorised: bool = False
    #: Whether this adapter moves data off the machine.
    network: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            'adapter_id': self.adapter_id,
            'family': self.family.value,
            'title': self.title,
            'contract_version': self.contract_version,
            'implementation_version': self.implementation_version,
            'authorised': self.authorised,
            'network': self.network,
        }


@dataclass(frozen=True)
class AdapterCapabilities:
    """What the adapter can do. Declared, never assumed."""

    streaming: bool = False
    structured_actions: bool = False
    deadlines: bool = False
    cancellation: bool = False
    usage_reporting: bool = False
    typed_errors: bool = True
    requires_credential: bool = False
    live_audio: bool = False
    inference: bool = False
    languages: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            'streaming': self.streaming,
            'structured_actions': self.structured_actions,
            'deadlines': self.deadlines,
            'cancellation': self.cancellation,
            'usage_reporting': self.usage_reporting,
            'typed_errors': self.typed_errors,
            'requires_credential': self.requires_credential,
            'live_audio': self.live_audio,
            'inference': self.inference,
            'languages': list(self.languages),
        }


@dataclass(frozen=True)
class AdapterHealth:
    """The honest state of the adapter right now."""

    adapter_id: str
    healthy: bool
    status: str
    detail: str
    checked_at: float

    def as_dict(self) -> dict[str, Any]:
        return {
            'adapter_id': self.adapter_id,
            'healthy': self.healthy,
            'status': self.status,
            'detail': self.detail,
            'checked_at': self.checked_at,
        }


@dataclass(frozen=True)
class AdapterUsage:
    """What the adapter cost, or is expected to cost.

    The unit names the currency of the number so a caller never has to guess:
    usd, characters, audio_seconds or requests.
    """

    estimated: float = 0.0
    actual: float = 0.0
    unit: str = 'requests'

    @property
    def billable(self) -> bool:
        """True when a request on this path can incur a charge."""
        return self.estimated > 0.0 or self.actual > 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            'estimated': self.estimated,
            'actual': self.actual,
            'unit': self.unit,
            'billable': self.billable,
        }


@dataclass(frozen=True)
class AdapterDescriptor:
    """Everything the contract says about one adapter."""

    identity: AdapterIdentity
    capabilities: AdapterCapabilities
    health: AdapterHealth
    usage: AdapterUsage = field(default_factory=AdapterUsage)
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            'identity': self.identity.as_dict(),
            'capabilities': self.capabilities.as_dict(),
            'health': self.health.as_dict(),
            'usage': self.usage.as_dict(),
            'details': dict(self.details),
        }


def check_contract_version(version: str) -> str:
    """Return the version when this build speaks it, refuse otherwise.

    An adapter whose contract version is unknown is refused rather than tolerated:
    a silent version mismatch is how a capability quietly disappears.
    """
    if version not in SUPPORTED_CONTRACT_VERSIONS:
        raise AdapterError(
            AdapterErrorCode.UNSUPPORTED_CONTRACT_VERSION,
            f'Adapter contract version {version!r} is not supported; '
            f'supported: {", ".join(SUPPORTED_CONTRACT_VERSIONS)}',
        )
    return version


__all__ = [
    'CONTRACT_VERSION',
    'SUPPORTED_CONTRACT_VERSIONS',
    'AdapterCapabilities',
    'AdapterDescriptor',
    'AdapterError',
    'AdapterErrorCode',
    'AdapterFamily',
    'AdapterHealth',
    'AdapterIdentity',
    'AdapterUsage',
    'check_contract_version',
]
