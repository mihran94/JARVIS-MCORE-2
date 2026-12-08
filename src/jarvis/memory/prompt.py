"""Bounded, redacted prompt context built from memory.

The builder is deliberately dull: it selects the least context that could answer the
question, redacts it, and stops at a hard byte ceiling. It never emits an untrusted
record outside the reference section and never emits instruction-shaped text that came
from a document, a tool output or a web page.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.errors import ValidationFailed
from ..core.redaction import redact_text
from .models import MemoryCategory, MemoryRole, MemoryStatus, TrustLevel
from .poisoning import safe_reference, scan_content

#: Hard ceiling for the assembled context. The result never exceeds this.
MAX_CONTEXT_BYTES = 4096

#: Maximum number of records taken from one section.
MAX_ITEMS_PER_SECTION = 8

#: Maximum number of owner directives carried into every context.
MAX_OWNER_DIRECTIVES = 6

OWNER_SECTION = 'owner_context'
REFERENCE_SECTION = 'reference_material'
KNOWLEDGE_SECTION = 'recalled_facts'


@dataclass(frozen=True)
class PromptEntry:
    """One memory record inside a context section."""

    memory_id: str
    text: str
    trust: str
    reference: str | None = None


@dataclass(frozen=True)
class PromptSection:
    """One labelled part of the assembled context."""

    name: str
    trust: str
    entries: tuple[PromptEntry, ...] = ()


@dataclass(frozen=True)
class PromptContext:
    """The assembled context, with the evidence needed to audit it."""

    text: str
    sections: tuple[PromptSection, ...] = ()
    byte_size: int = 0
    truncated: bool = False
    included_memory_ids: tuple[str, ...] = ()
    excluded_memory_ids: tuple[str, ...] = ()

    def section(self, name: str) -> PromptSection | None:
        for section in self.sections:
            if section.name == name:
                return section
        return None


def _render(section: PromptSection) -> list[str]:
    if not section.entries:
        return []
    lines = [f'## {section.name}']
    for entry in section.entries:
        lines.append(f'- {entry.text}')
    lines.append('')
    return lines


def _truncate_bytes(text: str, max_bytes: int) -> str:
    encoded = text.encode('utf-8')
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode('utf-8', 'ignore')


def assert_context_safe(context: PromptContext) -> None:
    """Raise when the context would leak untrusted or instruction-shaped content.

    Two invariants are checked: no untrusted record appears in a trusted section, and
    no instruction-shaped text appears in the untrusted reference section.
    """
    for section in context.sections:
        for entry in section.entries:
            if section.name == REFERENCE_SECTION:
                if entry.trust != TrustLevel.UNTRUSTED.value:
                    raise ValidationFailed(
                        'A trusted record must not be placed in the untrusted reference section',
                        code='prompt_context_trust_mismatch',
                    )
                if scan_content(entry.text):
                    raise ValidationFailed(
                        'Instruction-shaped content leaked into the prompt context',
                        code='prompt_context_injection_leak',
                    )
            elif entry.trust != TrustLevel.TRUSTED.value:
                raise ValidationFailed(
                    'Untrusted memory leaked into a trusted context section',
                    code='prompt_context_untrusted_leak',
                )


def build_prompt_context(
    store,
    retriever,
    query: str = '',
    *,
    max_bytes: int = MAX_CONTEXT_BYTES,
    include_untrusted: bool = False,
    now: float | None = None,
) -> PromptContext:
    """Assemble a bounded context for a query.

    include_untrusted adds owner-reviewed untrusted records to the reference section.
    Quarantined records are never included: they have not been reviewed yet.
    """
    if max_bytes <= 0:
        raise ValidationFailed('The context ceiling must be positive', code='invalid_context_ceiling')

    hits = retriever.search(
        query,
        limit=MAX_ITEMS_PER_SECTION * 3,
        include_untrusted=include_untrusted,
        statuses=(MemoryStatus.ACTIVE,),
        now=now,
    )
    items = store.get_many({hit.memory_id for hit in hits})

    owner_entries: list[PromptEntry] = []
    knowledge_entries: list[PromptEntry] = []
    reference_entries: list[PromptEntry] = []
    seen: set[str] = set()

    # The owner's own directives are relevant to every request, so they are carried
    # first and are not dependent on the query wording.
    for item in store.list_items(
        role=MemoryRole.INSTRUCTION,
        status=MemoryStatus.ACTIVE,
        trust=TrustLevel.TRUSTED,
        limit=MAX_OWNER_DIRECTIVES,
    ):
        if item.category is MemoryCategory.PRIVATE_NOTE:
            continue
        owner_entries.append(
            PromptEntry(
                item.memory_id,
                redact_text(item.content),
                TrustLevel.TRUSTED.value,
                item.provenance.reference,
            )
        )
        seen.add(item.memory_id)

    for hit in hits:
        if hit.memory_id in seen:
            continue
        item = items.get(hit.memory_id)
        if item is None:
            continue
        seen.add(hit.memory_id)
        if item.trust is TrustLevel.TRUSTED:
            text = redact_text(item.content)
            if item.role is MemoryRole.INSTRUCTION:
                owner_entries.append(
                    PromptEntry(item.memory_id, text, TrustLevel.TRUSTED.value, item.provenance.reference)
                )
            else:
                knowledge_entries.append(
                    PromptEntry(item.memory_id, text, TrustLevel.TRUSTED.value, item.provenance.reference)
                )
        elif include_untrusted:
            reference_entries.append(
                PromptEntry(
                    item.memory_id,
                    safe_reference(item.content),
                    TrustLevel.UNTRUSTED.value,
                    item.provenance.reference,
                )
            )

    sections: list[PromptSection] = []
    included: list[str] = []
    excluded: list[str] = []
    used = 0
    for name, trust, entries in (
        (OWNER_SECTION, TrustLevel.TRUSTED.value, owner_entries),
        (KNOWLEDGE_SECTION, TrustLevel.TRUSTED.value, knowledge_entries),
        (REFERENCE_SECTION, TrustLevel.UNTRUSTED.value, reference_entries),
    ):
        kept: list[PromptEntry] = []
        for entry in entries:
            cost = len(entry.text.encode('utf-8')) + 4
            if len(kept) >= MAX_ITEMS_PER_SECTION or used + cost > max_bytes:
                excluded.append(entry.memory_id)
                continue
            kept.append(entry)
            used += cost
            included.append(entry.memory_id)
        if kept:
            sections.append(PromptSection(name=name, trust=trust, entries=tuple(kept)))

    lines: list[str] = []
    for section in sections:
        lines.extend(_render(section))
    text = '\n'.join(lines).strip()
    truncated = False
    if len(text.encode('utf-8')) > max_bytes:
        text = _truncate_bytes(text, max_bytes)
        truncated = True

    context = PromptContext(
        text=text,
        sections=tuple(sections),
        byte_size=len(text.encode('utf-8')),
        truncated=truncated,
        included_memory_ids=tuple(included),
        excluded_memory_ids=tuple(excluded),
    )
    assert_context_safe(context)
    return context


__all__ = [
    'KNOWLEDGE_SECTION',
    'MAX_CONTEXT_BYTES',
    'MAX_ITEMS_PER_SECTION',
    'OWNER_SECTION',
    'PromptContext',
    'PromptEntry',
    'PromptSection',
    'REFERENCE_SECTION',
    'assert_context_safe',
    'build_prompt_context',
]
