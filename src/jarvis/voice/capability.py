"""The honest voice capability report.

The capability_report() function says what this build can actually do. It never claims
that a live backend works: a remote provider is 'not_authorised' until a credential is
present, and even with a credential it is 'authorised_no_transport', because this build
performs no network call.

The report is shaped for the HUD and the API: a flat list of providers with their
status, and a map of capability name to status and detail.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from ..core.clock import now
from .adapters import build_default_providers
from .credentials import CredentialStore
from .models import CapabilityState, ProviderStatus

#: Every capability this package implements, with its honest status and a reason.
CAPABILITY_CATALOG: tuple[tuple[str, CapabilityState, str], ...] = (
    (
        'provider_adapters',
        CapabilityState.AVAILABLE,
        'five adapters share one contract; a remote one refuses without a credential and none makes a network call',
    ),
    (
        'provider_selection',
        CapabilityState.AVAILABLE,
        'explicit selection with a recorded score table; a fallback is a recorded decision with a reason',
    ),
    (
        'streaming',
        CapabilityState.AVAILABLE,
        'typed chunk streams for audio in, audio out and transcript deltas, driven by fixtures',
    ),
    (
        'wake_word',
        CapabilityState.AVAILABLE,
        'the "Hey Jarvis" detector has a configurable threshold, near-miss counting and a cooldown',
    ),
    (
        'vad',
        CapabilityState.AVAILABLE,
        'energy and frame based speech start and stop with a hangover',
    ),
    (
        'conversation',
        CapabilityState.AVAILABLE,
        'idle, listening, thinking, speaking, interrupted and ended, with a bounded turn count',
    ),
    (
        'barge_in',
        CapabilityState.AVAILABLE,
        'playback is cancelled on barge-in and every interruption is recorded and bounded',
    ),
    (
        'capture_gate',
        CapabilityState.AVAILABLE,
        'a muted gate reads no frame at all from the device, so nothing can be captured',
    ),
    (
        'device_selection',
        CapabilityState.AVAILABLE,
        'devices are enumerated and selected from an injected backend',
    ),
    (
        'device_recovery',
        CapabilityState.AVAILABLE,
        'recovery is bounded; a device that cannot be recovered is reported unavailable and then refused',
    ),
    (
        'audio_modes',
        CapabilityState.AVAILABLE,
        'echo cancellation, noise suppression and gain modes; an unsupported mode is refused, never claimed',
    ),
    (
        'language_detection',
        CapabilityState.AVAILABLE,
        'Tamil, Tanglish, English and French from text and from fixture audio metadata',
    ),
    (
        'context',
        CapabilityState.AVAILABLE,
        'the context is redacted and capped in characters before it reaches a backend',
    ),
    (
        'voice_planning',
        CapabilityState.AVAILABLE,
        'a transcript becomes a typed plan request; the planner executes nothing',
    ),
    (
        'resilience',
        CapabilityState.AVAILABLE,
        'bounded retries with backoff, a recorded fallback and a hard stop when the budget is spent',
    ),
    (
        'cost_limits',
        CapabilityState.AVAILABLE,
        'a per-provider ceiling of 0.0 by default, usage counters and a hard refusal past the ceiling',
    ),
    (
        'live_audio',
        CapabilityState.NOT_TESTED,
        'no live backend was exercised in this build; the remote adapters are declarations only',
    ),
)


def capability_report(
    *,
    providers: Mapping[str, object] | None = None,
    credentials: CredentialStore | None = None,
    clock: Callable[[], float] = now,
) -> dict[str, Any]:
    """Report the honest status of every voice capability.

    'providers' and 'credentials' are injected so the report reflects the running
    system; without them the standard registry is described with no credential present.
    """
    registry: Mapping[str, object] = (
        providers
        if providers is not None
        else build_default_providers(credentials=credentials, clock=clock)
    )

    provider_rows: list[dict[str, Any]] = []
    for provider_id in sorted(registry):
        provider = registry[provider_id]
        capabilities = provider.capabilities()
        health = provider.health()
        provider_rows.append(
            {
                'provider_id': capabilities.provider_id,
                'title': capabilities.title,
                'status': health.status.value,
                'detail': health.detail,
                'authorised': bool(health.authorised),
                'streaming_input': capabilities.streaming_input,
                'streaming_output': capabilities.streaming_output,
                'live_audio': capabilities.live_audio,
                'transcription': capabilities.transcription,
                'languages': list(capabilities.languages),
                'cost_class': capabilities.cost_class.value,
                'latency_class': capabilities.latency_class.value,
                'network': capabilities.network,
                'evidence': capabilities.evidence,
                'checked_at': health.checked_at,
            }
        )

    credentials_present = {
        provider_id: bool(provider.health().authorised and provider.capabilities().provider_id != 'local')
        for provider_id, provider in sorted(registry.items())
    }

    capabilities: dict[str, dict[str, str]] = {
        name: {'status': status.value, 'detail': detail} for name, status, detail in CAPABILITY_CATALOG
    }

    not_configured: list[str] = []
    remote_authorised = any(
        row['authorised'] for row in provider_rows if row['provider_id'] != 'local'
    )
    if not remote_authorised:
        not_configured.append('live_provider')
    notes = [
        'No adapter in this package performs a network call; a backend is reachable only through an injected transport.',
        'The remote adapters declare what their vendor documents; none of those declarations was exercised here.',
    ]
    if any(row['status'] == ProviderStatus.AUTHORISED_NO_TRANSPORT.value for row in provider_rows):
        notes.append('A credential is present but this build has no transport, so no live audio can flow.')

    return {
        'package': 'jarvis.voice',
        'phase': 2,
        'generated_at': clock(),
        'network': False,
        'credentials_present': credentials_present,
        'providers': provider_rows,
        'capabilities': capabilities,
        'not_configured': not_configured,
        'notes': notes,
    }
