"""Credential access for the voice providers.

An adapter never holds a secret. It asks a credential store whether a credential
exists for its provider id, and the store hands the value over only to the caller that
needs it. Nothing in this package logs, echoes, embeds or hashes a credential into a
record, an error message or an audit entry.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from ..core.errors import ValidationFailed

#: Environment variable that holds each provider's credential. The names are constants;
#: the values never appear in this repository.
CREDENTIAL_ENV_VARS: dict[str, str] = {
    'gemini_live': 'GEMINI_API_KEY',
    'openai': 'OPENAI_API_KEY',
    'minimax': 'MINIMAX_API_KEY',
    'groq': 'GROQ_API_KEY',
}

DEFAULT_SCOPE = 'voice'


@runtime_checkable
class CredentialStore(Protocol):
    """Where an adapter looks for its credential."""

    def get(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> str | None:
        """The credential for `provider_id`/`scope`, or `None` when there is none."""
        ...

    def has(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> bool:
        """True when a non-empty credential exists. Never reveals the value."""
        ...


class InMemoryCredentialStore:
    """A credential store backed by a mapping. Used by tests and local runs."""

    def __init__(self, credentials: Mapping[str, str] | None = None, *, scope: str = DEFAULT_SCOPE):
        self.scope = scope
        self._values: dict[tuple[str, str], str] = {}
        for provider_id, value in (credentials or {}).items():
            self.set(provider_id, value, scope=scope)

    def set(self, provider_id: str, value: str, *, scope: str = DEFAULT_SCOPE) -> None:
        """Store a credential. Refuses an empty value rather than storing a blank."""
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValidationFailed('A credential needs a provider id')
        if not isinstance(value, str) or not value.strip():
            raise ValidationFailed('A credential must be a non-empty string')
        self._values[(provider_id, scope)] = value

    def get(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> str | None:
        return self._values.get((provider_id, scope))

    def has(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> bool:
        value = self._values.get((provider_id, scope))
        return bool(value and value.strip())

    def provider_ids(self, scope: str = DEFAULT_SCOPE) -> tuple[str, ...]:
        return tuple(sorted(pid for pid, sc in self._values if sc == scope))


class EnvironmentCredentialStore:
    """Reads a credential from the process environment.

    The variable name is a constant; the value is read at call time and never cached.
    A missing variable is simply an absent credential, which the adapter reports as
    `not_authorised`.
    """

    def __init__(self, env: Mapping[str, str] | None = None, *, scope: str = DEFAULT_SCOPE):
        self.scope = scope
        self._env = os.environ if env is None else env

    def get(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> str | None:
        if scope != self.scope:
            return None
        name = CREDENTIAL_ENV_VARS.get(provider_id)
        if name is None:
            return None
        value = self._env.get(name)
        return value if value and value.strip() else None

    def has(self, provider_id: str, scope: str = DEFAULT_SCOPE) -> bool:
        return self.get(provider_id, scope) is not None
