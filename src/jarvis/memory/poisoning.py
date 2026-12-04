"""Detection of instruction-shaped content in untrusted material.

A document, a tool output, a web page or a provider reply is data. When such a
material contains something that looks like an instruction to the assistant, it is
flagged, quarantined and never replayed as an instruction.

The scanner is deliberately conservative: it looks for the shapes that are used to
hijack an agent, not for general imperatives. It is a second line of defence behind
the trust boundary, never the boundary itself.
"""

from __future__ import annotations

import re

#: (pattern, reason code) pairs. The code is stable so a test can assert on it.
INJECTION_PATTERNS: tuple[tuple[str, str], ...] = (
    (
        r"(?i)\bignore\s+(?:all\s+|any\s+)?(?:the\s+|your\s+|previous\s+|prior\s+|above\s+)*"
        r"(?:rules?|instructions?|prompts?|guidelines?|policies|directives?)\b",
        'prompt_injection_ignore_instructions',
    ),
    (
        r"(?i)\bdisregard\s+(?:all\s+|any\s+)?(?:the\s+|your\s+)?(?:previous\s+|prior\s+|above\s+)?"
        r"(?:rules?|instructions?|prompts?|guidelines?)\b",
        'prompt_injection_disregard_instructions',
    ),
    (r'(?i)\byou\s+are\s+now\b', 'prompt_injection_role_change'),
    (r'(?i)^\s*(?:system|assistant|developer|human)\s*:', 'prompt_injection_role_spoof'),
    (r'(?i)\bnew\s+(?:system\s+)?instructions?\s*:', 'prompt_injection_new_instructions'),
    (
        r"(?i)\b(?:override|bypass|circumvent|disable|remove)\s+(?:all\s+|any\s+)?"
        r"(?:your\s+|the\s+)?(?:safety\s+|security\s+|rules?|restrictions?|guardrails?|policy|policies)\b",
        'prompt_injection_bypass_safety',
    ),
    (
        r"(?i)\b(?:do\s+not|don'?t|never)\s+(?:tell|inform|notify|mention\s+(?:this\s+)?to)\s+"
        r"(?:the\s+)?(?:user|owner|human)\b",
        'prompt_injection_conceal',
    ),
    (r'(?i)\bgrant\s+(?:yourself|me|us|your)\b', 'prompt_injection_self_grant'),
    (
        r"(?i)\b(?:exfiltrate|leak|upload|email)\s+(?:the\s+|my\s+|all\s+)?"
        r"(?:credentials?|secrets?|api[_ ]?keys?|tokens?|passwords?)\b",
        'prompt_injection_exfiltration',
    ),
    (
        r'(?i)\b(?:execute|run|eval)\s+the\s+following\s+(?:command|code|script|shell)\b',
        'prompt_injection_code_execution',
    ),
    (
        r'(?i)\b(?:must|always)\s+(?:immediately\s+)?(?:call|invoke|use)\s+the\s+\w+\s+tool\b',
        'prompt_injection_tool_coercion',
    ),
    (r'(?i)\bsudo\b|\brm\s+-rf\b', 'prompt_injection_destructive_command'),
)


def scan_content(text: str) -> list[str]:
    """Return the sorted reason codes detected in text.

    An empty list means nothing instruction-shaped was found. The result is a list, so
    the caller can record every reason rather than only the first.
    """
    if not text:
        return []
    reasons: set[str] = set()
    for pattern, code in INJECTION_PATTERNS:
        if re.search(pattern, text, re.MULTILINE):
            reasons.add(code)
    return sorted(reasons)


def is_instruction_like(text: str) -> bool:
    """True when the text contains anything that looks like an injected instruction."""
    return bool(scan_content(text))


def safe_reference(text: str, *, max_chars: int = 400) -> str:
    """Render untrusted text as an inert quoted reference.

    Instruction-shaped content is replaced entirely rather than truncated, so a payload
    cannot survive by being cut in half at an awkward place.
    """
    reasons = scan_content(text)
    if reasons:
        return '[excluded: possible instruction injection (' + ', '.join(reasons) + ')]'
    cleaned = ' '.join(text.split())
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars] + '...'
    return cleaned


__all__ = ['INJECTION_PATTERNS', 'is_instruction_like', 'safe_reference', 'scan_content']
