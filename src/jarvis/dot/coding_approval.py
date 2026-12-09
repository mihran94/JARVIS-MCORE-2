"""Local, one-shot approval for an exact coding API request.

No live transport is registered here. An authenticated owner UI must call the
approval method; provider adapters must supply a verified upper cost bound.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic

from ..core.errors import Refused
from .draft import sanitize_outbound

CLAUDE_MESSAGES = 'https://api.anthropic.com/v1/messages'
REVIEW_APPS = frozenset({'chatgpt', 'claude', 'minimax'})


def open_review_app(app_id: str, *, open_installed_app: Callable[[str], bool]) -> bool:
    """Launch only the explicitly selected app; never pass a prompt or drive its UI."""
    if app_id not in REVIEW_APPS:
        raise Refused('Select a supported review app', code='coding_app_invalid')
    return open_installed_app(app_id)


@dataclass(frozen=True)
class CodingPreview:
    approval_id: str
    provider_id: str
    destination: str
    text: str
    redactions: tuple[str, ...]
    max_cost_cents: int


class ClaudeCodingApproval:
    """Keep one pending draft; consume approval before any transport attempt."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._pending: tuple[CodingPreview, float] | None = None

    def preview(self, text: str, *, max_cost_cents: int) -> CodingPreview:
        if not text.strip() or len(text) > 20_000 or type(max_cost_cents) is not int or max_cost_cents < 0:
            raise Refused('A bounded coding request and nonnegative budget are required', code='coding_request_invalid')
        clean, redactions = sanitize_outbound(text)
        preview = CodingPreview(token_urlsafe(24), 'claude', CLAUDE_MESSAGES, clean, tuple(redactions), max_cost_cents)
        with self._lock:
            self._pending = preview, monotonic() + 120
        return preview

    def cancel(self) -> None:
        with self._lock:
            self._pending = None

    def approve_and_send(
        self,
        approval_id: str,
        *,
        verified_cost_cents: int | None,
        send: Callable[[CodingPreview], str],
    ) -> str:
        with self._lock:
            pending = self._pending
            if pending is None or monotonic() >= pending[1] or not compare_digest(
                approval_id.encode(), pending[0].approval_id.encode()
            ):
                raise Refused('A matching fresh coding approval is required', code='coding_approval_required')
            preview = pending[0]
            self._pending = None
            if (
                type(verified_cost_cents) is not int
                or not 0 < verified_cost_cents <= preview.max_cost_cents
            ):
                raise Refused('A verified cost within the approved cap is required', code='coding_cost_blocked')
        return send(preview)
