"""Optional local model runtime adapter (loopback only, opt-in, never automatic).

This adapter talks to a local model runtime such as Ollama. Three rules are
enforced here and cannot be bypassed by configuration:

1. **Loopback only.** The host must be a loopback address. A remote host is
   refused before any request is attempted.
2. **Opt-in.** The adapter is disabled unless the owner enables it. When it is
   disabled no socket is opened at all.
3. **No unapproved model.** A model that is not on the owner approved list is
   refused before the runtime is contacted, so an unapproved model is never
   downloaded. Downloading even an approved model requires a separate, explicit
   owner decision.

The runtime reply is untrusted data: it is redacted before it is returned and is
never treated as an instruction.
"""

from __future__ import annotations

from typing import Any, Protocol

from ..core.errors import Refused
from ..core.loopback_http import LOOPBACK_HOSTS as LOOPBACK_HOSTS
from ..core.loopback_http import assert_loopback_host as assert_loopback_host
from ..core.loopback_http import loopback_json
from ..core.ollama_inventory import cloud_model_name, model_inventory
from ..core.redaction import redact

DEFAULT_PORT = 11434
DEFAULT_TIMEOUT = 5.0
MAX_PROMPT_CHARS = 8000
MAX_RESPONSE_CHARS = 8000
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class OllamaTransport(Protocol):
    """The minimal transport contract. Tests inject a fake; no socket is opened."""

    def call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]: ...


