"""News integration.

Disabled by default. The integration lists headlines with their publication time and
source, so the briefing can show how fresh they are. When the source is not
configured the briefing names the section as not configured instead of showing
nothing at all.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, ValidationError

from .base import IntegrationResult, IntegrationStatus, ProviderIntegration


class NewsItem(BaseModel):
    """One headline."""

    model_config = ConfigDict(extra='forbid')

    headline: str
    source: str
    published_at: float | None = None
    url: str | None = None
    summary: str | None = None


class NewsClient(ProviderIntegration):
    """Headlines from a configured news source."""

    name = 'news'
    scopes = ()

    def headlines(self, *, limit: int = 10) -> IntegrationResult:
        """The latest headlines."""
        capability = self.capability()
        if capability.status is not IntegrationStatus.AVAILABLE:
            return self.refusal()
        raw = self.transport.list_headlines(limit=limit)
        items: list[NewsItem] = []
        for entry in raw:
            try:
                items.append(NewsItem.model_validate(entry))
            except ValidationError:
                continue
        return IntegrationResult(status=IntegrationStatus.AVAILABLE, data=items)


__all__ = ['NewsClient', 'NewsItem']
