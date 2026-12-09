"""One exact coding request, owned by the server until the owner sends it.

The main chat lets the owner name a **separate** coding provider and see the exact
text before anything leaves the machine. That preview used to live only in the
browser, so the server would send whatever text a caller handed it - the preview was
advice, not a gate.

This module makes the server the owner of the request:

* :meth:`CodingDraftGate.preview` records the provider, the exact destination and the
  exact sanitised text, and hands back a short-lived approval id. It makes no
  network call.
* :meth:`CodingDraftGate.send` consumes that approval **before** any transport
  attempt, and sends the text the server recorded - not a text the caller re-supplies.
  A used, expired or unknown approval is refused, so a draft cannot be replayed.

The text is sanitised before it is recorded, so a credential, an absolute path or a
private file name cannot reach a vendor even if the owner pasted one into the chat.
The provider is never substituted: the recorded provider is the only one that is
called, and the reply is a **draft** - nothing is applied, merged or written.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic

from ..core.errors import Refused
from ..dot.draft import sanitize_outbound

#: How long a recorded draft may wait for the owner's confirmation.
DRAFT_TTL_SECONDS = 120.0

#: The largest request the gate records.
MAX_DRAFT_CHARS = 20_000

#: The coding providers the main chat may name. The chat provider is not one of them.
CODING_PROVIDERS: tuple[str, ...] = ('minimax', 'openai', 'groq', 'nvidia')


def coding_destinations() -> dict[str, str]:
    """The exact destination each coding provider would be called at.

    The table is read from the provider probe, so the previewed destination and the
    endpoint the request actually uses cannot drift apart.
    """
    from .reply_probe import specs

    return {
        **{provider_id: url for _name, provider_id, _model, url in specs},
        'nvidia': 'https://integrate.api.nvidia.com/v1/chat/completions',
    }


@dataclass(frozen=True)
class CodingDraft:
    """A recorded coding request, ready for the owner to confirm."""

    approval_id: str
    provider_id: str
    destination: str
    text: str
    redactions: tuple[str, ...]
    expires_at: float
    owner_session: str | None = None


class CodingDraftGate[Reply]:
    """Keep one pending coding draft; consume the approval before any transport."""

    def __init__(
        self,
        *,
        send: Callable[[CodingDraft], Reply],
        ttl: float = DRAFT_TTL_SECONDS,
    ):
        self._send = send
        self._ttl = ttl
        self._lock = Lock()
        self._pending: CodingDraft | None = None

    def preview(self, *, provider_id: str, text: str, owner_session: str | None = None) -> CodingDraft:
        """Record the exact request. Nothing is sent, and no provider is called."""
        if provider_id not in CODING_PROVIDERS:
            raise Refused('Select a supported coding provider', code='coding_provider_unsupported')
        if not isinstance(text, str) or not text.strip():
            raise Refused('A coding request is required', code='coding_request_invalid')
        if len(text) > MAX_DRAFT_CHARS:
            raise Refused('The coding request is too long', code='coding_request_invalid')

        clean, redactions = sanitize_outbound(text)
        destinations = coding_destinations()
        destination = destinations.get(provider_id)
        if not destination:
            raise Refused('Select a supported coding provider', code='coding_provider_unsupported')

        draft = CodingDraft(
            approval_id=token_urlsafe(24),
            provider_id=provider_id,
            destination=destination,
            text=clean,
            redactions=tuple(redactions),
            expires_at=monotonic() + self._ttl,
            owner_session=owner_session,
        )
        with self._lock:
            self._pending = draft
        return draft

    def cancel(self, *, owner_session: str | None = None, provider_id: str | None = None) -> None:
        """Forget a draft matching the optional session and provider."""
        with self._lock:
            draft = self._pending
            if (draft is not None
                    and (owner_session is None or draft.owner_session == owner_session)
                    and (provider_id is None or draft.provider_id == provider_id)):
                self._pending = None

    def send(self, approval_id: str, *, owner_session: str | None = None, provider_id: str | None = None) -> Reply:
        """Send the recorded request once, and only with a matching fresh approval.

        The approval is consumed before the transport is attempted, so a request that
        fails or times out cannot be replayed.
        """
        with self._lock:
            draft = self._pending
            if (draft is None or monotonic() >= draft.expires_at
                    or draft.owner_session != owner_session
                    or (provider_id is not None and draft.provider_id != provider_id)
                    or not compare_digest(approval_id.encode(), draft.approval_id.encode())):
                raise Refused(
                    'A matching fresh coding approval is required', code='coding_approval_required'
                )
            self._pending = None
        return self._send(draft)
