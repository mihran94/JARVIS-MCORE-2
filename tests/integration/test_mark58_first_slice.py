"""The first Mark-58 parity slice: the coding preview and the window pilot.

Two properties are proven here.

**The coding preview is owned by the server.** The owner reads the server's copy of
the exact text, and only that text can be sent, only once, and only with the approval
the owner was shown. A caller cannot send a message the owner never saw, a used
approval cannot be replayed, and a credential in the request never reaches the
provider.

**The window pilot is read-only.** It reads exactly one window the owner named, and it
tells "empty" apart from "unreadable".

No network call and no paid provider call is made by any test here: the provider
probe is replaced by a recorded stub.
"""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused
from jarvis.providers.coding_draft import CodingDraftGate

LINK_FREE = 'minimax'


def _stub_send(requests: list):
    def send(draft):
        requests.append(draft)
        return {'status': 'Draft received', 'model': 'fixture-model', 'reply': 'Suggested change'}

    return send


# --------------------------------------------------------------- the coding gate
def test_the_preview_records_the_exact_text_and_sends_nothing() -> None:
    requests: list = []
    gate = CodingDraftGate(send=_stub_send(requests))

    draft = gate.preview(provider_id=LINK_FREE, text='Rename the demo label.')

    assert requests == []
    assert draft.text == 'Rename the demo label.'
    assert draft.provider_id == LINK_FREE
    assert draft.destination.startswith('https://')
    assert draft.approval_id


def test_the_send_uses_the_recorded_text_not_a_new_one() -> None:
    requests: list = []
    gate = CodingDraftGate(send=_stub_send(requests))
    draft = gate.preview(provider_id=LINK_FREE, text='Rename the demo label.')

    gate.send(draft.approval_id)

    assert len(requests) == 1
    assert requests[0].text == 'Rename the demo label.'
    assert requests[0].destination == draft.destination


def test_a_used_approval_cannot_be_replayed() -> None:
    requests: list = []
    gate = CodingDraftGate(send=_stub_send(requests))
    draft = gate.preview(provider_id=LINK_FREE, text='Rename the demo label.')

    gate.send(draft.approval_id)
    with pytest.raises(Refused, match='approval'):
        gate.send(draft.approval_id)
    assert len(requests) == 1


def test_an_unknown_or_expired_approval_is_refused() -> None:
    requests: list = []
    gate = CodingDraftGate(send=_stub_send(requests))
    gate.preview(provider_id=LINK_FREE, text='Rename the demo label.')

    with pytest.raises(Refused, match='approval'):
        gate.send('not-the-approval')
    assert requests == []

    expired = CodingDraftGate(send=_stub_send(requests), ttl=-1)
    stale = expired.preview(provider_id=LINK_FREE, text='Rename the demo label.')
    with pytest.raises(Refused, match='approval'):
        expired.send(stale.approval_id)
    assert requests == []


def test_a_credential_never_reaches_the_provider() -> None:
    requests: list = []
    gate = CodingDraftGate(send=_stub_send(requests))

    draft = gate.preview(provider_id=LINK_FREE, text='Use sk-abcdefghijklmnopqrstuvwx here')

    assert 'sk-abcdefghijklmnopqrstuvwx' not in draft.text
    assert 'credential_shape' in draft.redactions
    gate.send(draft.approval_id)
    assert 'sk-abcdefghijklmnopqrstuvwx' not in requests[0].text


def test_an_unsupported_provider_is_refused() -> None:
    gate = CodingDraftGate(send=_stub_send([]))

    with pytest.raises(Refused, match='provider'):
        gate.preview(provider_id='gemini_live', text='Rename the demo label.')


def test_a_provider_is_never_substituted() -> None:
    requests: list = []
    gate = CodingDraftGate(send=_stub_send(requests))
    draft = gate.preview(provider_id='groq', text='Rename the demo label.')

    gate.send(draft.approval_id)

    assert requests[0].provider_id == 'groq'


# ------------------------------------------------------------ the coding routes
def _post(client, csrf, path, payload):
    return client.post(path, json=payload, headers={'X-Jarvis-CSRF': csrf})


def test_the_preview_route_sends_nothing_and_shows_the_exact_text(app, api_factory, monkeypatch) -> None:
    sent: list = []

    def fail(*_args, **_kwargs):
        sent.append(True)
        raise AssertionError('the preview must not reach a provider')

    monkeypatch.setattr(
        'jarvis.providers.reply_probe.probe_provider_reply',
        lambda *a, **k: fail(),
    )
    client, csrf = api_factory()

    response = _post(client, csrf, '/api/providers/minimax/coding-preview', {'message': 'Rename the demo label.'})

    assert response.status_code == 200
    body = response.json()
    assert body['sent'] is False
    assert body['text'] == 'Rename the demo label.'
    assert body['destination'].startswith('https://')
    assert body['approval_id']
    assert sent == []


