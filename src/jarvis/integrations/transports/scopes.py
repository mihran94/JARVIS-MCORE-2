"""The canonical scope catalogue of the Google integrations.

Only the minimum read-only scopes are ever requested, and the mail scope is the
compose scope. The transmission scope is on the deny list: asking for it is refused
before a request is built, so it can never end up in a consent screen.
"""

from __future__ import annotations

from collections.abc import Iterable

from ...core.errors import Refused

#: Read the owner's calendar, nothing else.
CALENDAR_READONLY = 'https://www.googleapis.com/auth/calendar.readonly'
#: Read the owner's task lists, nothing else.
TASKS_READONLY = 'https://www.googleapis.com/auth/tasks.readonly'
#: Read the owner's Drive files, nothing else.
DRIVE_READONLY = 'https://www.googleapis.com/auth/drive.readonly'
#: Create a draft. It does not transmit anything.
GMAIL_COMPOSE = 'https://www.googleapis.com/auth/gmail.compose'

#: The minimum scope set of every service this package can talk to.
SERVICE_SCOPES: dict[str, tuple[str, ...]] = {
    'calendar': (CALENDAR_READONLY,),
    'tasks': (TASKS_READONLY,),
    'drive': (DRIVE_READONLY,),
    'gmail': (GMAIL_COMPOSE,),
}

#: Scopes that would allow a message to leave the mailbox. They are never requested.
DENIED_SCOPES = frozenset(
    {
        'https://www.googleapis.com/auth/gmail.send',
        'https://www.googleapis.com/auth/gmail.modify',
        'https://www.googleapis.com/auth/mail.google.com',
        'https://mail.google.com/',
    }
)


def service_names() -> tuple[str, ...]:
    """The services that can be authorised."""
    return tuple(sorted(SERVICE_SCOPES))


def scope_for_service(service: str) -> tuple[str, ...]:
    """The scopes of one service."""
    try:
        return SERVICE_SCOPES[service]
    except KeyError:
        raise Refused(
            f'Unknown Google service: {service!r}; known services are {", ".join(service_names())}',
            code='unknown_google_service',
        ) from None


def resolve_scopes(services: Iterable[str]) -> tuple[str, ...]:
    """The minimum scope set for the named services.

    The order is stable and the duplicates are removed, so the consent screen of the
    owner shows exactly one line per scope.
    """
    resolved: list[str] = []
    for service in services:
        for scope in scope_for_service(service):
            if scope not in resolved:
                resolved.append(scope)
    if not resolved:
        raise Refused(
            'An authorisation needs at least one service',
            code='no_google_service_requested',
        )
    validate_scopes(resolved)
    return tuple(resolved)


def validate_scopes(scopes: Iterable[str]) -> tuple[str, ...]:
    """Refuse a scope set that is not part of the minimum catalogue.

    A scope outside the catalogue is refused, and a denied scope is refused with a
    message that names the reason. Neither can reach a consent screen.
    """
    requested = tuple(scopes)
    denied = sorted(set(requested) & DENIED_SCOPES)
    if denied:
        raise Refused(
            'A transmission scope can never be requested by this package',
            code='transmission_scope_refused',
        )
    allowed = {scope for scopes_of_service in SERVICE_SCOPES.values() for scope in scopes_of_service}
    unknown = sorted(set(requested) - allowed)
    if unknown:
        raise Refused(
            'Only the minimum read-only scopes of the known services can be requested',
            code='scope_not_allowed',
        )
    return requested


def is_transmission_scope(scope: str) -> bool:
    """True when a scope would allow a message to leave the mailbox."""
    return scope in DENIED_SCOPES


__all__ = [
    'CALENDAR_READONLY',
    'DENIED_SCOPES',
    'DRIVE_READONLY',
    'GMAIL_COMPOSE',
    'SERVICE_SCOPES',
    'TASKS_READONLY',
    'is_transmission_scope',
    'resolve_scopes',
    'scope_for_service',
    'service_names',
    'validate_scopes',
]
