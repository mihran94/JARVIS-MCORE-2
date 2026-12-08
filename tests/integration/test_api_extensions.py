"""The new local API surface: adapters, setup, missions and workflows.

Every one of these routes is owner-facing state, so they sit behind the same
session cookie and CSRF header as the rest of the API, and a write is refused
without them.
"""

from __future__ import annotations

from support import REPORT_GOAL


def post(client, csrf, path, payload=None):
    return client.post(path, json=payload, headers={'X-Jarvis-CSRF': csrf})


# ------------------------------------------------------------------- adapters
def test_the_adapters_report_names_one_contract(api_client):
    client, _ = api_client
    response = client.get('/api/adapters')
    assert response.status_code == 200
    body = response.json()
    assert body['contract_version']
    assert body['count'] > 0
    families = set(body['families'])
    assert {'voice', 'provider', 'integration', 'control'} <= families
    for adapter in body['adapters']:
        assert adapter['identity']['contract_version'] == body['contract_version']
        assert adapter['health']['status']


# ---------------------------------------------------------------------- setup
def test_the_setup_guide_is_readable(api_client):
    client, _ = api_client
    response = client.get('/api/setup')
    assert response.status_code == 200
    body = response.json()
    assert body['counts']['total'] == len(body['steps'])
    for step in body['steps']:
        assert step['status']
        assert step['detail']


def test_news_refresh_is_owner_requested_and_preserves_cached_headlines(api_factory, monkeypatch):
    from jarvis.core.errors import Refused
    from jarvis.integrations.transports import NewsHttpTransport

    calls = []

    def headlines(self, *, limit):
        calls.append((self.feed_url, limit))
        if len(calls) > 1:
            raise Refused('Temporary feed failure')
        return [{'headline': 'Test world headline', 'source': 'BBC News', 'published_at': 10.0,
                 'url': 'https://www.bbc.com/news/test', 'summary': 'Unneeded summary'}]

    monkeypatch.setattr(NewsHttpTransport, 'list_headlines', headlines)
    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.get('/api/news').status_code == 401
    client, csrf = api_factory()
    assert client.get('/api/news').json() == {'items': [], 'updated_at': None}
    assert client.post('/api/news/refresh').status_code == 403
    assert calls == []
    refreshed = post(client, csrf, '/api/news/refresh')
    assert refreshed.status_code == 200
    assert refreshed.json()['items'][0]['headline'] == 'Test world headline'
    assert 'summary' not in refreshed.json()['items'][0]
    assert client.get('/api/news').json() == refreshed.json()
    assert calls == [('https://feeds.bbci.co.uk/news/world/rss.xml', 8)]
    assert post(client, csrf, '/api/news/refresh').status_code == 403
    assert client.get('/api/news').json() == refreshed.json()


def test_private_notes_are_owner_controlled_searchable_and_never_part_of_prompt_context(app, api_factory):
    ordinary = app.memory.remember('orchid planner context')
    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.get('/api/memory/notes').status_code == 401
    client, csrf = api_factory()
    payload = {'content': '  orchid குறிப்பு தமிழ்  '}
    assert client.post('/api/memory/notes', json=payload).status_code == 403
    assert post(client, csrf, '/api/memory/notes', {'content': '  '}).status_code == 422
    created = post(client, csrf, '/api/memory/notes', payload)
    assert created.status_code == 201
    note = created.json()
    assert note['content'] == 'orchid குறிப்பு தமிழ்'
    assert client.get('/api/memory/notes').json()['items'] == [note]
    search = post(client, csrf, '/api/memory/notes/search', {'query': 'குறிப்பு'})
    assert search.json()['items'] == [note]
    assert post(client, csrf, '/api/memory/notes/search', {'query': 'missing'}).json()['items'] == []
    context = app.memory.build_context('orchid')
    assert ordinary.memory_id in context.included_memory_ids
    assert note['memory_id'] not in context.included_memory_ids
    assert 'குறிப்பு' not in context.text
    headers = {'X-Jarvis-CSRF': csrf}
    assert client.put(f"/api/memory/notes/{ordinary.memory_id}", json=payload, headers=headers).status_code == 404
    path = f"/api/memory/notes/{note['memory_id']}"
    revised = client.put(path, json={'content': 'திருத்திய குறிப்பு'}, headers=headers)
    assert revised.json()['content'] == 'திருத்திய குறிப்பு'
    assert client.delete(path, headers=headers).json() == {'deleted': note['memory_id']}
    assert client.get('/api/memory/notes').json()['items'] == []


