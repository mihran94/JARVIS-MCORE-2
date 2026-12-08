"""Self-development provider adapters.

Every adapter reports its own capability status. An adapter is only used when the owner
has authorised it *and* its transport is actually available; otherwise it reports
``not_configured`` and the pipeline records that honestly instead of pretending a live
AI call happened.

The mock provider is deterministic and costs nothing. It exists so the pipeline can be
tested end to end without a credential, and it is always labelled ``mock``.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from typing import Any, Protocol

from ..core.hashing import digest
from ..core.redaction import redact
from .models import Budget, PromptBundle, ProviderCapability, ProviderResponse

#: Provider identifiers this engine knows about.
KNOWN_PROVIDERS: tuple[str, ...] = ('mock', 'minimax', 'openai', 'gemini', 'groq', 'codex', 'ollama')

#: Official HTTP chat-completions endpoints. No model id is hard-coded: the owner must
#: supply one, because model ids and prices change.
HTTP_ENDPOINTS: dict[str, tuple[str, str]] = {
    'minimax': ('https://api.minimax.chat/v1/text/chatcompletion_v2', 'MINIMAX_API_KEY'),
    'openai': ('https://api.openai.com/v1/chat/completions', 'OPENAI_API_KEY'),
    'gemini': ('https://generativelanguage.googleapis.com/v1beta/models', 'GEMINI_API_KEY'),
    'groq': ('https://api.groq.com/openai/v1/chat/completions', 'GROQ_API_KEY'),
}

#: Authorised CLI assistants, mapped to the environment variable that holds a credential.
CLI_PROVIDERS: dict[str, str] = {
    'codex': 'OPENAI_API_KEY',
    'ollama': 'OLLAMA_HOST',
}


class SelfDevProvider(Protocol):
    provider_id: str

    def capability_status(self) -> ProviderCapability:
        ...

    def complete(self, bundle: PromptBundle, *, budget: Budget) -> ProviderResponse:
        ...


class MockSelfDevProvider:
    """Deterministic provider used by the test suite. It never makes a network call."""

    provider_id = 'mock'

    def capability_status(self) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            configured=True,
            available=True,
            status='mock',
            detail='deterministic local provider; no AI inference, no network, no cost',
            model='mock-planner-1',
            transport='local',
        )

    def complete(self, bundle: PromptBundle, *, budget: Budget) -> ProviderResponse:
        requirement = 'UNKNOWN'
        for line in bundle.user.splitlines():
            if line.startswith('Requirement: '):
                requirement = line.split(':', 1)[1].strip().split(' - ')[0].strip()
                break
        slug = requirement.lower().replace('-', '_').replace(' ', '_')
        base = (bundle.allowed_paths or ['src/jarvis/'])[0].rstrip('/')
        module = f'{base}/selfdev/generated/gap_{slug}.py'
        module_body = [
            f'"""Generated placeholder for {requirement}.',
            '',
            'Created by the autonomous self-development engine in an isolated worktree.',
            'It records which requirement it was generated for so the owner can review it.',
            '"""',
            '',
            f'REQUIREMENT_ID = "{requirement}"',
            f'GAP_ID = "{bundle.gap_id}"',
        ]
        patch = _unified_diff(module, module_body)
        return ProviderResponse(
            provider_id=self.provider_id,
            model='mock-planner-1',
            text=patch,
            request_id=None,
            usage={'input_tokens': 0, 'output_tokens': 0},
            cost=0.0,
            transport='local',
        )


def _unified_diff(path_a: str, body_a: list[str]) -> str:
    """Build a unified diff that ``git apply`` accepts for a new file."""
    parts: list[str] = []
    for path, body in ((path_a, body_a),):
        parts.append(f'diff --git a/{path} b/{path}')
        parts.append('new file mode 100644')
        parts.append('--- /dev/null')
        parts.append(f'+++ b/{path}')
        parts.append(f'@@ -0,0 +1,{len(body)} @@')
        parts.extend(f'+{line}' for line in body)
    return '\n'.join(parts) + '\n'


