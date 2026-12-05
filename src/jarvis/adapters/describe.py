"""Describe every live adapter through the one contract.

Each family already knows how to report its own capabilities and health. This module
does not invent anything: it reads what the family reports and puts it into the
common shape, so the HUD, the API and the CLI all show the same contract version
and the same fields for every adapter.

The families stay separate. A voice adapter is never described as a reasoning
provider, and an integration is never described as a control adapter, because the
consent that authorises them is different.
"""

from __future__ import annotations

from typing import Any

from ..core.clock import now
from .contract import (
    AdapterCapabilities,
    AdapterDescriptor,
    AdapterFamily,
    AdapterHealth,
    AdapterIdentity,
    AdapterUsage,
)
from .registry import AdapterRegistry


def _voice_descriptor(provider: Any) -> AdapterDescriptor:
    capabilities = provider.capabilities()
    health = provider.health()
    return AdapterDescriptor(
        identity=AdapterIdentity(
            adapter_id=capabilities.provider_id,
            family=AdapterFamily.VOICE,
            title=capabilities.title,
            authorised=bool(getattr(health, 'authorised', False)),
            network=bool(capabilities.network),
        ),
        capabilities=AdapterCapabilities(
            streaming=bool(capabilities.streaming_input or capabilities.streaming_output),
            structured_actions=False,
            deadlines=True,
            cancellation=True,
            usage_reporting=True,
            typed_errors=True,
            requires_credential=bool(getattr(provider, 'requires_credential', True)),
            live_audio=bool(capabilities.live_audio),
            inference=False,
            languages=tuple(capabilities.languages or ()),
        ),
        health=AdapterHealth(
            adapter_id=capabilities.provider_id,
            healthy=str(getattr(health, 'status', 'unknown')).lower() == 'ok',
            status=str(getattr(health, 'status', 'unknown')),
            detail=health.detail,
            checked_at=float(getattr(health, 'checked_at', now())),
        ),
        usage=AdapterUsage(unit='audio_seconds'),
        details={
            'transcription': bool(capabilities.transcription),
            'cost_class': str(getattr(capabilities, 'cost_class', '')),
            'latency_class': str(getattr(capabilities, 'latency_class', '')),
            'evidence': capabilities.evidence,
        },
    )


def _provider_descriptor(provider_id: str, provider: Any) -> AdapterDescriptor:
    capabilities = provider.capabilities()
    health = provider.health()
    return AdapterDescriptor(
        identity=AdapterIdentity(
            adapter_id=provider_id,
            family=AdapterFamily.PROVIDER,
            title=capabilities.title,
            authorised=True,
            network=bool(capabilities.network),
        ),
        capabilities=AdapterCapabilities(
            streaming=bool(capabilities.streaming),
            structured_actions=bool(capabilities.structured_actions),
            deadlines=True,
            cancellation=True,
            usage_reporting=True,
            typed_errors=True,
            requires_credential=False,
            live_audio=bool(capabilities.live_audio),
            inference=bool(capabilities.inference),
            languages=tuple(capabilities.languages or ()),
        ),
        health=AdapterHealth(
            adapter_id=provider_id,
            healthy=bool(health.healthy),
            status='ok' if health.healthy else 'degraded',
            detail=health.detail,
            checked_at=float(getattr(health, 'checked_at', now())),
        ),
        usage=AdapterUsage(unit='usd'),
        details={'selected': provider_id},
    )


def _integration_descriptor(name: str, integration: Any) -> AdapterDescriptor:
    capability = integration.capability()
    status = str(capability.status.value)
    return AdapterDescriptor(
        identity=AdapterIdentity(
            adapter_id=name,
            family=AdapterFamily.INTEGRATION,
            title=name,
            authorised=status == 'available',
            network=True,
        ),
        capabilities=AdapterCapabilities(
            streaming=False,
            structured_actions=False,
            deadlines=True,
            cancellation=True,
            usage_reporting=False,
            typed_errors=True,
            requires_credential=bool(capability.scopes),
            live_audio=False,
            inference=False,
        ),
        health=AdapterHealth(
            adapter_id=name,
            healthy=status == 'available',
            status=status,
            detail=capability.reason,
            checked_at=now(),
        ),
        usage=AdapterUsage(unit='requests'),
        details={'scopes': list(capability.scopes)},
    )


def _control_descriptor(adapter: Any) -> AdapterDescriptor:
    status = adapter.capability_status()
    features = dict(getattr(status, 'features', {}) or {})
    return AdapterDescriptor(
        identity=AdapterIdentity(
            adapter_id=status.adapter_id,
            family=AdapterFamily.CONTROL,
            title=status.adapter_id,
            authorised=True,
            network=False,
        ),
        capabilities=AdapterCapabilities(
            streaming=False,
            structured_actions=True,
            deadlines=True,
            cancellation=True,
            usage_reporting=False,
            typed_errors=True,
            requires_credential=False,
            live_audio=False,
            inference=False,
        ),
        health=AdapterHealth(
            adapter_id=status.adapter_id,
            healthy=bool(status.available),
            status='available' if status.available else 'unavailable',
            detail=status.detail,
            checked_at=now(),
        ),
        usage=AdapterUsage(unit='requests'),
        details={'features': features},
    )


def build_adapter_registry(app: Any) -> AdapterRegistry:
    """Build the registry from the adapters the running app actually has.

    Nothing is created and nothing is called: the registry only reads what each
    family already reports.
    """
    registry = AdapterRegistry()

    voice = getattr(app, 'voice', None)
    if voice is not None:
        for provider_id in sorted(getattr(voice, 'providers', {})):
            registry.register(_voice_descriptor(voice.providers[provider_id]))

    router = getattr(app, 'router', None)
    if router is not None:
        for provider_id, provider in sorted(router.adapters().items()):
            registry.register(_provider_descriptor(provider_id, provider))

    integrations = getattr(app, 'integrations', None)
    if integrations is not None:
        for name, integration in sorted(integrations.integrations().items()):
            registry.register(_integration_descriptor(name, integration))

    control = getattr(app, 'control', None)
    if control is not None:
        for adapter in control.adapters().values():
            registry.register(_control_descriptor(adapter))

    return registry


__all__ = ['build_adapter_registry']