def test_a_send_without_the_owners_approval_is_refused(app, api_factory) -> None:
    client, csrf = api_factory()

    response = _post(client, csrf, '/api/providers/minimax/coding-draft', {'approval_id': 'not-an-approval'})

    assert response.status_code == 403
    assert response.json()['error_code'] == 'coding_approval_required'


def test_a_send_needs_the_approval_id_and_not_a_message(app, api_factory) -> None:
    client, csrf = api_factory()

    response = _post(client, csrf, '/api/providers/minimax/coding-draft', {'message': 'anything'})

    assert response.status_code == 422


def test_a_caller_cannot_send_a_message_the_owner_never_saw(app, api_factory) -> None:
    """The body carries the approval id, so the text cannot be swapped on the way in."""
    client, csrf = api_factory()

    response = _post(
        client,
        csrf,
        '/api/providers/minimax/coding-draft',
        {'approval_id': 'anything', 'message': 'a message nobody previewed'},
    )

    assert response.status_code == 422


def test_the_draft_routes_need_a_session_and_the_csrf_header(app, api_factory) -> None:
    anon, _ = api_factory(authenticated=False)
    assert anon.post('/api/providers/minimax/coding-preview', json={'message': 'x'}).status_code == 401

    client, _csrf = api_factory()
    assert client.post('/api/providers/minimax/coding-preview', json={'message': 'x'}).status_code == 403


def test_the_draft_route_refuses_while_stopped(app, api_factory) -> None:
    client, csrf = api_factory()
    app.orchestrator.emergency_stop()

    response = _post(client, csrf, '/api/providers/minimax/coding-preview', {'message': 'x'})

    assert response.status_code == 409
    assert response.json()['error_code'] == 'stopped'


def test_the_provider_switch_and_cap_are_checked_before_a_call(app, monkeypatch) -> None:
    """A disabled provider and a zero cap are refused before anything is sent."""
    from jarvis.core.errors import Refused as CoreRefused

    called: list = []

    def probe(*_args, **_kwargs):
        called.append(True)
        return {'status': 'Draft received', 'model': 'fixture-model', 'reply': 'x'}

    monkeypatch.setattr('jarvis.providers.reply_probe.probe_provider_reply', probe)
    settings = app.provider_settings

    # No credential is stored for this provider on a fresh data root.
    with pytest.raises(CoreRefused, match='credential'):
        settings.request_coding_draft('minimax', 'Rename the demo label.')
    assert called == []

    app.provider_settings.store_credential('minimax', 'synthetic-value')
    # The provider is still not enabled for this owner.
    with pytest.raises(CoreRefused, match='not enabled'):
        settings.request_coding_draft('minimax', 'Rename the demo label.')
    assert called == []

    app.provider_settings.set_authorised('minimax', True)
    # The cap is still zero, and this path can be billed.
    with pytest.raises(CoreRefused, match='spending cap'):
        settings.request_coding_draft('minimax', 'Rename the demo label.')
    assert called == []

    app.provider_settings.set_cap('minimax', 5.0)
    result = settings.request_coding_draft('minimax', 'Rename the demo label.')
    assert result['status'] == 'Draft received'
    assert called == [True]


# --------------------------------------------------------------- the window pilot
def test_the_pilot_reads_one_window_and_takes_no_action(app, api_factory) -> None:
    client, csrf = api_factory()
    target = app.control.adapter('simulator').list_targets()[0].model_dump(mode='json')

    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))
    response = _post(client, csrf, '/api/control/window/pilot', {'adapter_id': 'simulator', 'target': target})

    assert response.status_code == 200
    body = response.json()
    assert body['readable'] is True
    assert body['empty'] is False
    assert body['elements'] >= 1
    assert body['window']['app_id'] == target['app_id']
    # The pilot read structure only; it performed no action.
    assert app.control.sessions.current().actions_used == 0


def test_the_pilot_needs_a_session_the_csrf_header_and_a_control_session(app, api_factory) -> None:
    target = app.control.adapter('simulator').list_targets()[0].model_dump(mode='json')
    body = {'adapter_id': 'simulator', 'target': target}

    anon, _ = api_factory(authenticated=False)
    assert anon.post('/api/control/window/pilot', json=body).status_code == 401

    client, csrf = api_factory()
    assert client.post('/api/control/window/pilot', json=body).status_code == 403
    # Authenticated and CSRF-clean, but no control session is active yet.
    assert _post(client, csrf, '/api/control/window/pilot', body).status_code == 403


def test_the_pilot_refuses_while_stopped(app, api_factory) -> None:
    client, csrf = api_factory()
    target = app.control.adapter('simulator').list_targets()[0].model_dump(mode='json')
    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))
    app.orchestrator.emergency_stop()

    response = _post(client, csrf, '/api/control/window/pilot', {'adapter_id': 'simulator', 'target': target})

    assert response.status_code == 403
    assert response.json()['error_code'] == 'emergency_stopped'


