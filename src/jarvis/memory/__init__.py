"""JARVIS memory subsystem (MEM-01, blueprint section 8).

Memory here is owner-controlled and reviewable. Short-lived session context, durable
preferences, episodic and task history and learned workflows all live in SQLite with
their provenance. Documents can be imported into a chunked knowledge base with local
lexical retrieval, but imported content is untrusted data: it is quarantined, it can
never become an instruction, and deleting a record removes its retrieval index.

The public surface is small on purpose: build a service, remember or ingest, retrieve,
review, export.
"""

from __future__ import annotations

from .models import (
    CapabilityStatus,
    MemoryCategory,
    MemoryItem,
    MemoryRole,
    MemorySource,
    MemoryStatus,
    Provenance,
    RetrievalHit,
    TrustLevel,
)
from .poisoning import is_instruction_like, safe_reference, scan_content
from .prompt import (
    MAX_CONTEXT_BYTES,
    PromptContext,
    PromptEntry,
    PromptSection,
    assert_context_safe,
    build_prompt_context,
)
from .retrieval import MemoryRetriever
from .service import MemoryService, build_memory_service
from .store import MemoryStore
from .text import chunk_text, tokenize
from .workflows import Workflow, WorkflowRegistry, WorkflowStatus


def capability_report() -> dict:
    """Honest status of the memory capability without an open database.

    The live report is the capability_report method of MemoryService, which also
    carries the real record counts.
    """
    return {
        'package': 'memory',
        'phase': 'phase4',
        'capabilities': {
            'short_term_memory': {'status': CapabilityStatus.AVAILABLE.value},
            'long_term_memory': {'status': CapabilityStatus.AVAILABLE.value},
            'personal_preferences': {'status': CapabilityStatus.AVAILABLE.value},
            'episodic_memory': {'status': CapabilityStatus.AVAILABLE.value},
            'task_memory': {'status': CapabilityStatus.AVAILABLE.value},
            'workflow_memory': {'status': CapabilityStatus.AVAILABLE.value},
            'document_knowledge_base': {'status': CapabilityStatus.AVAILABLE.value},
            'rag_retrieval': {'status': CapabilityStatus.AVAILABLE.value},
            'owner_review_and_correction': {'status': CapabilityStatus.AVAILABLE.value},
            'memory_deletion': {'status': CapabilityStatus.AVAILABLE.value},
            'memory_export': {'status': CapabilityStatus.AVAILABLE.value},
            'poisoning_protection': {'status': CapabilityStatus.AVAILABLE.value},
            'prompt_generation': {'status': CapabilityStatus.AVAILABLE.value},
            'workflow_learning': {'status': CapabilityStatus.PARTIAL.value},
        },
    }


__all__ = [
    'CapabilityStatus',
    'MAX_CONTEXT_BYTES',
    'MemoryCategory',
    'MemoryItem',
    'MemoryRetriever',
    'MemoryRole',
    'MemoryService',
    'MemorySource',
    'MemoryStatus',
    'MemoryStore',
    'Provenance',
    'PromptContext',
    'PromptEntry',
    'PromptSection',
    'RetrievalHit',
    'TrustLevel',
    'Workflow',
    'WorkflowRegistry',
    'WorkflowStatus',
    'assert_context_safe',
    'build_memory_service',
    'build_prompt_context',
    'capability_report',
    'chunk_text',
    'is_instruction_like',
    'safe_reference',
    'scan_content',
    'tokenize',
]
