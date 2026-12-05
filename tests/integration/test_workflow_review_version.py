"""A HUD review must approve the version that was actually displayed."""

import pytest

from jarvis.core.errors import Refused
from jarvis.memory.workflows import WorkflowStatus


def test_stale_review_cannot_approve_new_steps(api_client, app):
    client, csrf = api_client
    workflows = app.memory.workflows
    reviewed = workflows.propose(name='Report', steps=['Collect statistics'])
    current = workflows.publish_version(reviewed.workflow_id, steps=['Collect statistics', 'Save report'])
    response = client.post(
        f'/api/workflows/{reviewed.workflow_id}/approve',
        json={'owner_id': 'local-owner', 'expected_version': reviewed.version},
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 403
    assert response.json()['error_code'] == 'workflow_changed'
    assert workflows.get(reviewed.workflow_id).status is WorkflowStatus.CANDIDATE
    assert workflows.get(reviewed.workflow_id).version == current.version


def test_current_review_approves_the_displayed_revision(api_client, app):
    client, csrf = api_client
    reviewed = app.memory.workflows.propose(name='Report', steps=['Collect statistics'])
    response = client.post(
        f'/api/workflows/{reviewed.workflow_id}/approve',
        json={'owner_id': 'local-owner', 'expected_version': reviewed.version},
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 200
    assert response.json()['status'] == 'approved'


def test_revision_change_between_read_and_write_is_refused(app, monkeypatch):
    workflows = app.memory.workflows
    reviewed = workflows.propose(name='Report', steps=['Collect statistics'])
    original_get = workflows.get

    def concurrent_update(workflow_id):
        snapshot = original_get(workflow_id)
        with workflows.db.tx() as cursor:
            cursor.execute(
                'UPDATE memory_workflows SET version = version + 1 WHERE workflow_id = ?',
                (workflow_id,),
            )
        return snapshot

    monkeypatch.setattr(workflows, 'get', concurrent_update)
    with pytest.raises(Refused, match='changed'):
        workflows.approve(reviewed.workflow_id, owner_id='local-owner', expected_version=reviewed.version)
    assert original_get(reviewed.workflow_id).status is WorkflowStatus.CANDIDATE


@pytest.mark.parametrize('operation', ['reject', 'versions', 'delete'])
def test_stale_review_cannot_change_or_delete_new_content(api_client, app, operation):
    client, csrf = api_client
    workflows = app.memory.workflows
    reviewed = workflows.propose(name='Report', steps=['Collect statistics'])
    current = workflows.publish_version(reviewed.workflow_id, steps=['Collect statistics', 'Save report'])
    url = f'/api/workflows/{reviewed.workflow_id}'
    body = {'expected_version': reviewed.version}
    method = 'POST'
    if operation == 'delete':
        method = 'DELETE'
    else:
        url += f'/{operation}'
    response = client.request(method, url, json=body, headers={'X-Jarvis-CSRF': csrf})
    assert response.status_code == 403
    assert response.json()['error_code'] == 'workflow_changed'
    assert workflows.get(reviewed.workflow_id) == current
