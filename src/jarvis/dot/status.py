"""Read the owner's own provider configuration for the fallback plan.

Everything here is local. It reads the owner's settings file, checks whether a
credential is *present* (never its value), checks whether a transport is wired on this
machine and asks the local model runtime, if there is one, which models it has. **No
vendor is contacted**, so nothing here says anything about a provider's state at the
vendor, and the quota of every remote provider stays ``unknown``.

The three fields it reports mean exactly this:

``configured``
    The owner set this provider up: it is enabled and the pieces it needs are present.
``available``
    It is wired on this machine: the transport imports and publishes an endpoint, or the
    local runtime answered.
``healthy``
    The local preconditions of a request all hold. It is a statement about this machine
    and never about the vendor.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from ..core.credential_file import FileCredentialStore
from ..core.json_file import read_json_object
from ..core.loopback_http import loopback_json
from ..core.ollama_inventory import model_inventory

#: The voice providers whose configuration lives in the owner's settings file.
VOICE_PROVIDERS: tuple[str, ...] = ('gemini_live', 'openai', 'minimax', 'groq')

#: Where each voice transport publishes its endpoint.
_VOICE_ENDPOINTS: dict[str, tuple[str, str]] = {
    'gemini_live': ('gemini_live', 'GEMINI_LIVE_ENDPOINT'),
    'openai': ('openai_realtime', 'OPENAI_REALTIME_ENDPOINT'),
    'minimax': ('minimax', 'MINIMAX_T2A_ENDPOINT'),
    'groq': ('groq', 'GROQ_TRANSCRIPTION_ENDPOINT'),
}

#: The providers whose requests can put money on the invoice. This mirrors
#: ``jarvis.voice.settings.CAN_INCUR_CHARGES`` and is repeated here so that the
#: fallback plan does not have to import the whole voice stack.
CHARGEABLE_PROVIDERS: frozenset[str] = frozenset({'gemini_live', 'openai', 'minimax', 'groq'})

#: The local model runtime. It is only ever reached on loopback.
_LOCAL_RUNTIME_HOST = '127.0.0.1'
_LOCAL_RUNTIME_PORT = 11434
_LOCAL_RUNTIME_TIMEOUT = 1.0


def voice_endpoint(provider_id: str) -> str:
    """The published endpoint of one voice transport, if that transport is importable.

    A missing optional transport must not hide the alternative from the owner, so the
    endpoint is reported as unknown rather than guessed.
    """
    target = _VOICE_ENDPOINTS.get(provider_id)
    if target is None:
        return ''
    module, name = target
    try:
        module_object = __import__(f'jarvis.voice.transports.{module}', fromlist=[name])
    except ImportError:
        return ''
    return str(getattr(module_object, name, '') or '')


def _voice_status(data_root: Path, provider_id: str) -> dict[str, Any]:
    """The local state of one voice provider, from the owner's own configuration."""
    settings = read_json_object(data_root / 'providers.json')
    entry = settings.get(provider_id)
    entry = dict(entry) if isinstance(entry, dict) else {}
    authorised = bool(entry.get('authorised', False))
    try:
        cap = float(entry.get('cap', 0.0))
    except (TypeError, ValueError):
        cap = 0.0
    credential_present = FileCredentialStore(data_root / 'credentials.json').has(provider_id)
    endpoint = voice_endpoint(provider_id)

    reasons: list[str] = []
    if not authorised:
        reasons.append('the owner has not enabled this provider')
    if not credential_present:
        reasons.append('no credential is stored')
    if not endpoint:
        reasons.append('no transport is wired, so nothing can be sent')
    if provider_id in CHARGEABLE_PROVIDERS and cap <= 0.0:
        reasons.append('the spending cap is zero, so a request on this path would be refused')

    configured = authorised and credential_present
    available = bool(endpoint)
    return {
        'configured': configured,
        'available': available,
        'healthy': configured and available and not reasons,
        'detail': '; '.join(reasons) if reasons else 'the local setup is complete; the vendor was not contacted',
        # A quota this client cannot see is never guessed at.
        'quota': 'unknown',
    }


def _mock_status() -> dict[str, Any]:
    """The built-in deterministic planner."""
    return {
        'configured': True,
        'available': True,
        'healthy': True,
        'detail': 'the built-in deterministic planner; it runs locally and makes no network call',
        'quota': 'not_applicable',
    }


def _local_runtime_models() -> tuple[bool, list[str]]:
    """Ask the local model runtime which models it has. Never leaves the loopback.

    Returns whether the runtime answered and the names it advertises. A runtime that
    does not answer is not an error: it means the local planner is not available.
    """
    try:
        payload = loopback_json(
            'GET',
            '/api/tags',
            host=_LOCAL_RUNTIME_HOST,
            port=_LOCAL_RUNTIME_PORT,
            timeout=_LOCAL_RUNTIME_TIMEOUT,
        )
    except Exception:  # noqa: BLE001 - an absent local runtime is a state, not a failure
        return False, []
    try:
        inventory = model_inventory(payload)
    except Exception:  # noqa: BLE001 - a malformed inventory is not usable
        return False, []
    return True, sorted(name for name, row in inventory.items() if row is not None)


def _local_status() -> dict[str, Any]:
    """The local model runtime, which is free and needs no credential."""
    answered, models = _local_runtime_models()
    if not answered:
        return {
            'configured': False,
            'available': False,
            'healthy': False,
            'detail': 'the local model runtime did not answer on the loopback interface',
            'quota': 'not_applicable',
        }
    if not models:
        return {
            'configured': False,
            'available': True,
            'healthy': False,
            'detail': 'the local model runtime answered but advertises no eligible local model',
            'quota': 'not_applicable',
        }
    return {
        'configured': True,
        'available': True,
        'healthy': True,
        'detail': f'the local model runtime advertises {len(models)} eligible local model(s): {", ".join(models)}',
        'quota': 'not_applicable',
    }


def local_status(data_root: Path | str) -> Callable[[str], Mapping[str, Any]]:
    """Return a lookup that reports the local state of one provider.

    The lookup never raises and never contacts a vendor. A provider it does not know
    is reported as not configured, so it cannot be approved by accident.
    """

    root = Path(data_root)

    def lookup(provider_id: str) -> Mapping[str, Any]:
        if provider_id == 'mock':
            return _mock_status()
        if provider_id == 'ollama-local':
            return _local_status()
        if provider_id in VOICE_PROVIDERS:
            return _voice_status(root, provider_id)
        return {
            'configured': False,
            'available': False,
            'healthy': False,
            'detail': 'this installation does not know this provider',
            'quota': 'unknown',
        }

    return lookup


__all__ = [
    'CHARGEABLE_PROVIDERS',
    'VOICE_PROVIDERS',
    'local_status',
    'voice_endpoint',
]
