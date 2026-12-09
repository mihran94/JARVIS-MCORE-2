"""The capture path: a screenshot the owner keeps, taken through the ordinary scope."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.control.models import ControlTarget


@pytest.fixture
def simulator(app):
    """One simulated foreground window and a session that covers it."""
    from jarvis.control.adapters.simulator import SimulatorAdapter

    adapter = SimulatorAdapter()
    adapter.add_window(app_id='notepad', title='Untitled - Notepad', process_name='notepad.exe')
    app.control.register(adapter)
    app.control.sessions.start(
        allowed_apps=('notepad',),
        allowed_categories=('window', 'keyboard', 'text'),
    )
    return adapter


def window_target(simulator) -> ControlTarget:
    window = simulator.windows[0]
    return ControlTarget(
        target_id=window.target_id,
        app_id=window.app_id,
        kind='window',
        pid=window.pid,
        hwnd=window.hwnd,
        window_title=window.title,
        process_name=window.process_name,
        foreground=True,
    )


def capture(app, simulator, *, label: str = 'capture', target=None):
    args = {
        'target': (target or window_target(simulator)).model_dump(mode='json'),
        'label': label,
        'adapter_id': 'simulator',
    }
    return app.orchestrator.submit_typed_action(tool_id='control.capture', typed_args=args)


def _run(app, simulator, **kwargs):
    result = capture(app, simulator, **kwargs)
    action = result['actions'][0]
    # A read-only capture is covered by the session grant, so the action may
    # already be approved; only a proposed one needs the owner's approval.
    if action['status'] == 'proposed':
        app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    return app.orchestrator.run(result['task']['task_id'])


def _capture_row(result):
    rows = [
        row for row in (result['actions'][0].get('evidence') or [])
        if row.get('kind') == 'control_capture'
    ]
    assert rows, 'the capture did not record its evidence'
    return rows[0]


def test_a_capture_saves_the_image_in_the_owner_workspace(app, simulator):
    result = _run(app, simulator)
    assert result['actions'][0]['status'] == 'succeeded'
    row = _capture_row(result)
    assert row['result'] == 'pass'
    assert row['checksum']

    saved = Path(app.workspace) / 'captures' / str(row['ref'])
    assert saved.is_file(), 'the capture was not saved in the owner workspace'
    assert saved.stat().st_size > 0
    assert saved.read_bytes()[:8] == b'\x89PNG\r\n\x1a\n', 'the saved file is not a PNG'


def test_the_capture_is_inside_the_permitted_workspace(app, simulator):
    result = _run(app, simulator, label='inside')
    row = _capture_row(result)
    saved = Path(app.workspace) / 'captures' / str(row['ref'])
    assert saved.is_file()
    assert saved.resolve().is_relative_to(Path(app.workspace).resolve())


def test_a_capture_without_a_session_is_refused(app, simulator):
    app.control.sessions.stop(reason='test')
    result = capture(app, simulator)
    action = result['actions'][0]
    if action['status'] == 'proposed':
        app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] != 'succeeded'


def test_a_capture_of_an_app_outside_the_session_is_refused(app, simulator):
    simulator.add_window(app_id='private-app', title='private', process_name='private.exe')
    other = simulator.windows[-1]
    target = ControlTarget(
        target_id=other.target_id,
        app_id=other.app_id,
        kind='window',
        pid=other.pid,
        hwnd=other.hwnd,
        window_title=other.title,
        process_name=other.process_name,
        foreground=True,
    )
    result = capture(app, simulator, target=target)
    action = result['actions'][0]
    if action['status'] == 'proposed':
        app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] != 'succeeded'


def test_capture_label_cannot_name_another_directory(app, simulator):
    from pydantic import ValidationError

    from jarvis.control.tools import CaptureArgs

    with pytest.raises(ValidationError):
        CaptureArgs(target=window_target(simulator), label='../outside')


def test_capture_storage_does_not_replace_an_existing_file(app, tmp_path):
    source = tmp_path / 'record.png'
    source.write_bytes(b'new')
    destination = Path(app.workspace) / 'captures' / source.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(b'existing')

    with pytest.raises(FileExistsError):
        app.control.store_capture({'path': str(source)})
    assert destination.read_bytes() == b'existing'
    assert source.read_bytes() == b'new'
