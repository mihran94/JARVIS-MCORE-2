"""The mail transport: drafts only.

This module creates a draft in the owner's mailbox and reads the drafts that are
there. It has no other operation, and the scope it needs is the compose scope, which
stops at the draft.

The proof is a test that reads this source and shows that no transmission operation
exists in it: no method, no endpoint, no scope.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from ...core.clock import now as clock_now
from ._parsing import parse_millis
from .api import GoogleApiClient

#: The largest number of drafts that are read in one call.
MAX_DRAFTS = 25
#: The largest number of drafts whose content is read. Every draft costs one more
#: call against the quota, so the number is bounded.
MAX_DRAFT_DETAILS = 10


def build_raw_message(*, to: str, subject: str, body: str) -> bytes:
    """The RFC 822 message that becomes a draft."""
    header = (
        f'To: {to}\r\n'
        f'Subject: {subject}\r\n'
        'Content-Type: text/plain; charset="UTF-8"\r\n'
        '\r\n'
    )
    return header.encode('utf-8') + body.encode('utf-8')


def encode_raw_message(raw: bytes) -> str:
    """The base64url form of a raw message, as the API expects it."""
    import base64

    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


def decode_body(data: str | None) -> str:
    """The text of a message body."""
    if not data:
        return ''
    import base64

    try:
        raw = base64.urlsafe_b64decode(data + '=' * (-len(data) % 4))
    except (ValueError, TypeError):
        return ''
    return raw.decode('utf-8', errors='replace')


class GmailDraftsTransport:
    """Reads and creates the drafts of the owner's mailbox."""

    def __init__(
        self,
        *,
        api: GoogleApiClient,
        clock: Callable[[], float] = clock_now,
        max_draft_details: int = MAX_DRAFT_DETAILS,
    ):
        self.api = api
        self.clock = clock
        self.max_draft_details = max(0, int(max_draft_details))

    def list_drafts(self, *, limit: int = MAX_DRAFTS) -> list[dict[str, Any]]:
        """The drafts in the mailbox.

        Reading a draft costs one call, so only a bounded number of drafts is read
        in full.
        """
        count = max(1, min(int(limit), MAX_DRAFTS))
        payload = self.api.get_json('/gmail/v1/users/me/drafts', params={'maxResults': count})
        drafts = payload.get('drafts')
        if not isinstance(drafts, list):
            return []
        entries: list[dict[str, Any]] = []
        for item in drafts[:count]:
            if not isinstance(item, dict):
                continue
            draft_id = str(item.get('id') or '')
            if not draft_id:
                continue
            if len(entries) >= self.max_draft_details:
                break
            detail = self.api.get_json(
                f'/gmail/v1/users/me/drafts/{quote(draft_id, safe="")}',
                params={'format': 'full'},
            )
            entries.append(self._draft(detail, draft_id))
        return entries

    def create_draft(self, *, to: str, subject: str, body: str) -> dict[str, Any]:
        """Create a draft.

        The message stays in the mailbox. Nothing leaves it from here.
        """
        raw = build_raw_message(to=to, subject=subject, body=body)
        payload = self.api.post_json(
            '/gmail/v1/users/me/drafts',
            json_body={'message': {'raw': encode_raw_message(raw)}},
        )
        return {
            'draft_id': str(payload.get('id') or ''),
            'to': to,
            'subject': subject,
            'body': body,
            'created_at': self.clock(),
            'source': 'gmail',
        }

    def _draft(self, detail: dict[str, Any], draft_id: str) -> dict[str, Any]:
        """One draft in the shape the mail integration expects."""
        message = detail.get('message') if isinstance(detail.get('message'), dict) else {}
        payload = message.get('payload') if isinstance(message.get('payload'), dict) else {}
        raw_headers = payload.get('headers')
        headers: dict[str, str] = {}
        if isinstance(raw_headers, list):
            for header in raw_headers:
                if isinstance(header, dict) and header.get('name'):
                    headers[str(header['name']).lower()] = str(header.get('value') or '')
        body = payload.get('body') if isinstance(payload.get('body'), dict) else {}
        created = parse_millis(message.get('internalDate'))
        return {
            'draft_id': str(detail.get('id') or draft_id),
            'to': headers.get('to', ''),
            'subject': headers.get('subject', ''),
            'body': decode_body(body.get('data') if isinstance(body, dict) else None),
            'created_at': created if created is not None else self.clock(),
            'source': 'gmail',
        }


__all__ = [
    'MAX_DRAFTS',
    'MAX_DRAFT_DETAILS',
    'GmailDraftsTransport',
    'build_raw_message',
    'decode_body',
    'encode_raw_message',
]
