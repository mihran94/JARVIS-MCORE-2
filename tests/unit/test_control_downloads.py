"""Unit tests for verified downloads (CTRL-01).

A download brings untrusted external content into the owner's workspace, so the tests
are mostly about what it refuses and about what it proves: the content type, the
byte ceiling, the read-back byte comparison and the SHA-256 checksum.
"""

from __future__ import annotations

import socket

import pytest

from jarvis.control.downloads import (
    DisabledDownloadTransport,
    DownloadBroker,
    DownloadResponse,
    FixtureDownloadTransport,
    HttpDownloadTransport,
    content_type_matches,
    media_type,
    normalised_destination,
    origin_of_download,
    stage_destination,
)
from jarvis.core.errors import Refused, UnsafePath

ORIGIN = 'https://example.test'
URL = f'{ORIGIN}/report.pdf'


def _session(app):
    return app.control.sessions.start(
        allowed_apps=('chrome',),
        allowed_origins=(ORIGIN,),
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


def _transport(body: bytes = b'%PDF-1.4 fake', content_type: str = 'application/pdf') -> FixtureDownloadTransport:
    return FixtureDownloadTransport(
        {URL: DownloadResponse(url=URL, status=200, content_type=content_type, body=body)}
    )


def _run_typed(app, tool_id: str, typed_args: dict):
    task = app.orchestrator.submit_typed_action(tool_id=tool_id, typed_args=typed_args)
    action = task['actions'][0]
    if action['status'] == 'proposed':
        task = app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    return app.orchestrator.run(task['task']['task_id'])


# -------------------------------------------------------------------- helpers
def test_the_media_type_ignores_parameters():
    assert media_type('application/pdf; charset=utf-8') == 'application/pdf'
    assert content_type_matches('application/PDF', 'application/pdf')
    assert content_type_matches('application/pdf; charset=utf-8', 'application/pdf')
    assert not content_type_matches('text/html', 'application/pdf')


def test_only_http_origins_are_accepted():
    assert origin_of_download(URL) == ORIGIN
    assert origin_of_download('file:///etc/passwd') is None
    assert origin_of_download('data:text/plain;base64,AAAA') is None
    assert origin_of_download('ftp://example.test/file') is None
    assert origin_of_download('not a url') is None


def test_the_default_transport_is_disabled_and_opens_no_socket(monkeypatch):
    def _no_socket(*args, **kwargs):
        raise AssertionError('the default transport must never open a socket')

    monkeypatch.setattr(socket, 'socket', _no_socket)
    transport = DisabledDownloadTransport()
    assert transport.available() is False
    with pytest.raises(Refused) as excinfo:
        transport.fetch(URL, max_bytes=1024)
    assert excinfo.value.code == 'download_transport_not_authorised'


def test_the_http_transport_is_disabled_until_it_is_authorised(monkeypatch):
    def _no_socket(*args, **kwargs):
        raise AssertionError('an unauthorised transport must never open a socket')

    monkeypatch.setattr(socket, 'socket', _no_socket)
    transport = HttpDownloadTransport()
    assert transport.available() is False
    with pytest.raises(Refused) as excinfo:
        transport.fetch(URL, max_bytes=1024)
    assert excinfo.value.code == 'download_transport_not_authorised'

    enabled_only = HttpDownloadTransport(enabled=True)
    assert enabled_only.available() is False

    authorised = HttpDownloadTransport(authorised=True, enabled=True)
    assert authorised.available() is True


def test_a_destination_outside_the_workspace_is_refused(tmp_path):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    outside = tmp_path / 'report.pdf'
    with pytest.raises(Refused):
        stage_destination(workspace, normalised_destination(str(outside)))


def test_a_destination_in_a_subdirectory_is_refused(tmp_path):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    (workspace / 'sub').mkdir()
    with pytest.raises(Refused) as excinfo:
        stage_destination(workspace, normalised_destination(str(workspace / 'sub' / 'report.pdf')))
    assert excinfo.value.code == 'invalid_download_destination'


def test_an_existing_destination_is_never_overwritten(tmp_path):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    (workspace / 'report.pdf').write_bytes(b'original')
    with pytest.raises(UnsafePath):
        stage_destination(workspace, normalised_destination(str(workspace / 'report.pdf')))
    assert (workspace / 'report.pdf').read_bytes() == b'original'

# ----------------------------------------------------------------------- tool
def test_the_download_stages_a_verified_file(app):
    transport = _transport(b'%PDF-1.4 verified')
    app.control.downloads.set_transport(transport)
    _session(app)

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'succeeded', action
    output = action['result']['output']
    assert output['verified'] is True
    assert output['bytes'] == len(b'%PDF-1.4 verified')
    assert output['content_type'] == 'application/pdf'
    assert output['origin'] == ORIGIN

    staged = app.workspace / 'report.pdf'
    assert staged.read_bytes() == b'%PDF-1.4 verified'
    assert output['sha256'] == action['evidence'][0]['checksum']
    assert transport.calls == [URL]


def test_the_download_needs_an_active_session(app):
    app.control.downloads.set_transport(_transport())
    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'no_active_control_session'


def test_a_download_from_an_unapproved_origin_is_refused_and_never_fetched(app):
    transport = _transport()
    app.control.downloads.set_transport(transport)
    app.control.sessions.start(
        allowed_apps=('chrome',),
        allowed_origins=('https://other.test',),
        allowed_categories=('pointer',),
        ttl_seconds=60,
    )
    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'origin_not_in_session_scope'
    assert transport.calls == []
    assert not (app.workspace / 'report.pdf').exists()


def test_a_download_from_an_unapproved_application_is_refused(app):
    transport = _transport()
    app.control.downloads.set_transport(transport)
    _session(app)
    typed = _args(app)
    typed['target'] = dict(typed['target'], app_id='edge')
    result = _run_typed(app, 'control.browser_download', typed)
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'app_not_in_session_scope'
    assert transport.calls == []


def test_a_non_http_url_is_refused(app):
    transport = _transport()
    app.control.downloads.set_transport(transport)
    _session(app)
    typed = _args(app, url='file:///etc/passwd')
    result = _run_typed(app, 'control.browser_download', typed)
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'invalid_download_url'
    assert transport.calls == []


def test_a_wrong_content_type_is_refused_and_stages_nothing(app):
    transport = _transport(content_type='text/html')
    app.control.downloads.set_transport(transport)
    _session(app)
    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'download_content_type_mismatch'
    assert not (app.workspace / 'report.pdf').exists()


def test_a_body_over_the_ceiling_is_refused_and_stages_nothing(app):
    transport = _transport(b'x' * 4096)
    app.control.downloads.set_transport(transport)
    _session(app)
    result = _run_typed(app, 'control.browser_download', _args(app, max_bytes=1024))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert action['result']['error_code'] == 'tool_failed'
    assert not (app.workspace / 'report.pdf').exists()


def test_a_failed_verification_is_uncertain_and_never_reported_as_success(app, monkeypatch):
    """A file that cannot be proved is left for the owner and marked uncertain."""
    from jarvis.verification.verifier import observation

    def _failing(*, action_id, path, expected, verifier):
        return observation(
            action_id=action_id,
            kind='file',
            source=str(path),
            verifier=verifier,
            result='fail',
            detail='read-back mismatch',
        )

    monkeypatch.setattr('jarvis.tools._files.verify_written_file', _failing)
    app.control.downloads.set_transport(_transport())
    _session(app)

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'uncertain'
    assert action['result']['status'] == 'uncertain'
    assert result['task']['status'] == 'NEEDS_RECONCILIATION'
    assert result['task']['error_code'] == 'uncertain_effect'
    assert action['evidence'][0]['result'] == 'fail'


def test_an_existing_file_is_never_overwritten(app):
    transport = _transport(b'new content')
    app.control.downloads.set_transport(transport)
    _session(app)
    staged = app.workspace / 'report.pdf'
    staged.write_bytes(b'original content')

    result = _run_typed(app, 'control.browser_download', _args(app))
    action = result['actions'][0]
    assert action['status'] == 'failed'
    assert staged.read_bytes() == b'original content'


def test_a_destination_outside_the_workspace_is_blocked_by_the_policy(app):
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


def test_a_relative_destination_is_refused(app):
    # A relative destination is refused before it can name a file anywhere.
    transport = _transport()
    app.control.downloads.set_transport(transport)
    _session(app)
    typed = _args(app, destination='report.pdf')
    task = app.orchestrator.submit_typed_action(
        tool_id='control.browser_download', typed_args=typed
    )
    assert task['task']['status'] == 'BLOCKED'
    assert 'target_outside_permitted_root' in (task['task']['error_detail'] or '')
    assert transport.calls == []


def test_the_download_recovers_after_a_refusal(app):
    transport = _transport(b'recovered')
    app.control.downloads.set_transport(transport)
    _session(app)

    failed = _run_typed(
        app, 'control.browser_download', _args(app, expected_content_type='application/json')
    )
    assert failed['actions'][0]['status'] == 'failed'

    result = _run_typed(app, 'control.browser_download', _args(app))
    assert result['actions'][0]['status'] == 'succeeded'
    assert (app.workspace / 'report.pdf').read_bytes() == b'recovered'


def test_the_download_counts_against_the_session_budget(app):
    app.control.downloads.set_transport(_transport())
    session = _session(app)
    before = session.actions_used
    _run_typed(app, 'control.browser_download', _args(app))
    assert app.control.sessions.current().actions_used == before + 1


def test_the_default_broker_uses_a_disabled_transport():
    broker = DownloadBroker()
    assert broker.available() is False
    assert broker.transport_id() == 'disabled'
    with pytest.raises(Refused):
        broker.fetch(URL, max_bytes=1024)
