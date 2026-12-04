"""Offline support: the command registry, the optional local model runtime, and the
optional read-only smart-home integration (F6-02, F6-04).

Nothing in this package reaches the network. The only transport it owns is a
loopback HTTP client for an optional local model runtime, and that client is used
only when the owner has explicitly enabled the runtime.

Every capability reports an honest status: a capability that was never exercised
is never reported as working.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from .ollama import (
    LOOPBACK_HOSTS,
    LoopbackHttpTransport,
    OllamaAdapter,
    OllamaTransport,
    assert_loopback_host,
)
from .registry import (
    OfflineCommand,
    OfflineStatus,
    describe_offline,
    offline_command,
    offline_commands,
    supported_offline_commands,
)
from .smarthome import SmartHomeAdapter, SmartHomeDevice


class OfflineStack(BaseModel):
    """The optional offline integrations, assembled for the integrator."""

    model_config = ConfigDict(extra='forbid', frozen=True, arbitrary_types_allowed=True)

    local_models: OllamaAdapter
    smart_home: SmartHomeAdapter


def build_offline_stack(
    *,
    local_models: OllamaAdapter | None = None,
    smart_home: SmartHomeAdapter | None = None,
) -> OfflineStack:
    """Factory for the integrator: the optional offline integrations.

    Both are off by default: the local model runtime is disabled and the
    smart-home integration is disabled. Nothing here reaches the network.
    """
    return OfflineStack(
        local_models=local_models if local_models is not None else OllamaAdapter(),
        smart_home=smart_home if smart_home is not None else SmartHomeAdapter(),
    )


def capability_report(
    *,
    local_models: OllamaAdapter | None = None,
    smart_home: SmartHomeAdapter | None = None,
) -> dict[str, Any]:
    """The honest offline capability report for the HUD and the API.

    The local model runtime is only queried when the owner has enabled it, so a
    disabled adapter performs no request at all.
    """
    stack = build_offline_stack(local_models=local_models, smart_home=smart_home)
    runtime = stack.local_models
    runtime_status = runtime.status()

    report = describe_offline(local_models_available=bool(runtime_status['available']))
    report['local_model_runtime'] = runtime.capability_report()
    report['smart_home'] = stack.smart_home.capability_report()
    report['notes'].append(
        'The only possible outbound request is a loopback call to an optional local model runtime.'
    )
    return report


__all__ = [
    'LOOPBACK_HOSTS',
    'LoopbackHttpTransport',
    'OfflineCommand',
    'OfflineStack',
    'OfflineStatus',
    'OllamaAdapter',
    'OllamaTransport',
    'SmartHomeAdapter',
    'SmartHomeDevice',
    'assert_loopback_host',
    'build_offline_stack',
    'capability_report',
    'describe_offline',
    'offline_command',
    'offline_commands',
    'supported_offline_commands',
]
