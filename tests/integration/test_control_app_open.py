"""One fixed app through the real broker and approvals; no native launch."""

import pytest

from jarvis.control.models import ControlTarget
from jarvis.core.errors import InvalidState, UncertainEffect, ValidationFailed


class WindowsLaunchFixture:
    adapter_id = 'windows'

    def __init__(self, *, observed=True):
        self.launches = 0
        self.observed = observed

    def launch_notepad(self, check_dispatch, check_active):
        check_dispatch()
        self.launches += 1
        check_active()
        if not self.observed:
            raise UncertainEffect('dispatched, no verified window')
        return ControlTarget(
            target_id='observed-window', app_id='notepad', kind='window', pid=150, hwnd=30,
        )


def prepare(app, *, categories=('window',), apps=('notepad',), observed=True):
    fake = WindowsLaunchFixture(observed=observed)
    app.control.register(fake)
    app.control.sessions.start(allowed_apps=apps, allowed_categories=categories)
    return fake


def test_notepad_command_waits_for_exact_approval_then_verifies_once(app):
    fake = prepare(app)
    result = app.orchestrator.submit('Notepad open pannu')
    action = result['actions'][0]
    assert action['tool_id'] == 'control.app_open'
    assert action['status'] == 'proposed'
    assert fake.launches == 0
    app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    task_id = result['task']['task_id']
    result = app.orchestrator.run(task_id)
    assert result['actions'][0]['status'] == 'succeeded'
    with pytest.raises(InvalidState):
        app.orchestrator.run(task_id)
    assert fake.launches == 1


@pytest.mark.parametrize('bad_args', [
    {'app_id': 'powershell'}, {'app_id': 'notepad', 'args': ['anything']},
    {'app_id': 'notepad', 'executable': 'notepad.exe'},
])
def test_unreviewed_app_and_any_arguments_never_become_a_plan(app, bad_args):
    fake = prepare(app)
    with pytest.raises(ValidationFailed):
        app.orchestrator.submit_typed_action(tool_id='control.app_open', typed_args=bad_args)
    assert fake.launches == 0


@pytest.mark.parametrize(('apps', 'categories'), [(('chrome',), ('window',)), (('notepad',), ('text',))])
def test_exact_approval_does_not_override_session_scope(app, apps, categories):
    fake = prepare(app, apps=apps, categories=categories)
    result = app.orchestrator.submit('Open Notepad')
    action = result['actions'][0]
    app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'app_open_outside_scope'
    assert fake.launches == 0


def test_unobserved_launch_is_uncertain_and_never_replayed(app):
    fake = prepare(app, observed=False)
    result = app.orchestrator.submit('Notepad திற')
    action = result['actions'][0]
    app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    task_id = result['task']['task_id']
    result = app.orchestrator.run(task_id)
    assert result['actions'][0]['status'] == 'uncertain'
    with pytest.raises(InvalidState):
        app.orchestrator.run(task_id)
    assert fake.launches == 1


@pytest.mark.parametrize('bad_url', [
    'http://flow.google.com/',
    'https://flow.google.com.evil.example/',
    'https://flow.google.com/?redirect=elsewhere',
    'https://flow.google.com/project/../',
])
def test_flow_launch_rejects_noncanonical_destinations(app, bad_url):
    with pytest.raises(ValidationFailed):
        app.orchestrator.submit_typed_action(
            tool_id='control.app_open', typed_args={'app_id': 'chrome', 'flow_url': bad_url},
        )


@pytest.mark.parametrize('origin_granted', [False, True])
def test_flow_launch_needs_exact_approval_and_origin_scope(app, monkeypatch, origin_granted):
    url = 'https://flow.google.com/project/1d589b2d-db46-490e-ad03-b67fc9c3c201'
    fake = WindowsLaunchFixture()
    app.control.register(fake)
    app.control.sessions.start(
        allowed_apps=('chrome',), allowed_categories=('window',),
        allowed_origins=('https://flow.google.com',) if origin_granted else (),
    )
    opened = []

    def launch(destination, check_dispatch, check_active):
        check_dispatch()
        opened.append(destination)
        check_active()
        return ControlTarget(target_id='chrome-window', app_id='chrome', pid=150, hwnd=30, url=destination)

    monkeypatch.setattr(fake, 'launch_flow', launch, raising=False)
    initial = app.orchestrator.submit_typed_action(
        tool_id='control.app_open', typed_args={'app_id': 'chrome', 'flow_url': url},
    )
    action = initial['actions'][0]
    assert action['risk'] == 'R2' and action['status'] == 'proposed'
    assert action['typed_args']['flow_url'] == url and not opened
    app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    outcome = app.orchestrator.run(initial['task']['task_id'])['actions'][0]
    if origin_granted:
        assert outcome['status'] == 'succeeded' and opened == [url]
        assert outcome['result']['output']['target']['url'] == url
    else:
        assert outcome['result']['error_code'] == 'app_open_outside_scope' and not opened
