"""The mobile companion surface: remote task status and scoped, owner-only approvals."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.mobile import (
    MobileCompanion,
    MobileScope,
    MobileStore,
    PairingService,
    build_mobile_companion,
    capability_report,
)
from jarvis.storage.db import Database

CREATE_FILE_GOAL = 'create a file named notes with content "hello jarvis"'


@pytest.fixture
def mobile(app, tmp_path: Path):
    """A paired companion bound to the real orchestrator of the app fixture."""
    store = MobileStore(app.db)
    pairing = PairingService(store)
    companion = MobileCompanion(store=store, pairing=pairing, orchestrator=app.orchestrator, audit=app.audit)

    def pair(*scopes: MobileScope) -> dict[str, object]:
        request = pairing.request_pairing('phone', scopes=scopes or (MobileScope.READ_TASKS,))
        approved = pairing.approve_pairing(request.device_id, scopes=scopes or (MobileScope.READ_TASKS,))
        return pairing.complete_pairing(request.device_id, str(approved['code']))

    companion.pair = pair  # type: ignore[attr-defined]
    return companion


def test_the_device_sees_the_task_list(mobile) -> None:
    credential = mobile.pair(MobileScope.READ_TASKS)

    result = mobile.list_tasks(str(credential['device_id']), str(credential['device_token']))

    assert result['tasks'] == []
    assert 'server_time' in result


def test_the_device_sees_the_status_of_a_task(mobile) -> None:
    credential = mobile.pair(MobileScope.READ_TASKS)
    task = mobile.orchestrator.submit('check my pc status')

    result = mobile.task_status(str(credential['device_id']), str(credential['device_token']), task['task']['task_id'])

    assert result['task']['task_id'] == task['task']['task_id']
    assert result['task']['status'] == task['task']['status']


def test_a_device_without_the_read_scope_is_refused(mobile) -> None:
    credential = mobile.pair(MobileScope.REQUEST_TASK)

    with pytest.raises(Refused) as info:
        mobile.list_tasks(str(credential['device_id']), str(credential['device_token']))

    assert info.value.code == 'scope_not_granted'


def test_a_device_can_ask_for_a_task(mobile) -> None:
    credential = mobile.pair(MobileScope.REQUEST_TASK, MobileScope.READ_TASKS)

    result = mobile.request_task(str(credential['device_id']), str(credential['device_token']), 'check my pc status')

    assert result['task_id']
    assert result['status'] in {'PLANNED', 'QUEUED', 'WAITING_APPROVAL', 'RECEIVED'}


def test_a_device_without_the_request_scope_cannot_ask_for_a_task(mobile) -> None:
    credential = mobile.pair(MobileScope.READ_TASKS)

    with pytest.raises(Refused) as info:
        mobile.request_task(str(credential['device_id']), str(credential['device_token']), 'check my pc status')

    assert info.value.code == 'scope_not_granted'


def test_an_empty_goal_is_refused(mobile) -> None:
    credential = mobile.pair(MobileScope.REQUEST_TASK)

    with pytest.raises(Refused):
        mobile.request_task(str(credential['device_id']), str(credential['device_token']), '   ')


def test_a_device_never_approves_its_own_action(mobile) -> None:
    credential = mobile.pair(
        MobileScope.READ_TASKS,
        MobileScope.REQUEST_TASK,
        MobileScope.REQUEST_APPROVAL,
    )
    task = mobile.orchestrator.submit(CREATE_FILE_GOAL)
    action = next(item for item in task['actions'] if item['status'] == 'proposed')

    result = mobile.request_approval(
        str(credential['device_id']),
        str(credential['device_token']),
        task['task']['task_id'],
        action['action_id'],
    )

    assert result['approved'] is False
    assert result['status'] == 'owner_approval_required'
    after = mobile.orchestrator.get_task(task['task']['task_id'])
    still_proposed = next(item for item in after['actions'] if item['action_id'] == action['action_id'])
    assert still_proposed['status'] == 'proposed'
    assert still_proposed['approvals'] == []


def test_the_owner_can_still_approve_after_the_device_asked(mobile) -> None:
    credential = mobile.pair(
        MobileScope.READ_TASKS,
        MobileScope.REQUEST_TASK,
        MobileScope.REQUEST_APPROVAL,
    )
    task = mobile.orchestrator.submit(CREATE_FILE_GOAL)
    action = next(item for item in task['actions'] if item['status'] == 'proposed')
    mobile.request_approval(
        str(credential['device_id']),
        str(credential['device_token']),
        task['task']['task_id'],
        action['action_id'],
    )

    approved = mobile.orchestrator.approve_action(action['action_id'], action['action_hash'])

    assert approved['task']['status'] == 'QUEUED'


def test_requesting_approval_for_an_unknown_action_is_not_found(mobile) -> None:
    credential = mobile.pair(MobileScope.READ_TASKS, MobileScope.REQUEST_APPROVAL)
    task = mobile.orchestrator.submit(CREATE_FILE_GOAL)

    with pytest.raises(Exception) as info:
        mobile.request_approval(
            str(credential['device_id']),
            str(credential['device_token']),
            task['task']['task_id'],
            'act_unknown',
        )

    assert 'Unknown action' in str(info.value)


def test_requesting_approval_for_an_action_that_is_not_pending_is_refused(mobile) -> None:
    credential = mobile.pair(MobileScope.READ_TASKS, MobileScope.REQUEST_APPROVAL)
    task = mobile.orchestrator.submit('check my pc status')
    action = task['actions'][0]

    with pytest.raises(Refused) as info:
        mobile.request_approval(
            str(credential['device_id']),
            str(credential['device_token']),
            task['task']['task_id'],
            action['action_id'],
        )

    assert info.value.code == 'action_not_pending'


def test_the_device_status_is_reported_without_the_credential(mobile) -> None:
    credential = mobile.pair(MobileScope.READ_TASKS)

    result = mobile.device_status(str(credential['device_id']), str(credential['device_token']))

    assert result['device']['device_id'] == credential['device_id']
    assert 'token' not in result['device']
    assert 'token_fingerprint' not in result['device']


def test_the_capability_report_states_what_is_not_implemented(mobile) -> None:
    report = mobile.capability_report()

    assert report['features']['device_approvals'] == 'not_implemented'
    assert report['features']['scoped_approvals'] == 'owner_only'
    assert report['transport']['lan_exposure'] is False
    assert report['transport']['public_exposure'] is False
    assert report['packaging'] == 'none'


def test_the_companion_records_the_request_in_the_audit_log(mobile, app) -> None:
    credential = mobile.pair(MobileScope.REQUEST_TASK)

    mobile.request_task(str(credential['device_id']), str(credential['device_token']), 'check my pc status')

    events = [event['event'] for event in app.audit.recent(50)]
    assert 'mobile_task_requested' in events


def test_the_module_level_capability_report_is_static_without_a_companion() -> None:
    report = capability_report()

    assert report['status'] == 'available'
    assert report['features']['remote_task_status'] == 'not_configured'
    assert report['devices']['paired'] == 0
    assert report['packaging'] == 'none'


def test_the_mobile_factory_builds_a_working_companion(app) -> None:
    companion = build_mobile_companion(app.db, orchestrator=app.orchestrator, audit=app.audit)

    report = companion.capability_report()

    assert report['features']['remote_task_status'] == 'available'
    assert companion.pairing.devices() == []


def test_the_store_is_created_on_top_of_an_existing_database(app, tmp_path: Path) -> None:
    store = MobileStore(app.db)

    counts = store.counts()

    assert counts['paired'] == 0
    assert Database is not None
