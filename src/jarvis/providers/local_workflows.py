"""Desktop default when the owner has not explicitly chosen an inference provider."""

from ..core.clock import now
from .base import PlanRequest, PlanResult, ProviderCapabilities, ProviderHealth

LOCAL_WORKFLOWS = 'local-workflows'


class LocalWorkflowProvider:
    """Refuse unspecialised requests instead of using a demo or silently sending data.

    The orchestrator routes registered local workflows before consulting this adapter.
    """

    provider_id = LOCAL_WORKFLOWS

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id=self.provider_id, title='Local workflows (no model)', streaming=False,
            structured_actions=False, live_audio=False, network=False, languages=(), inference=False,
        )

    def health(self) -> ProviderHealth:
        return ProviderHealth(self.provider_id, True, 'Local workflows only. No inference provider selected.', now())

    def plan(self, request: PlanRequest) -> PlanResult:
        return PlanResult(
            self.provider_id, False, 'planner_not_configured',
            reason='No task model selected. Try /snapshot for an approved local workflow, '
                   'or explicitly choose an installed Ollama model for general planning.',
        )
