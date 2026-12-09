"""Validate the one private chat link the owner supplies.

The rules exist so that a handoff can only ever address a single conversation on the
expected host, with no credentials, no query and no fragment. JARVIS never fetches the
link, never parses the page behind it and never talks to the chat service; the only
effect of the link is that the owner's own browser is pointed at it.

A rejected link is refused with a reason. It is never silently rewritten.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..core.errors import Refused
from .models import DotDestination

#: The hosts a private Dot chat may live on.
ALLOWED_HOSTS: tuple[str, ...] = ('chatgpt.com', 'chat.openai.com')

#: A private conversation address: exactly one conversation, nothing else.
CHAT_PATH = re.compile(r'^/c/(?P<conversation>[A-Za-z0-9_-]{8,64})$')

MAX_LINK_CHARS = 2048


def validate_destination(raw: str, *, allowed_hosts: tuple[str, ...] = ALLOWED_HOSTS) -> DotDestination:
    """Return the one conversation the owner may hand off to, or refuse.

    The check is deliberately narrow. A link to a chat list, to another host, to a
    different scheme, or one that carries a credential, a query or a fragment is
    refused, because each of those would widen what a handoff can reach.
    """
    if not isinstance(raw, str):
        raise Refused('A private Dot chat link is required', code='dot_destination_missing')
    link = raw.strip()
    if not link:
        raise Refused('A private Dot chat link is required', code='dot_destination_missing')
    if len(link) > MAX_LINK_CHARS:
        raise Refused('The Dot chat link is too long', code='dot_destination_invalid')
    if any(ord(char) < 32 or ord(char) == 127 for char in link):
        raise Refused('The Dot chat link contains control characters', code='dot_destination_invalid')

    parsed = urlsplit(link)
    if parsed.scheme.lower() != 'https':
        raise Refused('The Dot chat link must use https', code='dot_destination_scheme')
    if parsed.port not in (None, 443):
        raise Refused('The Dot chat link must use the standard https port', code='dot_destination_port')

    host = (parsed.hostname or '').lower()
    if host not in allowed_hosts:
        known = ', '.join(allowed_hosts)
        raise Refused(f'The Dot chat link must address {known}', code='dot_destination_host')
    if '@' in parsed.netloc:
        raise Refused('The Dot chat link must not carry credentials', code='dot_destination_credentials')
    if parsed.query:
        raise Refused('The Dot chat link must not carry a query', code='dot_destination_query')
    if parsed.fragment:
        raise Refused('The Dot chat link must not carry a fragment', code='dot_destination_fragment')

    path = parsed.path.rstrip('/')
    match = CHAT_PATH.match(path)
    if not match:
        raise Refused(
            'The Dot chat link must address exactly one conversation (/c/<conversation id>)',
            code='dot_destination_not_single_chat',
        )

    return DotDestination(
        url=f'https://{host}{path}',
        host=host,
        conversation_id=match.group('conversation'),
    )
