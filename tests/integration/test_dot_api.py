"""The Dot handoff over the loopback API.

The four routes sit behind the existing Host, Origin, session-cookie and CSRF
middleware, so these tests state the same properties as the service: a sanitised draft
that was never sent, one link handed to the owner's browser and never read, a pasted
credential refused without being echoed, and a fallback plan that keeps an unknown
quota unknown.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jarvis.plugins import BuiltInPlugins

LINK = 'https://chatgpt.com/c/9f1c2d3e-4b5a-6789-abcd-ef0123456789'

CREDENTIAL = 'sk-abcdefghijklmnopqrstuvwx'


def post(client, csrf, path, payload):
    return client.post(path, json=payload, headers={'X-Jarvis-CSRF': csrf})


def test_the_dot_routes_need_a_session_and_the_csrf_header(api_factory) -> None:
    anon, _ = api_factory(authenticated=False)
    assert anon.post('/api/dot/preview', json={'link': LINK}).status_code == 401

    client, csrf = api_factory()
    assert client.post('/api/dot/preview', json={'link': LINK}).status_code == 403
    assert post(client, csrf, '/api/dot/preview', {'link': LINK}).status_code == 200


def test_the_preview_route_returns_a_draft_that_was_never_sent(api_client) -> None:
    client, csrf = api_client

    response = post(client, csrf, '/api/dot/preview', {'link': LINK, 'goal': f'review the plan ({LINK})'})

    assert response.status_code == 200
    body = response.json()
    assert body['sent'] is False
    assert body['dispatched'] is False
    assert body['approval_granted'] is False
    assert body['destination']['fetched'] is False
    assert body['destination']['parsed'] is False
    assert body['destination']['conversation_id'] == '9f1c2d3e-4b5a-6789-abcd-ef0123456789'
    assert body['destination']['url'] == LINK
    assert body['destination']['conversation_id'] not in body['text']
    assert 'review the plan ([private chat link removed])' in body['text']
    assert 'private_chat_link' in body['redactions']
    assert 'mission goal' in body['excluded']
    assert 'Nothing was sent' in body['text']


def test_the_preview_route_refuses_a_link_that_is_not_one_conversation(api_client) -> None:
    client, csrf = api_client

    response = post(client, csrf, '/api/dot/preview', {'link': 'https://chatgpt.com/'})

    assert response.status_code == 403
    assert response.json()['error_code'] == 'dot_destination_not_single_chat'


def test_the_open_route_hands_over_one_link_and_never_reads_the_page(api_client, monkeypatch) -> None:
    handed_over: list[str] = []

    def opener(url: str) -> bool:
        handed_over.append(url)
        return True

    monkeypatch.setattr('jarvis.dot.service.webbrowser.open', opener)
    client, csrf = api_client

    response = post(client, csrf, '/api/dot/open', {'link': LINK})

    assert response.status_code == 200
    body = response.json()
    assert handed_over == [LINK]
    assert body['attempts'] == 1
    assert body['page_read'] is False
    assert body['sent'] is False
    assert body['destination']['fetched'] is False


def test_the_reply_route_refuses_a_credential_without_echoing_it(api_client) -> None:
    client, csrf = api_client

    response = post(
        client,
        csrf,
        '/api/dot/reply',
        {'handoff_id': 'h1', 'text': f'Use this key {CREDENTIAL} to call the API.'},
    )

    assert response.status_code == 200
    body = response.json()
    assert body['kind'] == 'patch_rejected'
    assert body['rejected'] == ['inbound_contains_credential']
    assert CREDENTIAL not in response.text
    assert body['diff'] == ''


def test_the_reply_route_proposes_tests_without_running_them(api_client) -> None:
    client, csrf = api_client

    response = post(
        client,
        csrf,
        '/api/dot/reply',
        {'handoff_id': 'h1', 'text': 'Try renaming the module and see what breaks.'},
    )

    assert response.status_code == 200
    body = response.json()
    assert body['kind'] == 'advice'
    assert body['auto_run'] is False
    assert all(item['auto_run'] is False for item in body['proposed_tests'])


def test_the_fallback_route_keeps_an_unknown_quota_unknown(api_client) -> None:
    client, csrf = api_client

    response = post(
        client,
        csrf,
        '/api/dot/fallback',
        {'current_provider_id': 'gemini_live', 'request_text': 'suggest one improvement'},
    )

    assert response.status_code == 200
    body = response.json()
    assert body['quota_unknown'] is True
    assert body['switching_requires_owner_approval'] is True
    assert body['stopped'] is False
    remote = [item for item in body['alternatives'] if item['network']]
    assert remote, 'the voice alternatives must be listed'
    assert all(item['quota'] == 'unknown' for item in remote)
    assert all(item['request_preview'] == 'suggest one improvement' for item in body['alternatives'])


def test_the_fallback_route_reports_the_owners_own_configuration(api_client, app) -> None:
    """The route must read the owner's settings, or no alternative can be approved."""
    root = Path(app.root)
    (root / 'providers.json').write_text(
        json.dumps({'gemini_live': {'authorised': True, 'cap': 5.0}}),
        encoding='utf-8',
    )
    (root / 'credentials.json').write_text(
        json.dumps({'voice:gemini_live': {'credential': 'present'}}),
        encoding='utf-8',
    )
    client, csrf = api_client

    response = post(
        client,
        csrf,
        '/api/dot/fallback',
        {'current_provider_id': 'gemini_live', 'request_text': 'suggest one improvement'},
    )

    assert response.status_code == 200
    body = response.json()
    gemini = next(item for item in body['alternatives'] if item['provider_id'] == 'gemini_live')
    assert gemini['configured'] is True
    assert gemini['usable_now'] is True
    assert 'present' not in response.text