class LoopbackHttpTransport:
    """HTTP transport that can only reach the loopback interface.

    This is the one and only outbound request JARVIS can make. It is used only
    when the owner has explicitly enabled the local model runtime.
    """

    def __init__(self, *, host: str = '127.0.0.1', port: int = DEFAULT_PORT, timeout: float = DEFAULT_TIMEOUT):
        self.host = assert_loopback_host(host)
        self.port = int(port)
        self.timeout = float(timeout)

    def call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Perform one loopback request. Raises on any transport failure."""
        return loopback_json(
            method, path, payload, host=self.host, port=self.port, timeout=self.timeout,
            max_response_bytes=MAX_RESPONSE_BYTES,
        )


class OllamaAdapter:
    """Adapter for a local model runtime.

    The adapter never downloads a model that the owner has not approved by name,
    and never downloads anything at all unless the owner has separately allowed
    downloads.
    """

    provider_id = 'ollama-local'

    def __init__(
        self,
        *,
        host: str = '127.0.0.1',
        port: int = DEFAULT_PORT,
        enabled: bool = False,
        approved_models: frozenset[str] | set[str] = frozenset(),
        allow_download: bool = False,
        transport: OllamaTransport | None = None,
    ) -> None:
        self.host = assert_loopback_host(host)
        self.port = int(port)
        self.enabled = bool(enabled)
        self.approved_models = frozenset(approved_models)
        self.allow_download = bool(allow_download)
        self._transport: OllamaTransport = transport or LoopbackHttpTransport(host=self.host, port=self.port)

    # -------------------------------------------------------------------- status
    def status(self) -> dict[str, Any]:
        """The honest status of the local runtime."""
        if not self.enabled:
            return {
                'status': 'disabled',
                'available': False,
                'detail': 'the optional local model runtime is not enabled',
                'host': self.host,
                'port': self.port,
                'models': [],
            }
        try:
            inventory = model_inventory(self._transport.call('GET', '/api/tags'))
        except Exception as exc:  # noqa: BLE001 - any failure means the runtime is absent
            return {
                'status': 'unavailable',
                'available': False,
                'detail': f'the local model runtime did not answer: {type(exc).__name__}',
                'host': self.host,
                'port': self.port,
                'models': [],
            }
        return {
            'status': 'available',
            'available': True,
            'detail': 'the local model runtime answered on the loopback interface',
            'host': self.host,
            'port': self.port,
            'models': [name for name, row in inventory.items() if row is not None],
        }

    def list_models(self) -> list[str]:
        """The models eligible for local inference based on the inventory.

        Raises Refused when the runtime is disabled or absent.
        """
        if not self.enabled:
            raise Refused('the optional local model runtime is not enabled')
        return [name for name, row in self._inventory().items() if row is not None]

    def _inventory(self) -> dict[str, dict[str, Any] | None]:
        if not self.enabled:
            raise Refused('the optional local model runtime is not enabled')
        try:
            return model_inventory(self._transport.call('GET', '/api/tags'))
        except Exception as exc:  # noqa: BLE001
            raise Refused(f'the local model inventory could not be verified: {type(exc).__name__}') from exc

    # -------------------------------------------------------------------- models
    def ensure_model(self, model: str) -> dict[str, Any]:
        """Make sure an approved model is present.

        Refuses an unapproved model before the runtime is contacted, so an
        unapproved model can never be downloaded. Refuses to download anything at
        all unless the owner has allowed downloads explicitly.
        """
        if not self.enabled:
            raise Refused('the optional local model runtime is not enabled')
        name = str(model).strip()
        if not name:
            raise Refused('a model name is required')
        if name not in self.approved_models:
            raise Refused(f'model {name!r} is not on the owner approved list; nothing was downloaded')
        if cloud_model_name(name):
            raise Refused('cloud model tags cannot be used by the local adapter')
        inventory = self._inventory()
        if name in inventory:
            if inventory[name] is None:
                raise Refused('the selected model is remote-backed or ambiguous')
            return {'model': name, 'status': 'present', 'downloaded': False}
        if not self.allow_download:
            raise Refused(
                f'model {name!r} is approved but not present, and model downloads are not allowed by the owner'
            )
        self._transport.call('POST', '/api/pull', {'name': name, 'stream': False})
        return {'model': name, 'status': 'downloaded', 'downloaded': True}

    def generate(self, model: str, prompt: str, *, max_tokens: int = 512) -> dict[str, Any]:
        """Run one prompt on an approved, already present local model.

        The reply is untrusted data. It is redacted before it leaves the adapter
        and it is never interpreted as an instruction.
        """
        if not self.enabled:
            raise Refused('the optional local model runtime is not enabled')
        name = str(model).strip()
        if name not in self.approved_models:
            raise Refused(f'model {name!r} is not on the owner approved list')
        if len(prompt) > MAX_PROMPT_CHARS:
            raise Refused(f'the prompt exceeds {MAX_PROMPT_CHARS} characters')
        if name not in self.list_models():
            raise Refused(
                f'model {name!r} is not present in the local runtime and JARVIS never downloads it automatically'
            )
        payload = self._transport.call(
            'POST',
            '/api/generate',
            {'model': name, 'prompt': prompt, 'stream': False, 'options': {'num_predict': int(max_tokens)}},
        )
        text = str(payload.get('response', ''))[:MAX_RESPONSE_CHARS]
        return {
            'model': name,
            'provider_id': self.provider_id,
            'text': redact(text),
            'untrusted': True,
            'cost': 0.0,
            'transport': 'loopback',
        }

    # ------------------------------------------------------------------ reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest per-capability status of the optional local runtime."""
        status = self.status()
        return {
            'provider_id': self.provider_id,
            'status': status['status'],
            'available': status['available'],
            'detail': status['detail'],
            'loopback_only': True,
            'host': self.host,
            'port': self.port,
            'approved_models': sorted(self.approved_models),
            'downloads_allowed': self.allow_download,
            'models_present': status['models'],
            'network_requests': status['available'],
            'notes': [
                'The adapter is disabled unless the owner enables it.',
                'Only a loopback address may be used.',
                'Verify that cloud features are disabled on the running daemon before local inference.',
                'An unapproved model is never downloaded.',
            ],
        }


__all__ = [
    'DEFAULT_PORT',
    'DEFAULT_TIMEOUT',
    'LOOPBACK_HOSTS',
    'LoopbackHttpTransport',
    'OllamaAdapter',
    'OllamaTransport',
    'assert_loopback_host',
]
