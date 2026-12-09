"""Build the sanitised summary the owner pastes into the private chat.

The text is assembled from two sources only: the owner's own goal, and the recorded
mission status that :func:`jarvis.missions.handoff.mission_report` already returns. That
report deliberately omits the mission goal, checkpoint titles, details, notes, output,
prompts and paths, so nothing private reaches the chat by accident.

On top of that, credential shapes, absolute paths and private file names are removed
from whatever the owner wrote, and every removal is reported so the owner can see what
was taken out before they paste anything.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping

from ..core.redaction import MASK, SENSITIVE_VALUE
from .models import DotDestination, DotDraft

#: Absolute paths are removed: a file location is private to this machine.
_ABSOLUTE_PATH = re.compile(
    r'(?:[A-Za-z]:\\(?:[^\\\s"\'<>|]+\\)*[^\\\s"\'<>|]*'
    r'|/home/[^/\s"\'<>|]+(?:/[^\s"\'<>|]*)*'
    r'|/Users/[^/\s"\'<>|]+(?:/[^\s"\'<>|]*)*)'
)

#: File names that must never be named in an outbound summary.
_PRIVATE_FILE = re.compile(
    r'(?i)\b(?:\.env(?:\.[a-z]+)?|credentials\.json|providers\.json|gemini-free-tier\.json'
    r'|id_rsa|[^\s"\'<>|]*\.(?:pem|key|pfx|p12))\b'
)

# Chat addresses are for local destination review, not the outbound prompt.
_PRIVATE_CHAT_URL = re.compile(
    r'''(?i)https://(?:chatgpt\.com|chat\.openai\.com)(?::443)?/c/[A-Z0-9_-]+[^\s<>"'\])]*'''
)

REDACTED_PATH = '[path removed]'
REDACTED_FILE = '[file removed]'

#: What the recorded report deliberately leaves out of the summary.
EXCLUDED_FIELDS: tuple[str, ...] = (
    'mission goal',
    'checkpoint titles',
    'checkpoint details',
    'checkpoint notes',
    'checkpoint output',
    'prompts',
    'file paths',
)


def sanitize_outbound(text: str) -> tuple[str, list[str]]:
    """Remove credential shapes, absolute paths and private file names.

    Returns the cleaned text and the labels of what was removed.
    """
    if not isinstance(text, str):
        return '', []
    redactions: list[str] = []

    cleaned = SENSITIVE_VALUE.sub(MASK, text)
    if cleaned != text:
        redactions.append('credential_shape')

    cleaned, count = _ABSOLUTE_PATH.subn(REDACTED_PATH, cleaned)
    if count:
        redactions.append('absolute_path')

    cleaned, count = _PRIVATE_FILE.subn(REDACTED_FILE, cleaned)
    if count:
        redactions.append('private_file_name')

    return cleaned, sorted(set(redactions))


def build_draft(
    *,
    handoff_id: str,
    goal: str,
    report: Mapping[str, object],
    destination: DotDestination,
) -> DotDraft:
    """Assemble the exact text for the owner to review and paste.

    Nothing is sent. ``sent`` and ``dispatched`` stay false, so the record cannot be
    mistaken for a delivery.
    """
    body, count = _PRIVATE_CHAT_URL.subn('[private chat link removed]', goal if isinstance(goal, str) else '')
    body, redactions = sanitize_outbound(body)
    if count:
        redactions = sorted([*redactions, 'private_chat_link'])

    lines = [
        'JARVIS M-CORE 2.0 - owner-mediated handoff (draft; not sent)',
        '',
        f'Goal (owner-authored): {body}',
        '',
        'Recorded status (recorded_only; not an independent verification):',
        (
            f'- mission {report.get("mission_id")}, plan v{report.get("plan_version")}, '
            f'status {report.get("mission_status")}, execution {report.get("execution_mode")}'
        ),
    ]
    for checkpoint in report.get('checkpoints', []):  # type: ignore[union-attr]
        lines.append(
            f'- step {checkpoint.get("step")}: {checkpoint.get("recorded_status")} '
            f'(recorded evidence: {checkpoint.get("recorded_evidence_count")})'
        )
    lines += [
        '',
        'Nothing was sent. JARVIS did not read this conversation.',
    ]

    text = '\n'.join(lines)
    return DotDraft(
        handoff_id=handoff_id,
        destination=destination,
        text=text,
        summary_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),
        redactions=redactions,
        excluded=list(EXCLUDED_FIELDS),
    )
