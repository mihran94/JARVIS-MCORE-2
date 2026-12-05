"""Provider router.

Selection is explicit and recorded. There is deliberately no automatic fallback: sending
a task to a different provider than the owner selected would move data to a new
destination without authorisation.
"""

from __future__ import annotations

from ..core.errors import Refused
from .base import PlanRequest, PlanResult, ProviderAdapter


class ProviderRouter:
    def __init__(self, providers: dict[str, ProviderAdapter], *, selected: str):
        if selected not in providers:
            known = ', '.join(sorted(providers)) or 'none'
            raise Refused(f'Unknown provider {selected!r}; registered: {known}')
        self._providers = dict(providers)
        self._selected = selected

    @property
    def selected_id(self) -> str:
        return self._selected

    def selected(self) -> ProviderAdapter:
        return self._providers[self._selected]

    def adapters(self) -> dict[str, ProviderAdapter]:
        """Every registered provider adapter, keyed by its id."""
        return dict(self._providers)

    def plan(self, request: PlanRequest) -> PlanResult:
        return self.selected().plan(request)

    def describe(self) -> list[dict[str, object]]:
        out: list[dict[str, object]] = []
        for provider_id, adapter in sorted(self._providers.items()):
            capabilities = adapter.capabilities()
            health = adapter.health()
            out.append(
                {
                    'provider_id': provider_id,
                    'selected': provider_id == self._selected,
                    'title': capabilities.title,
                    'inference': capabilities.inference,
                    'network': capabilities.network,
                    'live_audio': capabilities.live_audio,
                    'streaming': capabilities.streaming,
                    'languages': list(capabilities.languages),
                    'healthy': health.healthy,
                    'detail': health.detail,
                }
            )
        return out
