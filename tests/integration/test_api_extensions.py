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