# ------------------------------------------------------------------- missions
def test_a_mission_is_created_tracked_and_completed(api_client):
    client, csrf = api_client

    created = post(
        client,
        csrf,
        '/api/missions',
        {'goal': 'prepare the weekly report', 'checkpoints': ['collect', 'write']},
    )
    assert created.status_code == 201
    mission = created.json()
    mission_id = mission['mission_id']
    assert mission['progress']['total'] == 2
    assert mission['ready_to_complete'] is False

    # The quality gate refuses a mission with an open checkpoint.
    blocked = post(client, csrf, f'/api/missions/{mission_id}/complete')
    assert blocked.status_code == 403
    assert blocked.json()['error_code'] == 'mission_quality_gate'

    for checkpoint in mission['checkpoints']:
        updated = post(
            client,
            csrf,
            f'/api/missions/{mission_id}/checkpoints/{checkpoint["checkpoint_id"]}',
            {'status': 'verified', 'evidence_count': 1},
        )
        assert updated.status_code == 200

    completed = post(client, csrf, f'/api/missions/{mission_id}/complete')
    assert completed.status_code == 200
    assert completed.json()['status'] == 'completed'
    assert completed.json()['progress']['percent'] == 100

    listed = client.get('/api/missions')
    assert listed.status_code == 200
    assert listed.json()['counts']['completed'] == 1


def test_a_mission_write_needs_the_csrf_header(api_client):
    client, _ = api_client
    response = client.post('/api/missions', json={'goal': 'x', 'checkpoints': ['y']})
    assert response.status_code == 403


