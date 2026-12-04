"""Workspace containment: traversal, reserved names, reparse points and size ceilings."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.core.errors import UnsafePath
from jarvis.core.paths import MAX_FILE_BYTES, safe_new_file
from jarvis.tasks.models import TaskStatus
from support import make_dir_link, pending_actions, tamper_action


def test_planner_rejects_a_traversal_file_name(orchestrator):
    """The goal parser cannot be talked into a name containing a separator."""
    task = orchestrator.submit('create a file named ../../escape with content "x"')
    assert task['task']['status'] == TaskStatus.BLOCKED.value
    assert task['actions'] == []
    assert list(orchestrator.workspace.iterdir()) == []


def test_traversal_target_is_rejected_at_execution(orchestrator, app, report_task):
    pending = pending_actions(report_task)[0]
    escape = Path(orchestrator.workspace).parent / '..' / 'escape.json'
    tampered = tamper_action(app, pending['action_id'], target=str(escape))
    orchestrator.approve_action(tampered.action_id, tampered.action_hash)
    result = orchestrator.run(report_task['task']['task_id'])

    assert result['task']['status'] == TaskStatus.BLOCKED.value
    assert not escape.exists()


def test_absolute_target_on_another_location_is_rejected(orchestrator, app, report_task):
    pending = pending_actions(report_task)[0]
    elsewhere = Path('C:/Windows/Temp/jarvis-escape.json')
    tampered = tamper_action(app, pending['action_id'], target=str(elsewhere))
    orchestrator.approve_action(tampered.action_id, tampered.action_hash)
    orchestrator.run(report_task['task']['task_id'])
    assert not elsewhere.exists()


def test_reserved_device_name_is_rejected_before_approval(orchestrator):
    """Rejected at plan time, so no approval is ever requested for it.

    ``os.path.abspath`` maps ``...\\CON.txt`` to the device namespace ``\\\\.\\CON``, which
    is why the policy engine checks reserved names explicitly.
    """
    task = orchestrator.submit('create a file named CON with content "x"')
    assert task['task']['status'] == TaskStatus.BLOCKED.value
    assert task['task']['error_code'] == 'policy_denied'
    assert 'reserved_device_name' in task['task']['error_detail']
    assert all(a['status'] == 'cancelled' for a in task['actions'])
    assert list(orchestrator.workspace.iterdir()) == []


def test_reserved_device_name_is_rejected_by_the_path_helper(tmp_path: Path):
    from jarvis.core.paths import is_reserved_device_name

    assert is_reserved_device_name('CON.txt')
    assert is_reserved_device_name(tmp_path / 'nul')
    assert is_reserved_device_name('COM1.log')
    assert not is_reserved_device_name('notes.txt')
    assert not is_reserved_device_name('console.txt')


def test_trailing_dot_name_is_rejected(orchestrator):
    task = orchestrator.submit('create a file named notes. with content "x"')
    for action in pending_actions(task):
        task = orchestrator.approve_action(action['action_id'], action['action_hash'])
    result = orchestrator.run(task['task']['task_id'])
    assert result['task']['status'] == TaskStatus.FAILED.value
    assert list(orchestrator.workspace.iterdir()) == []


def test_junction_workspace_root_is_refused(tmp_path: Path):
    real = tmp_path / 'real'
    real.mkdir()
    link = tmp_path / 'link'
    if not make_dir_link(link, real):
        pytest.skip('directory link creation unavailable on this machine')
    with pytest.raises(UnsafePath):
        App.open(link)


def test_junction_below_the_data_root_is_refused(tmp_path: Path):
    with App.open(tmp_path / 'data') as app:
        target = tmp_path / 'elsewhere'
        target.mkdir()
        link = app.workspace / 'linked.txt'
        if not make_dir_link(link, target):
            pytest.skip('directory link creation unavailable on this machine')
        with pytest.raises(UnsafePath):
            safe_new_file(app.workspace, 'linked', '.txt')
        # The junction itself is still there; nothing was written through it.
        assert not any(target.iterdir())


def test_existing_destination_is_never_overwritten(orchestrator):
    task = orchestrator.submit('create a file named notes with content "first"')
    for action in pending_actions(task):
        task = orchestrator.approve_action(action['action_id'], action['action_hash'])
    orchestrator.run(task['task']['task_id'])

    second = orchestrator.submit('create a file named notes with content "second"')
    for action in pending_actions(second):
        second = orchestrator.approve_action(action['action_id'], action['action_hash'])
    result = orchestrator.run(second['task']['task_id'])

    assert result['task']['status'] == TaskStatus.FAILED.value
    assert (orchestrator.workspace / 'notes.txt').read_text(encoding='utf-8') == 'first'


def test_oversized_content_is_refused_without_writing(orchestrator):
    """The byte ceiling is enforced on the encoded payload, not the character count."""
    from jarvis.core.clock import monotonic
    from jarvis.core.errors import ToolFailed
    from jarvis.tools.base import ToolContext
    from jarvis.tools.workspace_file import WorkspaceFileArgs, WorkspaceFileTool

    tool = WorkspaceFileTool()
    ctx = ToolContext(
        action_id='act_' + '0' * 32,
        task_id='tsk_' + '0' * 32,
        workspace=orchestrator.workspace,
        data_root=orchestrator.workspace.parent,
        deadline_monotonic=monotonic() + 30,
        approved_target=None,
    )
    # 600_000 two-byte characters is under the character limit but over the byte ceiling.
    payload = 'é' * 600_000
    assert len(payload) < MAX_FILE_BYTES
    assert len(payload.encode('utf-8')) > MAX_FILE_BYTES
    with pytest.raises(ToolFailed):
        tool.run(WorkspaceFileArgs(name='huge', suffix='.txt', content=payload), ctx)
    assert not (orchestrator.workspace / 'huge.txt').exists()


def test_approved_path_must_equal_the_resolved_path(orchestrator):
    """A tool refuses to write anywhere other than the exact path the owner approved."""
    from jarvis.core.clock import monotonic
    from jarvis.core.errors import Refused
    from jarvis.tools.base import ToolContext
    from jarvis.tools.workspace_file import WorkspaceFileArgs, WorkspaceFileTool

    tool = WorkspaceFileTool()
    ctx = ToolContext(
        action_id='act_' + '0' * 32,
        task_id='tsk_' + '0' * 32,
        workspace=orchestrator.workspace,
        data_root=orchestrator.workspace.parent,
        deadline_monotonic=monotonic() + 30,
        approved_target=str(orchestrator.workspace / 'a-different-name.txt'),
    )
    with pytest.raises(Refused):
        tool.run(WorkspaceFileArgs(name='notes', suffix='.txt', content='x'), ctx)
    assert not (orchestrator.workspace / 'notes.txt').exists()