def test_the_pilot_tells_empty_apart_from_unreadable() -> None:
    from jarvis.control.pilot import describe_tree

    empty = describe_tree({'name': 'Window', 'children': []})
    assert empty['readable'] is True
    assert empty['empty'] is True

    unreadable = describe_tree('not a tree')
    assert unreadable['readable'] is False
    assert unreadable['empty'] is None


def test_the_pilot_reports_a_read_failure_as_unreadable_not_empty(app, api_factory, monkeypatch) -> None:
    """A window that cannot be read is never reported as an empty window."""
    client, csrf = api_factory()
    target = app.control.adapter('simulator').list_targets()[0].model_dump(mode='json')
    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))

    from jarvis.control import sdk

    def refuse(*_args, **_kwargs):
        raise sdk.Refused('the window did not answer', code='window_unreadable')

    monkeypatch.setattr(sdk.ComputerUseEngine, 'inspect_window', refuse)

    response = _post(client, csrf, '/api/control/window/pilot', {'adapter_id': 'simulator', 'target': target})

    assert response.status_code == 200
    body = response.json()
    assert body['readable'] is False
    assert body['empty'] is None
    assert body['error_code'] == 'window_unreadable'


def test_nvidia_coding_preview_is_optional_and_cannot_dispatch(api_client, monkeypatch):
    from jarvis.providers import reply_probe

    client, csrf = api_client
    base = '/api/providers/nvidia'
    fixture_key = 'nvapi-' + 'synthetic-only-123456'
    monkeypatch.setattr(reply_probe, 'probe_provider_reply', lambda *args, **kwargs: pytest.fail('must not send NVIDIA'))
    providers = client.get('/api/providers').json()['providers']
    nvidia = next(row for row in providers if row['provider_id'] == 'nvidia')
    assert nvidia['is_primary'] is False
    assert nvidia['spending_cap'] == 0
    assert nvidia['transport_available'] is False
    assert next(row for row in providers if row['is_primary'])['provider_id'] == 'gemini_live'
    assert _post(client, csrf, base, {'credential': fixture_key}).status_code == 200
    assert _post(client, csrf, base, {'spending_cap': 1}).status_code == 400
    assert _post(client, csrf, base, {'owner_enabled': True}).status_code == 200
    preview = _post(client, csrf, base + '/coding-preview', {'message': 'Rename the demo label. ' + fixture_key})
    assert preview.status_code == 200
    draft = preview.json()
    assert draft['destination'] == 'https://integrate.api.nvidia.com/v1/chat/completions'
    assert draft['sent'] is False
    assert fixture_key not in draft['text']
    response = _post(client, csrf, base + '/coding-draft', {'approval_id': draft['approval_id']})
    assert response.status_code == 403
    assert response.json()['error_code'] == 'nvidia_free_access_unverified'


def test_coding_preview_matches_the_reviewing_session_and_provider(api_factory, monkeypatch):
    from jarvis.voice.settings import ProviderSettingsService

    called = []
    def fixture(_self, provider, message):
        called.append((provider, message))
        return {'status': 'Draft received', 'reply': 'Fixture only', 'model': 'fixture'}
    monkeypatch.setattr(ProviderSettingsService, 'request_coding_draft', fixture)
    first, first_csrf = api_factory()
    second, second_csrf = api_factory()
    base = '/api/providers/minimax'
    data = {'message': 'Rename the synthetic demo label.'}
    preview = _post(first, first_csrf, base + '/coding-preview', data).json()
    approval = {'approval_id': preview['approval_id']}

    assert _post(second, second_csrf, base + '/coding-draft', approval).status_code == 403
    assert _post(first, first_csrf, '/api/providers/groq/coding-draft', approval).status_code == 403
    assert not called
    assert _post(first, first_csrf, base + '/coding-draft', approval).status_code == 200
    assert called == [('minimax', data['message'])]


@pytest.mark.parametrize('invalidate', ['stop', 'settings', 'logout'])
def test_coding_preview_is_invalidated_by_lifecycle_changes(api_factory, monkeypatch, invalidate):
    from jarvis.voice.settings import ProviderSettingsService

    monkeypatch.setattr(ProviderSettingsService, 'request_coding_draft',
                        lambda *args: pytest.fail('A stale draft must not reach a provider'))
    client, csrf = api_factory()
    base = '/api/providers/minimax'
    preview = _post(client, csrf, base + '/coding-preview', {'message': 'Rename the demo label.'}).json()
    if invalidate == 'stop':
        assert _post(client, csrf, '/api/emergency-stop', {}).status_code == 200
        assert _post(client, csrf, '/api/emergency-resume', {}).status_code == 200
    elif invalidate == 'settings':
        assert _post(client, csrf, base, {'owner_enabled': False}).status_code == 200
    else:
        assert _post(client, csrf, '/api/auth/logout', {}).status_code == 200
        client, csrf = api_factory()
    result = _post(client, csrf, base + '/coding-draft', {'approval_id': preview['approval_id']})
    assert result.status_code == 403
    assert result.json()['error_code'] == 'coding_approval_required'
