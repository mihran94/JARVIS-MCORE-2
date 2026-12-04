"""The mail transport has no transmission capability.

The proof is a source-level one: the sources of the transport package are read and
their identifiers, their strings and their endpoints are inspected. A runtime guard
that somebody forgets to call cannot satisfy this, and a runtime guard that is
bypassed cannot either.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.integrations.transports import (
    DENIED_SCOPES,
    GMAIL_COMPOSE,
    SERVICE_SCOPES,
    is_transmission_scope,
    resolve_scopes,
    validate_scopes,
)

PACKAGE_ROOT = Path(__file__).resolve().parents[2] / 'src' / 'jarvis' / 'integrations'
TRANSPORTS_ROOT = PACKAGE_ROOT / 'transports'
GMAIL_SOURCE = TRANSPORTS_ROOT / 'gmail.py'
SCOPES_SOURCE = TRANSPORTS_ROOT / 'scopes.py'


def identifiers(tree: ast.AST) -> list[str]:
    """Every name the source binds or reaches for."""
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.append(node.name)
        elif isinstance(node, ast.Name):
            names.append(node.id)
        elif isinstance(node, ast.Attribute):
            names.append(node.attr)
        elif isinstance(node, ast.arg) or (isinstance(node, ast.keyword) and node.arg):
            names.append(node.arg)
    return names


def string_constants(tree: ast.AST) -> list[str]:
    """Every string the source holds."""
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


def sources() -> list[Path]:
    """Every module of the transport package."""
    return sorted(TRANSPORTS_ROOT.glob('*.py'))


def test_the_mail_transport_source_binds_no_transmission_name():
    tree = ast.parse(GMAIL_SOURCE.read_text(encoding='utf-8'), filename=str(GMAIL_SOURCE))

    offenders = [name for name in identifiers(tree) if 'send' in name.lower()]

    assert offenders == []


def test_the_mail_transport_source_holds_no_transmission_string():
    tree = ast.parse(GMAIL_SOURCE.read_text(encoding='utf-8'), filename=str(GMAIL_SOURCE))

    offenders = [value for value in string_constants(tree) if 'send' in value.lower()]

    assert offenders == []


def test_the_transport_package_binds_no_transmission_name():
    offenders: list[str] = []
    for path in sources():
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        for name in identifiers(tree):
            if 'send' in name.lower():
                offenders.append(f'{path.name}: {name}')

    assert offenders == []


def test_the_only_transmission_string_is_the_deny_list():
    """The one place that names a transmission scope is the list that refuses it."""
    holders: list[str] = []
    for path in sources():
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        for value in string_constants(tree):
            if 'send' in value.lower():
                holders.append(f'{path.name}: {value}')

    denied = sorted(scope for scope in DENIED_SCOPES if 'send' in scope.lower())
    assert denied
    assert holders == [f'scopes.py: {scope}' for scope in denied]


def test_no_module_calls_a_transmission_endpoint():
    endpoints = ('messages/send', '/send', 'sendgrid', 'mailgun', 'smtp://')
    offenders: list[str] = []
    for path in sources():
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        for value in string_constants(tree):
            lowered = value.lower()
            if any(endpoint in lowered for endpoint in endpoints):
                offenders.append(f'{path.name}: {value}')

    assert offenders == []


def test_the_requested_scope_set_never_contains_a_transmission_scope():
    requested = resolve_scopes(['calendar', 'tasks', 'drive', 'gmail'])

    assert requested
    for scope in requested:
        assert not is_transmission_scope(scope)
    assert not set(requested) & DENIED_SCOPES


def test_no_service_of_the_catalogue_carries_a_transmission_scope():
    for service, scopes in SERVICE_SCOPES.items():
        for scope in scopes:
            assert not is_transmission_scope(scope), f'{service} would allow a transmission'


def test_the_mail_scope_is_the_compose_scope():
    assert SERVICE_SCOPES['gmail'] == (GMAIL_COMPOSE,)
    assert GMAIL_COMPOSE == 'https://www.googleapis.com/auth/gmail.compose'


def test_a_transmission_scope_is_refused_before_a_request_is_built():
    with pytest.raises(Refused) as failure:
        validate_scopes(['https://www.googleapis.com/auth/gmail.send'])

    assert failure.value.code == 'transmission_scope_refused'


def test_the_mail_transport_exposes_only_draft_operations():
    from jarvis.integrations.transports import GmailDraftsTransport

    public = {name for name in dir(GmailDraftsTransport) if not name.startswith('_')}

    assert 'create_draft' in public
    assert 'list_drafts' in public
    assert not any('send' in name.lower() for name in public)
    assert not any('transmit' in name.lower() for name in public)


def test_the_mail_integration_exposes_only_draft_operations():
    from jarvis.integrations import GmailClient

    public = {name for name in dir(GmailClient) if not name.startswith('_')}

    assert 'create_draft' in public
    assert 'list_drafts' in public
    assert not any('send' in name.lower() for name in public)


def test_the_transport_contract_of_the_package_has_no_transmission_operation():
    from jarvis.integrations.transports import GoogleApiTransport

    public = {name for name in dir(GoogleApiTransport) if not name.startswith('_')}

    assert 'create_draft' in public
    assert not any('send' in name.lower() for name in public)