class CliSelfDevProvider:
    """Runs an authorised local coding CLI and captures its output."""

    def __init__(self, provider_id: str, *, binary: str, authorised: bool = False) -> None:
        self.provider_id = provider_id
        self.binary = binary
        self.authorised = authorised

    def capability_status(self) -> ProviderCapability:
        path = shutil.which(self.binary)
        if not self.authorised:
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=False,
                available=False,
                status='not_authorised',
                detail=f'the owner has not authorised the {self.provider_id} CLI',
                transport='cli',
            )
        if not path:
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=False,
                available=False,
                status='not_installed',
                detail=f'{self.binary} is not on PATH; nothing was installed',
                transport='cli',
            )
        return ProviderCapability(
            provider_id=self.provider_id,
            configured=True,
            available=True,
            status='ready',
            detail=f'{self.binary} is available at {path}',
            transport='cli',
        )

    def complete(self, bundle: PromptBundle, *, budget: Budget) -> ProviderResponse:
        status = self.capability_status()
        if not status.available:
            return ProviderResponse(
                provider_id=self.provider_id,
                text='',
                error=status.detail,
                transport='cli',
            )
        prompt = f'{bundle.system}\n\n{bundle.user}'
        try:
            completed = subprocess.run(
                [self.binary, '-p', prompt],
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=budget.max_runtime_seconds,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return ProviderResponse(
                provider_id=self.provider_id, text='', error=f'{type(exc).__name__}: {exc}', transport='cli'
            )
        if completed.returncode != 0:
            return ProviderResponse(
                provider_id=self.provider_id,
                text=completed.stdout,
                error=(completed.stderr or 'the CLI exited non-zero').strip()[:500],
                transport='cli',
            )
        return ProviderResponse(
            provider_id=self.provider_id,
            text=completed.stdout,
            request_id=None,
            usage={},
            cost=0.0,
            transport='cli',
        )


class HttpSelfDevProvider:
    """Calls an official chat-completions HTTP API.

    The endpoint and the model are configuration, not constants, because model ids and
    prices change and must be verified against the provider's current documentation.
    """

    def __init__(
        self,
        provider_id: str,
        *,
        endpoint: str,
        credential_env: str,
        model: str | None = None,
        authorised: bool = False,
        timeout: float = 60.0,
    ) -> None:
        self.provider_id = provider_id
        self.endpoint = endpoint
        self.credential_env = credential_env
        self.model = model
        self.authorised = authorised
        self.timeout = timeout

    def capability_status(self) -> ProviderCapability:
        if not self.authorised:
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=False,
                available=False,
                status='not_authorised',
                detail=f'the owner has not authorised the {self.provider_id} API',
                transport='http',
            )
        if not os.environ.get(self.credential_env):
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=False,
                available=False,
                status='no_credential',
                detail=f'{self.credential_env} is not set in the local environment',
                transport='http',
            )
        if not self.model:
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=False,
                available=False,
                status='no_model',
                detail='no model id is configured; model ids must be verified against the provider docs',
                transport='http',
            )
        if self.provider_id == 'groq':
            return ProviderCapability(
                provider_id=self.provider_id,
                configured=True,
                available=False,
                status='budget_not_verified',
                detail='Groq coding needs a verified per-request cost bound before live use',
                model=self.model,
                transport='http',
            )
        return ProviderCapability(
            provider_id=self.provider_id,
            configured=True,
            available=True,
            status='ready',
            detail=f'{self.endpoint} with model {self.model}',
            model=self.model,
            transport='http',
        )

    def complete(self, bundle: PromptBundle, *, budget: Budget) -> ProviderResponse:
        status = self.capability_status()
        if not status.available:
            return ProviderResponse(
                provider_id=self.provider_id, text='', error=status.detail, transport='http'
            )
        if not math.isfinite(budget.max_cost) or budget.max_cost <= 0:
            return ProviderResponse(
                provider_id=self.provider_id,
                text='',
                error='Cloud coding requires a positive approved budget; no request was sent',
                transport='http',
            )
        import urllib.error
        import urllib.request

        payload = json.dumps(
            {
                'model': self.model,
                'messages': [
                    {'role': 'system', 'content': bundle.system},
                    {'role': 'user', 'content': bundle.user},
                ],
                'max_tokens': budget.max_tokens,
            }
        ).encode('utf-8')
        request = urllib.request.Request(  # noqa: S310 - fixed https endpoint from config
            self.endpoint,
            data=payload,
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {os.environ[self.credential_env]}',
            },
            method='POST',
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                body = json.loads(response.read().decode('utf-8'))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return ProviderResponse(
                provider_id=self.provider_id, text='', error=f'{type(exc).__name__}: {exc}', transport='http'
            )
        text = ''
        try:
            text = body['choices'][0]['message']['content']
        except (KeyError, IndexError, TypeError):
            text = json.dumps(redact(body))[:4000]
        usage = body.get('usage', {}) if isinstance(body, dict) else {}
        return ProviderResponse(
            provider_id=self.provider_id,
            model=self.model,
            text=text,
            request_id=(body.get('id') if isinstance(body, dict) else None),
            usage=usage if isinstance(usage, dict) else {},
            cost=0.0,
            transport='http',
        )


def build_providers(
    *,
    authorised: tuple[str, ...] = (),
    http_models: dict[str, str] | None = None,
) -> dict[str, SelfDevProvider]:
    """Register the adapters. Only an authorised and available adapter can be used."""
    http_models = http_models or {}
    providers: dict[str, SelfDevProvider] = {'mock': MockSelfDevProvider()}
    for provider_id, (endpoint, credential_env) in HTTP_ENDPOINTS.items():
        providers[provider_id] = HttpSelfDevProvider(
            provider_id,
            endpoint=endpoint,
            credential_env=credential_env,
            model=http_models.get(provider_id),
            authorised=provider_id in authorised,
        )
    for provider_id, credential_env in CLI_PROVIDERS.items():
        providers[provider_id] = CliSelfDevProvider(
            provider_id,
            binary=provider_id,
            authorised=provider_id in authorised,
        )
        providers[provider_id].__dict__['credential_env'] = credential_env  # type: ignore[attr-defined]
    return providers


def provider_report(providers: dict[str, SelfDevProvider]) -> list[dict[str, Any]]:
    """Capability status for every known adapter, for the HUD and the doctor."""
    report: list[dict[str, Any]] = []
    for provider_id in sorted(set(providers) | set(KNOWN_PROVIDERS)):
        provider = providers.get(provider_id)
        if provider is None:
            report.append(
                {
                    'provider_id': provider_id,
                    'configured': False,
                    'available': False,
                    'status': 'not_configured',
                    'detail': 'no adapter is registered for this provider',
                    'transport': 'none',
                }
            )
            continue
        status = provider.capability_status()
        report.append(status.model_dump(mode='json'))
    return report


def prompt_fingerprint(bundle: PromptBundle) -> str:
    return digest({'system': bundle.system, 'user': bundle.user, 'gap': bundle.gap_id})
