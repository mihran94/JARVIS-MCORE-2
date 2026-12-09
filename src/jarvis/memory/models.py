"""Typed records for JARVIS memory (MEM-01, blueprint section 8).

Memory is split by lifetime and by *trust*. The split that matters for safety is the
second one: owner-approved knowledge may be treated as context, while anything that
came from a document, a tool output, a web page or a provider reply is untrusted data
and can never become an instruction.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CapabilityStatus(StrEnum):
    """Honest per-capability status vocabulary used by the HUD and the API.

    A capability that was never exercised is never reported as available.
    """

    AVAILABLE = 'available'
    PARTIAL = 'partial'
    DISABLED = 'disabled'
    NOT_AUTHORISED = 'not_authorised'
    NOT_CONFIGURED = 'not_configured'
    NOT_TESTED = 'not_tested'
    UNAVAILABLE = 'unavailable'


class MemoryCategory(StrEnum):
    """Lifetime and purpose of a memory item."""

    SHORT_TERM = 'short_term'
    LONG_TERM = 'long_term'
    PREFERENCE = 'preference'
    EPISODIC = 'episodic'
    TASK = 'task'
    WORKFLOW = 'workflow'
    PRIVATE_NOTE = 'private_note'


class MemorySource(StrEnum):
    """Where a memory item came from. Only OWNER is trusted."""

    OWNER = 'owner'
    DOCUMENT = 'document'
    TOOL_OUTPUT = 'tool_output'
    WEB = 'web'
    PROVIDER_REPLY = 'provider_reply'


class TrustLevel(StrEnum):
    """Trust is a property of the origin, not of the text itself."""

    TRUSTED = 'trusted'
    UNTRUSTED = 'untrusted'


class MemoryStatus(StrEnum):
    """Review state of a memory item."""

    ACTIVE = 'active'
    QUARANTINE = 'quarantine'
    REJECTED = 'rejected'
    DELETED = 'deleted'


class MemoryRole(StrEnum):
    """How an item may be used.

    INSTRUCTION is only reachable for owner-authored, consented content. Untrusted
    content is always FACT and is rendered as quoted data.
    """

    FACT = 'fact'
    INSTRUCTION = 'instruction'


class Provenance(BaseModel):
    """Where a memory item came from. Recorded for every untrusted item."""

    model_config = ConfigDict(extra='forbid')

    origin: str
    reference: str | None = None
    retrieved_at: float | None = None
    checksum: str | None = None
    tool_id: str | None = None
    url: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class MemoryItem(BaseModel):
    """One stored memory record."""

    model_config = ConfigDict(extra='forbid')

    memory_id: str
    owner_id: str
    category: MemoryCategory
    role: MemoryRole
    status: MemoryStatus
    trust: TrustLevel
    source: MemorySource
    content: str
    key: str | None = None
    provenance: Provenance
    confidence: float = 1.0
    consent: bool = True
    tags: tuple[str, ...] = ()
    injection_flags: tuple[str, ...] = ()
    created_at: float
    updated_at: float
    expires_at: float | None = None
    version: int = 1

    @property
    def is_instruction(self) -> bool:
        return self.role is MemoryRole.INSTRUCTION

    @property
    def is_trusted(self) -> bool:
        return self.trust is TrustLevel.TRUSTED


class RetrievalHit(BaseModel):
    """One scored chunk returned by the local retrieval index."""

    model_config = ConfigDict(extra='forbid')

    chunk_id: str
    memory_id: str
    score: float
    text: str
    matched_terms: tuple[str, ...] = ()
    category: MemoryCategory | None = None
    source: MemorySource | None = None
    trust: TrustLevel | None = None
    reference: str | None = None


__all__ = [
    'CapabilityStatus',
    'MemoryCategory',
    'MemoryItem',
    'MemoryRole',
    'MemorySource',
    'MemoryStatus',
    'Provenance',
    'RetrievalHit',
    'TrustLevel',
]
