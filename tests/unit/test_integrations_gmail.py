"""The mail integration: drafts only, and the proof that nothing transmits.

The last test in this module reads this package's own source and checks that no
transmission capability exists anywhere in it. It is a source-level proof, so it
cannot be satisfied by a runtime guard that somebody forgets to call.
"""

from __future__ import annotations

import ast
from pathlib import Path

from jarvis.integrations import (
    FixtureGoogleTransport,
    GmailClient,
    GoogleCredentials,
    IntegrationStatus,
)

NOW = 1_700_000_000.0

PACKAGE_ROOT = Path(__file__).resolve().parents[2] / 'src' / 'jarvis' / 'integrations'
SOURCE_ROOT = Path(__file__).resolve().parents[2] / 'src' / 'jarvis'


def credentials() -> GoogleCredentials:
    return GoogleCredentials.from_token(
        account='owner@example.com',
        scopes=('https://www.googleapis.com/auth/gmail.compose',),
        token='a-secret-token-value',
        expires_at=NOW + 3600,
    )


def _identifiers(tree: ast.AST) -> list[str]:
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


def test_the_mail_integration_is_disabled_by_default():
    client = GmailClient(clock=lambda: NOW)

    capability = client.capability()

    assert capability.status is IntegrationStatus.DISABLED
    assert capability.reason == 'integration_disabled_by_default'


def test_a_disabled_mail_integration_refuses_to_create_a_draft():
    client = GmailClient(transport=FixtureGoogleTransport(), clock=lambda: NOW)

    result = client.create_draft(to='friend@example.com', subject='Hello', body='Body')

    assert result.status is IntegrationStatus.DISABLED
    assert result.ok is False
    assert result.data is None


def test_an_unauthorised_mail_integration_refuses_to_create_a_draft():
    client = GmailClient(enabled=True, transport=FixtureGoogleTransport(), clock=lambda: NOW)

    result = client.create_draft(to='friend@example.com', subject='Hello', body='Body')

    assert result.status is IntegrationStatus.NOT_AUTHORISED


def test_an_authorised_mail_integration_creates_a_draft():
    transport = FixtureGoogleTransport()
    client = GmailClient(
        credentials=credentials(), transport=transport, enabled=True, clock=lambda: NOW
    )

    result = client.create_draft(to='friend@example.com', subject='Hello', body='Body')

    assert result.ok
    assert result.data.to == 'friend@example.com'
    assert result.data.subject == 'Hello'
    assert len(transport.created_drafts) == 1


def test_a_draft_needs_a_recipient():
    client = GmailClient(
        credentials=credentials(),
        transport=FixtureGoogleTransport(),
        enabled=True,
        clock=lambda: NOW,
    )

    result = client.create_draft(to='not-an-address', subject='Hello', body='Body')

    assert result.status is IntegrationStatus.NOT_CONFIGURED
    assert result.reason == 'invalid_recipient'


def test_the_authorised_scope_is_the_compose_scope():
    client = GmailClient(
        credentials=credentials(),
        transport=FixtureGoogleTransport(),
        enabled=True,
        clock=lambda: NOW,
    )

    assert client.capability().scopes == ('https://www.googleapis.com/auth/gmail.compose',)


def test_the_transport_contract_has_no_transmission_operation():
    transport = FixtureGoogleTransport()

    names = {name for name in dir(transport) if not name.startswith('_')}

    assert 'create_draft' in names
    assert not any('send' in name.lower() for name in names)


def test_the_package_source_contains_no_transmission_capability():
    offenders: list[str] = []
    for path in sorted(PACKAGE_ROOT.glob('*.py')):
        source = path.read_text(encoding='utf-8')
        tree = ast.parse(source, filename=str(path))
        for name in _identifiers(tree):
            if 'send' in name.lower():
                offenders.append(f'{path.name}: identifier {name}')
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and 'send' in node.value.lower()
            ):
                offenders.append(f'{path.name}: string {node.value!r}')

    assert offenders == []


def test_no_other_module_can_transmit_mail():
    offenders: list[str] = []
    for path in sorted(SOURCE_ROOT.rglob('*.py')):
        if PACKAGE_ROOT in path.parents:
            continue
        source = path.read_text(encoding='utf-8').lower()
        if 'gmail' in source and 'send' in source:
            offenders.append(str(path.relative_to(SOURCE_ROOT)))

    assert offenders == []


def test_the_mail_client_exposes_only_draft_operations():
    client = GmailClient(clock=lambda: NOW)

    public = {name for name in dir(client) if not name.startswith('_')}

    assert 'create_draft' in public
    assert 'list_drafts' in public
    assert not any('send' in name.lower() for name in public)
