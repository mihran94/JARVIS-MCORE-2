"""Security regressions for verified downloads (CTRL-01).

A download is untrusted external content entering the owner's workspace. These cases
are the ways it could be talked into fetching from the wrong place, writing outside
the approved workspace, overwriting a file, or opening a socket when it must not.
"""

from __future__ import annotations

import socket
import time

import pytest

from jarvis.control.downloads import DownloadResponse, FixtureDownloadTransport
from jarvis.control.session import CONTROL_R2_TOOL_IDS
from jarvis.tasks.models import ActionProposal, RiskLevel

ORIGIN = 'https://example.test'
URL = f'{ORIGIN}/report.pdf'


def _session(app, apps=('chrome',), origins=(ORIGIN,)):
    return app.control.sessions.start(
        allowed_apps=apps,
        allowed_origins=origins,
        allowed_categories=('pointer',),
        ttl_seconds=120,
    )


def _args(app, **overrides) -> dict:
    typed = {
        'target': {
            'target_id': 'tab_1',
            'app_id': 'chrome',
            'kind': 'tab',
            'url': f'{ORIGIN}/page',
        },
        'url': URL,
        'destination': str(app.workspace / 'report.pdf'),
        'expected_content_type': 'application/pdf',
    }
    typed.update(overrides)
    return typed


def _transport(body: bytes = b'%PDF-1.4') -> FixtureDownloadTransport:
    return FixtureDownloadTransport(
        {URL: DownloadResponse(url=URL, status=200, content_type='application/pdf', body=body)}
    )


def _run_typed(app, tool_id: str, typed_args: dict):
    task = app.orchestrator.submit_typed_action(tool_id=tool_id, typed_args=typed_args)
    action = task['actions'][0]
    if action['status'] == 'proposed':
        task = app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    return app.orchestrator.run(task['task']['task_id'])


def test_the_default_wiring_never_opens_a_socket(app, monkeypatch):
    """With the default transport no socket may be opened, ever."""
    opened: list[str] = []

    class _NoSocket(socket.socket):
        def __init__(self, *args, **kwargs):
            opened.append('socket')
            raise AssertionError('the default download transport must never open a socket')

    monkeypatch.setattr(socket, 'socket', _NoSocket)
    _session(app)

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'download_transport_not_authorised'
    assert opened == []
    assert not (app.workspace / 'report.pdf').exists()


def test_a_download_outside_the_approved_origin_never_reaches_the_transport(app):
    transport = _transport()
    app.control.downloads.set_transport(transport)
    _session(app, origins=('https://other.test',))

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'origin_not_in_session_scope'
    assert transport.calls == []


def test_a_download_outside_the_approved_application_never_reaches_the_transport(app):
    transport = _transport()
    app.control.downloads.set_transport(transport)
    _session(app, apps=('edge',))

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'app_not_in_session_scope'
    assert transport.calls == []


def test_a_destination_outside_the_workspace_is_denied_by_the_policy(app):
    transport = _transport()
    app.control.downloads.set_transport(transport)
    _session(app)

    typed = _args(app, destination=str(app.root / 'escaped.pdf'))
    task = app.orchestrator.submit_typed_action(
        tool_id='control.browser_download', typed_args=typed
    )
    assert task['task']['status'] == 'BLOCKED'
    assert 'target_outside_permitted_root' in (task['task']['error_detail'] or '')
    assert transport.calls == []


def test_a_traversal_destination_is_denied(app):
    transport = _transport()
    app.control.downloads.set_transport(transport)
    _session(app)

    typed = _args(app, destination=str(app.workspace / '..' / 'escaped.pdf'))
    task = app.orchestrator.submit_typed_action(
        tool_id='control.browser_download', typed_args=typed
    )
    assert task['task']['status'] == 'BLOCKED'
    assert transport.calls == []


def test_an_existing_file_is_never_overwritten(app):
    transport = _transport(b'replacement')
    app.control.downloads.set_transport(transport)
    _session(app)
    staged = app.workspace / 'report.pdf'
    staged.write_bytes(b'original')

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert staged.read_bytes() == b'original'


def test_a_control_session_can_never_approve_a_download(app):
    """R2 consequences always need an exact, single-use approval."""
    from jarvis.control.tools import scope_target_for

    _session(app)
    typed_args = _args(app)
    scope = scope_target_for('control.browser_download', typed_args)
    spec, _ = app.policy.registry.get('control.browser_download')
    assert spec.risk is RiskLevel.R2
    assert spec.writes_file is True

    proposal = ActionProposal(
        action_id='act_' + '2' * 32,
        task_id='tsk_' + '2' * 32,
        seq=1,
        tool_id='control.browser_download',
        tool_version=spec.version,
        typed_args=typed_args,
        risk=spec.risk,
        target=scope,
        effects=tuple(spec.effects),
        estimated_cost=0.0,
        idempotency_key='k',
        expires_at=time.time() + 600,
    )
    proposal.action_hash = proposal.compute_hash()
    decision = app.policy.evaluate(
        proposal, stopped=False, ts=time.time(), grant=app.control.sessions.grant()
    )
    assert decision.outcome == 'require_approval'
    assert decision.reason == 'R2_require_approval'
    assert 'control.browser_download' in CONTROL_R2_TOOL_IDS


def test_the_emergency_stop_refuses_further_downloads(app):
    transport = _transport()
    app.control.downloads.set_transport(transport)
    _session(app)
    app.control.emergency_stop(actor='owner')

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'no_active_control_session'
    assert transport.calls == []


def test_a_download_of_a_wrong_content_type_stages_nothing(app):
    transport = FixtureDownloadTransport(
        {
            URL: DownloadResponse(
                url=URL, status=200, content_type='text/html', body=b'<html></html>'
            )
        }
    )
    app.control.downloads.set_transport(transport)
    _session(app)

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'download_content_type_mismatch'
    assert not (app.workspace / 'report.pdf').exists()


def test_a_failed_http_status_is_refused(app):
    transport = FixtureDownloadTransport(
        {URL: DownloadResponse(url=URL, status=404, content_type='text/html', body=b'nope')}
    )
    app.control.downloads.set_transport(transport)
    _session(app)

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'download_failed'
    assert not (app.workspace / 'report.pdf').exists()


def test_the_download_arguments_schema_forbids_unknown_fields():
    from pydantic import ValidationError

    from jarvis.control.tools import BrowserDownloadArgs

    with pytest.raises(ValidationError):
        BrowserDownloadArgs.model_validate(
            {
                'target': {'target_id': 't', 'app_id': 'chrome'},
                'url': URL,
                'destination': 'x.pdf',
                'overwrite': True,
            }
        )

def test_the_download_tool_is_reachable_through_the_existing_control_route(api_client, app):
    client, csrf = api_client
    response = client.post(
        '/api/control/actions',
        json={
            'tool_id': 'control.browser_download',
            'typed_args': {
                'target': {
                    'target_id': 'tab_1',
                    'app_id': 'chrome',
                    'kind': 'tab',
                    'url': 'https://example.test/page',
                },
                'url': 'https://example.test/report.pdf',
                'destination': str(app.workspace / 'report.pdf'),
            },
        },
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 201, response.text
    task = response.json()
    action = task['actions'][0]
    assert action['tool_id'] == 'control.browser_download'
    assert action['risk'] == 'R2'
    assert action['status'] == 'proposed'
    assert action['target'] == str(app.workspace / 'report.pdf')