# ------------------------------------------------------------------ workflows
def test_the_workflow_lifecycle_over_the_api(api_client):
    client, csrf = api_client

    created = post(
        client,
        csrf,
        '/api/workflows',
        {'name': 'weekly report', 'steps': ['collect', 'write']},
    )
    assert created.status_code == 201
    workflow = created.json()
    workflow_id = workflow['workflow_id']
    assert workflow['status'] == 'candidate'
    assert workflow['is_reusable'] is False

    approved = post(client, csrf, f'/api/workflows/{workflow_id}/approve', {'owner_id': 'local-owner'})
    assert approved.status_code == 200
    assert approved.json()['status'] == 'approved'

    published = post(
        client,
        csrf,
        f'/api/workflows/{workflow_id}/versions',
        {'steps': ['collect'], 'notes': 'the write step was dropped'},
    )
    assert published.status_code == 200
    assert published.json()['content_version'] == 2
    # An earlier approval does not cover the new steps.
    assert published.json()['status'] == 'candidate'

    versions = client.get(f'/api/workflows/{workflow_id}/versions')
    assert versions.status_code == 200
    assert [item['content_version'] for item in versions.json()['versions']] == [1, 2]

    listed = client.get('/api/workflows')
    assert listed.status_code == 200
    row = listed.json()['workflows'][0]
    assert row['awaiting_decision'] is True
    assert row['changes']['removed'] == ['write']

    disabled = post(client, csrf, f'/api/workflows/{workflow_id}/disable')
    assert disabled.status_code == 200
    assert disabled.json()['disabled'] is True
    assert disabled.json()['is_reusable'] is False

    enabled = post(client, csrf, f'/api/workflows/{workflow_id}/enable')
    assert enabled.status_code == 200
    assert enabled.json()['disabled'] is False

    deleted = client.request(
        'DELETE', f'/api/workflows/{workflow_id}', json={'owner_id': 'local-owner'},
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert deleted.status_code == 200
    assert client.get('/api/workflows').json()['workflows'] == []


def test_a_mission_can_be_linked_to_a_task(api_client):
    client, csrf = api_client
    task = post(client, csrf, '/api/tasks', {'goal': REPORT_GOAL})
    assert task.status_code == 201
    task_id = task.json()['task']['task_id']

    mission = post(
        client, csrf, '/api/missions', {'goal': 'report run', 'checkpoints': ['run the report']}
    ).json()
    linked = post(client, csrf, f'/api/missions/{mission["mission_id"]}/tasks/{task_id}')
    assert linked.status_code == 200
    assert linked.json()['task_ids'] == [task_id]


def test_workbench_projects_are_private_and_media_handoffs_are_bounded(app, api_factory):
    from pathlib import Path

    anonymous, _ = api_factory(authenticated=False)
    projects_endpoint = '/api/workbench/projects'
    media_endpoint = '/api/workbench/media'
    assert anonymous.get(projects_endpoint).status_code == 401
    client, csrf = api_factory()
    headers = {'X-Jarvis-CSRF': csrf}
    project = {'name': 'தமிழ் Project', 'folder': r'C:\Projects\Example', 'editor': 'vscode'}
    assert client.put(projects_endpoint, json=project).status_code == 403
    assert client.put(projects_endpoint, json={**project, 'folder': '//server/share'}, headers=headers).status_code == 422
    assert client.put(projects_endpoint, json=project, headers=headers).json() == {'projects': [project]}
    second, _ = api_factory()
    assert second.get(projects_endpoint).json() == {'projects': [project]}
    updated = {**project, 'name': 'தமிழ் PROJECT', 'editor': 'capcut'}
    assert client.put(projects_endpoint, json=updated, headers=headers).json() == {'projects': [updated]}
    assert client.delete(projects_endpoint, params={'name': project['name']}, headers=headers).json() == {'projects': []}

    payload = {'title': 'Tamil opening', 'target': 'capcut', 'timeline': '0 | 1.5 | வணக்கம்\n1.5 | 2 | தமிழ்'}
    assert client.post(media_endpoint, json=payload).status_code == 403
    for invalid_timing in ('0 | 2 | First\n1 | 4 | Overlap', '0 | inf | Infinite', '0 | 0.0001 | Too short'):
        assert post(client, csrf, media_endpoint, {**payload, 'timeline': invalid_timing}).status_code == 400
    assert not (app.workspace / 'editor-handoffs').exists()

    capcut = post(client, csrf, media_endpoint, payload)
    assert capcut.status_code == 201
    captions = Path(capcut.json()['path'])
    assert captions.is_relative_to(app.workspace)
    assert captions.read_text(encoding='utf-8') == (
        '1\n00:00:00,000 --> 00:00:01,500\nவணக்கம்\n\n2\n00:00:01,500 --> 00:00:02,000\nதமிழ்\n'
    )
    after_effects = post(client, csrf, media_endpoint, {**payload, 'target': 'aftereffects',
        'title': '"); app.quit(); //'})
    assert after_effects.status_code == 201
    script = Path(after_effects.json()['path']).read_text(encoding='utf-8')
    assert script.startswith('// JARVIS M-CORE caption handoff')
    assert r'"title": "\"); app.quit(); //"' in script
    assert 'comp.layers.addText(cue.text)' in script
    assert 'app.project.save(' not in script
    assert post(client, csrf, '/api/emergency-stop').status_code == 200
    assert post(client, csrf, media_endpoint, payload).status_code == 403


def test_coding_draft_stays_owner_scoped(api_factory, monkeypatch):
    from jarvis.voice.settings import ProviderSettingsService

    called = []

    def fixture(self, provider_id, message):
        called.append((provider_id, message))
        return {"status": "Draft received", "reply": "Draft only", "model": "fixture"}

    monkeypatch.setattr(ProviderSettingsService, "request_coding_draft", fixture)
    preview_endpoint = "/api/providers/minimax/coding-preview"
    endpoint = "/api/providers/minimax/coding-draft"
    data = {"message": "Rename the demo label"}
    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.post(preview_endpoint, json=data).status_code == 401
    client, csrf = api_factory()
    assert client.post(preview_endpoint, json=data).status_code == 403
    assert post(client, csrf, preview_endpoint, {"message": " "}).status_code == 422
    assert post(client, csrf, "/api/providers/gemini_live/coding-preview", data).status_code == 400
    assert called == []

    # The preview sends nothing and hands back the exact text and an approval id.
    preview = post(client, csrf, preview_endpoint, data)
    assert preview.status_code == 200
    body = preview.json()
    assert body["text"] == "Rename the demo label"
    assert body["sent"] is False
    assert called == []

    # Only the approval id authorises the send, and the provider is called once.
    approval = {"approval_id": body["approval_id"]}
    result = post(client, csrf, endpoint, approval)
    assert result.status_code == 200 and result.json()["reply"] == "Draft only"
    assert called == [("minimax", "Rename the demo label")]

    # The approval cannot be replayed.
    assert post(client, csrf, endpoint, approval).status_code == 403
    assert len(called) == 1

    assert post(client, csrf, "/api/emergency-stop").status_code == 200
    assert post(client, csrf, preview_endpoint, data).status_code == 409
    assert len(called) == 1