def test_the_fallback_route_stops_on_a_reported_limit(api_client) -> None:
    client, csrf = api_client

    response = post(
        client,
        csrf,
        '/api/dot/fallback',
        {
            'current_provider_id': 'gemini_live',
            'limit_reported': True,
            'request_text': 'suggest one improvement',
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body['limit_reported'] is True
    assert body['stopped'] is True
    assert body['switching_requires_owner_approval'] is True


@pytest.mark.parametrize(
    'path,payload',
    [
        ('/api/dot/preview', {'link': LINK, 'unexpected': 'field'}),
        ('/api/dot/open', {'link': LINK, 'unexpected': 'field'}),
        ('/api/dot/reply', {'handoff_id': 'h1', 'text': 'hello', 'unexpected': 'field'}),
        ('/api/dot/fallback', {'unexpected': 'field'}),
    ],
)
def test_the_dot_routes_refuse_an_unknown_field(api_client, path, payload) -> None:
    client, csrf = api_client

    assert post(client, csrf, path, payload).status_code == 422


def test_dot_plugin_toggle_is_private_persistent_and_independent(api_client, app) -> None:
    client, csrf = api_client
    base = '/api/plugins'
    path = f'{base}/dot-handoff'

    def plugin_states(response):
        assert response.status_code == 200
        return {entry['id']: entry['enabled'] for entry in response.json()['plugins']}

    assert plugin_states(client.get(base)) == {'computer-use': True, 'dot-handoff': True}
    assert client.put(path, json={'enabled': False}).status_code == 403
    headers = {'X-Jarvis-CSRF': csrf}
    assert plugin_states(client.put(path, headers=headers, json={'enabled': False})) == {
        'computer-use': True, 'dot-handoff': False,
    }
    for endpoint, body in (
        ('preview', {'link': LINK, 'goal': 'Inspect fixture'}),
        ('open', {'link': LINK}),
        ('reply', {'handoff_id': 'fixture', 'text': 'Synthetic advice'}),
        ('fallback', {'current_provider_id': 'gemini_live'}),
    ):
        result = post(client, csrf, f'/api/dot/{endpoint}', body)
        assert result.status_code == 403
        assert result.json()['error_code'] == 'plugin_disabled'

    state_path = Path(app.root) / 'plugins.json'
    reloaded = BuiltInPlugins(state_path, app.control, app.orchestrator)
    assert {plugin['id']: plugin['enabled'] for plugin in reloaded.catalog()['plugins']} == {
        'computer-use': True, 'dot-handoff': False,
    }
    assert plugin_states(client.put(path, headers=headers, json={'enabled': True}))['dot-handoff'] is True
    assert post(client, csrf, '/api/dot/preview', {'link': LINK}).json()['sent'] is False


def test_upgrading_old_plugin_settings_preserves_computer_use_choice(app) -> None:
    state_path = Path(app.root) / 'plugins.json'
    state_path.write_text('{"computer_use": false}', encoding='utf-8')
    reloaded = BuiltInPlugins(state_path, app.control, app.orchestrator)
    assert {plugin['id']: plugin['enabled'] for plugin in reloaded.catalog()['plugins']} == {
        'computer-use': False, 'dot-handoff': True,
    }
