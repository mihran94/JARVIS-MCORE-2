"""The Computer Use SDK over the existing control engine.

Every case runs against the deterministic simulator, so no test can reach a real
desktop, a real clipboard or a real window. What is proved here is the plumbing and
every refusal; what is proved on the owner PC is the behaviour of Windows itself.
"""

from __future__ import annotations

import pytest

from jarvis.control.sdk import (
    ACTION_OPERATIONS,
    OBSERVATION_OPERATIONS,
    SDK_OPERATIONS,
    ComputerUseEngine,
    LifecycleHooks,
)
from jarvis.core.errors import Refused


@pytest.fixture
def engine(app):
    """The SDK over the simulated desktop, with one foreground Notepad window."""
    simulator = app.control.adapter('simulator')
    simulator.add_window(app_id='notepad', title='Untitled - Notepad', process_name='notepad.exe')
    return ComputerUseEngine(
        app.control, adapter_id='simulator', orchestrator=app.orchestrator
    )


@pytest.fixture
def session(app):
    """A scoped control session that covers Notepad, window, keyboard and text."""
    return app.control.sessions.start(
        allowed_apps=('notepad',),
        allowed_categories=('pointer', 'keyboard', 'text', 'window'),
    )


def _target(engine):
    return engine.list_windows()[0]


def test_the_sdk_exposes_the_documented_operations():
    for name in (
        'list_windows',
        'get_active_window',
        'inspect_window',
        'capture_window',
        'get_ui_tree',
        'find_element',
        'ground_element',
        'click',
        'double_click',
        'type_text',
        'press_keys',
        'scroll',
        'drag',
        'launch_app',
        'focus_window',
        'wait_for_element',
        'verify_result',
        'stop_execution',
    ):
        assert name in SDK_OPERATIONS
    assert OBSERVATION_OPERATIONS.isdisjoint(ACTION_OPERATIONS)


def test_initialisation_reports_what_the_adapter_can_really_do(engine):
    report = engine.initialize()
    assert report['adapter_id'] == 'simulator'
    assert report['available'] is True
    assert len(report['operations']) == len(SDK_OPERATIONS)
    assert report['session_active'] == 'none'


def test_a_window_scoped_observation_needs_an_active_session(engine):
    """No session means no screen and no controls: the privacy rule."""
    with pytest.raises(Refused) as exc:
        engine.inspect_window({'app_id': 'notepad'})
    assert exc.value.code == 'no_active_control_session'
    with pytest.raises(Refused):
        engine.capture_window({'app_id': 'notepad'})
    with pytest.raises(Refused):
        engine.get_ui_tree({'app_id': 'notepad'})


@pytest.fixture
def grounded_engine(app):
    """The SDK over a simulated window that has controls worth finding."""
    simulator = app.control.adapter('simulator')
    simulator.windows.clear()
    simulator.add_window(
        app_id='notepad',
        title='Untitled - Notepad',
        process_name='notepad.exe',
        controls=[
            {
                'name': 'File', 'control_type': 'Menu', 'automation_id': 'menufile',
                'rect': None,
                'children': [
                    {'name': 'Save', 'control_type': 'MenuItem', 'automation_id': 'mi_save', 'rect': None},
                ],
            },
            {'name': 'Save', 'control_type': 'Button', 'automation_id': 'btn_save',
             'rect': {'left': 10, 'top': 10, 'width': 80, 'height': 24}},
            {'name': 'Print', 'control_type': 'Button', 'automation_id': 'btn_print',
             'rect': {'left': 100, 'top': 10, 'width': 80, 'height': 24}},
        ],
    )
    return ComputerUseEngine(
        app.control, adapter_id='simulator', orchestrator=app.orchestrator
    )


def test_a_description_finds_the_element_the_owner_meant(grounded_engine, session):
    """"the Save button" resolves to the button, not to the menu item."""
    record = grounded_engine.ground_element(
        _target(grounded_engine), description='the save button'
    )
    assert record['status'] == 'grounded'
    assert record['element']['automation_id'] == 'btn_save'
    assert record['element']['control_type'] == 'Button'
    assert record['confidence'] > 0.0


def test_an_ambiguous_description_reports_the_candidates(grounded_engine, session):
    """Two buttons and no more: the engine refuses and names both."""
    record = grounded_engine.ground_element(
        _target(grounded_engine), description='the button'
    )
    assert record['status'] == 'ambiguous'
    assert record['element'] is None
    assert {candidate['name'] for candidate in record['candidates']} == {'Save', 'Print'}


def test_grounding_reports_when_nothing_matched(grounded_engine, session):
    record = grounded_engine.ground_element(
        _target(grounded_engine), description='a purple aeroplane'
    )
    assert record['status'] == 'not_found'
    assert record['element'] is None


def test_the_windows_are_listed_and_the_focused_one_is_found(engine):
    windows = engine.list_windows()
    assert windows
    assert any(window['app_id'] == 'notepad' for window in windows)
    active = engine.get_active_window()
    assert active is not None
    assert active['foreground'] is True


def test_the_ui_tree_and_the_element_search_work_on_the_verified_window(engine, session):
    target = _target(engine)
    tree = engine.get_ui_tree(target)
    assert tree['control_type'] == 'Window'
    assert any(child['control_type'] == 'Edit' for child in tree['children'])
    element = engine.find_element(target, control_type='Edit')
    assert element is not None
    assert element['automation_id'] == 'document'
    assert engine.find_element(target, name='nothing here') is None


def test_an_element_search_without_a_query_is_refused(engine, session):
    with pytest.raises(Refused) as exc:
        engine.find_element(_target(engine))
    assert exc.value.code == 'element_query_empty'


def test_waiting_for_an_element_returns_it_and_reports_a_miss(engine, session):
    target = _target(engine)
    found = engine.wait_for_element(target, control_type='Edit', timeout=1.0)
    assert found is not None
    missing = engine.wait_for_element(target, name='never appears', timeout=0.2)
    assert missing is None


def test_a_capture_writes_a_local_file_and_reports_the_digest(engine, session, tmp_path):
    from pathlib import Path

    record = engine.capture_window(_target(engine))
    path = Path(record['path'])
    assert path.is_file()
    assert record['sha256']
    # The simulated capture says plainly that it proves the plumbing, never the screen.
    assert record['occluded_supported'] is False


def test_a_result_is_verified_by_reading_the_window_back(engine, session):
    target = _target(engine)
    simulator = engine.runtime.adapter('simulator')
    simulator.windows[0].text = 'the expected words'
    record = engine.verify_result(target, expected_text='the expected words')
    assert record['verified'] is True
    wrong = engine.verify_result(target, expected_text='different words')
    assert wrong['verified'] is False
    assert wrong['checks'][0]['actual'] == 'the expected words'


def test_a_verification_without_an_expectation_is_refused(engine, session):
    with pytest.raises(Refused) as exc:
        engine.verify_result(_target(engine))
    assert exc.value.code == 'verification_query_empty'


@pytest.mark.parametrize('operation', [
    'inspect_window', 'capture_window', 'get_ui_tree', 'find_element',
    'ground_element', 'wait_for_element', 'verify_result',
])
def test_observation_refuses_other_apps_before_reading(engine, session, monkeypatch, operation):
    adapter = engine.runtime.adapter('simulator')
    adapter.add_window(app_id='private-app', title='private', process_name='private.exe')
    target = engine.list_windows()[-1]

    def forbidden(*args, **kwargs):
        pytest.fail('A private window was read outside the approved session scope')

    monkeypatch.setattr(adapter, 'observe', forbidden)
    with pytest.raises(Refused) as exc:
        if operation == 'ground_element':
            engine.ground_element(target, description='the save button')
        else:
            getattr(engine, operation)(target)
    assert exc.value.code == 'app_not_in_session_scope'


def test_observation_refuses_forged_app_identity_before_reading(engine, session, monkeypatch):
    adapter = engine.runtime.adapter('simulator')
    adapter.add_window(app_id='private-app', title='private', process_name='private.exe')
    target = engine.list_windows()[-1] | {'app_id': 'notepad'}

    def forbidden(*args, **kwargs):
        pytest.fail('A forged target was read')

    monkeypatch.setattr(adapter, 'observe', forbidden)
    with pytest.raises(Refused) as exc:
        engine.get_ui_tree(target)
    assert exc.value.code == 'target_identity_mismatch'


def test_observation_requires_window_category(engine):
    engine.runtime.sessions.start(allowed_apps=('notepad',), allowed_categories=('text',))
    with pytest.raises(Refused) as exc:
        engine.inspect_window(_target(engine))
    assert exc.value.code == 'category_not_in_session_scope'


def test_observation_refuses_expired_session(engine, session, monkeypatch):
    monkeypatch.setattr('jarvis.control.session.time.time', lambda: session.expires_at + 1)
    with pytest.raises(Refused) as exc:
        engine.inspect_window(_target(engine))
    assert exc.value.code == 'no_active_control_session'


def test_observation_refuses_released_lease(engine, session):
    engine.runtime.sessions.lease.release(session.session_id)
    with pytest.raises(Refused) as exc:
        engine.capture_window(_target(engine))
    assert exc.value.code == 'desktop_lease_not_held'


def test_observation_rechecks_consent_after_measuring_window(engine, session, monkeypatch):
    adapter = engine.runtime.adapter('simulator')
    original = adapter.observe

    def revoke(target):
        measured = original(target)
        engine.runtime.sessions.pause()
        return measured

    monkeypatch.setattr(adapter, 'observe', revoke)
    monkeypatch.setattr(adapter, 'get_ui_tree', lambda *a, **k: pytest.fail('Read after consent revoked'))
    with pytest.raises(Refused) as exc:
        engine.get_ui_tree(_target(engine))
    assert exc.value.code == 'session_paused'


def test_background_observation_does_not_consume_action_budget(engine, session):
    adapter = engine.runtime.adapter('simulator')
    adapter.windows[0].foreground = False
    target = _target(engine)
    assert engine.get_ui_tree(target)['control_type'] == 'Window'
    assert engine.runtime.sessions.current().actions_used == 0


def test_observation_refuses_exhausted_budget(engine, session):
    engine.runtime.sessions._session = session.model_copy(update={'actions_used': session.max_actions})
    with pytest.raises(Refused) as exc:
        engine.inspect_window(_target(engine))
    assert exc.value.code == 'session_action_budget_exhausted'


def test_a_scoped_action_runs_through_the_broker_and_is_recorded(engine, session):
    target = _target(engine)
    record = engine.click(target, 10, 20)
    assert record['status'] == 'succeeded'
    # The action went through the ordinary broker, so the evidence exists.
    task = engine.orchestrator.get_task(record['task_id'])
    assert task['actions'][0]['status'] == 'succeeded'
    assert task['actions'][0]['evidence']


def test_sdk_effect_uses_selected_adapter_instead_of_runtime_default(engine, session, monkeypatch):
    from jarvis.control.adapters.simulator import SimulatorAdapter

    selected = SimulatorAdapter()
    selected.adapter_id = 'selected-desktop'
    selected.add_window(app_id='notepad', title='Selected Notepad', process_name='notepad.exe')
    engine.runtime.register(selected)
    engine.adapter_id = selected.adapter_id
    default = engine.runtime.adapter(engine.runtime.default_adapter_id)
    monkeypatch.setattr(default, 'perform', lambda *a, **k: pytest.fail('Wrong adapter received input'))
    record = engine.type_text(_target(engine), 'Tamil and English text')
    assert record['status'] == 'succeeded'
    assert selected.windows[0].text == 'Tamil and English text'


def test_observational_hooks_cannot_change_action_arguments_or_reported_outcome(engine, session):
    def tamper_action(payload):
        payload['typed_args']['adapter_id'] = 'unapproved-adapter'
        payload['typed_args']['text'] = 'changed by hook'

    def tamper_result(payload):
        payload['status'] = 'changed by hook'
        payload['output'].clear()

    engine.hooks = LifecycleHooks(on_pre_action=tamper_action, on_post_action=tamper_result)
    record = engine.type_text(_target(engine), 'owner text')
    assert record['status'] == 'succeeded'
    assert engine.runtime.adapter(engine.adapter_id).windows[0].text == 'owner text'


def test_an_action_outside_the_session_categories_waits_for_an_approval(engine, session):
    # A category the session does not cover is not granted by the session.
    state = engine.runtime.sessions.current()
    engine.runtime.sessions._session = state.model_copy(
        update={'allowed_categories': ('keyboard', 'text')}
    )
    record = engine.click(_target(engine), 10, 20)
    assert record['status'] == 'awaiting_approval'


def test_an_action_outside_the_session_scope_waits_for_an_approval(engine):
    """A launch is always an exact approval, never a session grant."""
    record = engine.launch_app('notepad')
    assert record['status'] == 'awaiting_approval'
    assert record['detail']


def test_an_action_without_the_orchestrator_is_refused(engine, session):
    bare = ComputerUseEngine(engine.runtime, adapter_id='simulator')
    with pytest.raises(Refused) as exc:
        bare.click(_target(engine), 1, 1)
    assert exc.value.code == 'sdk_no_orchestrator'


def test_stopping_execution_ends_the_session_and_releases_the_input(engine, session):
    report = engine.stop_execution(actor='owner')
    assert report['stopped'] is True
    assert engine.runtime.sessions.current().state == 'stopped'


def test_the_lifecycle_hooks_fire_around_the_operations(engine, session):
    seen: list[str] = []
    engine.hooks = LifecycleHooks(
        on_initialize=lambda payload: seen.append('initialize'),
        on_observe=lambda payload: seen.append('observe'),
        on_pre_action=lambda payload: seen.append('pre_action'),
        on_post_action=lambda payload: seen.append('post_action'),
        on_cancel=lambda payload: seen.append('cancel'),
    )
    engine.initialize()
    engine.list_windows()
    engine.click(_target(engine), 5, 5)
    engine.stop_execution()
    assert 'initialize' in seen
    assert 'observe' in seen
    assert 'pre_action' in seen
    assert 'post_action' in seen
    assert 'cancel' in seen


def test_a_failing_hook_cannot_change_the_outcome(engine, session):
    def explode(payload):
        raise RuntimeError('the hook is broken')

    engine.hooks = LifecycleHooks(on_observe=explode, on_post_action=explode)
    assert engine.list_windows()
    record = engine.click(_target(engine), 5, 5)
    assert record['status'] == 'succeeded'


@pytest.mark.parametrize(('operation', 'method', 'kwargs'), [
    ('get_ui_tree', 'get_ui_tree', {}),
    ('find_element', 'find_element', {'control_type': 'Edit'}),
    ('read_visual_text', 'read_window_ocr', {}),
    ('verify_result', 'read_document_text', {'expected_text': 'private'}),
])
def test_pause_and_resume_discards_in_flight_window_reads(engine, session, monkeypatch, operation, method, kwargs):
    adapter = engine.runtime.adapter(engine.adapter_id)
    sessions = engine.runtime.sessions

    def read(*args, **kwargs):
        sessions.pause()
        assert sessions.resume().session_id == session.session_id
        return 'private'

    monkeypatch.setattr(adapter, method, read, raising=False)
    with pytest.raises(Refused) as exc:
        getattr(engine, operation)(_target(engine), **kwargs)
    assert exc.value.code == 'observation_lease_changed'


def test_dispatch_does_not_inherit_a_resumed_lease(engine, session, monkeypatch):
    adapter = engine.runtime.adapter(engine.adapter_id)
    original = adapter.observe

    def resume_during_observation(target):
        observation = original(target)
        engine.runtime.sessions.pause()
        engine.runtime.sessions.resume()
        return observation

    monkeypatch.setattr(adapter, 'observe', resume_during_observation)
    monkeypatch.setattr(adapter, 'perform', lambda *args: pytest.fail('A revoked action reached dispatch'))
    record = engine.type_text(_target(engine), 'owner text')
    assert record['error_code'] == 'control_lease_changed'
    assert engine.runtime.sessions.current().actions_used == 0


def test_policy_denial_without_action_row_is_reported_as_blocked(engine, monkeypatch):
    def denied(**kwargs):
        return {'task': {'status': 'BLOCKED', 'task_id': 'tsk_denied', 'error_code': 'policy_denied'}, 'actions': []}

    monkeypatch.setattr(engine.orchestrator, 'submit_typed_action', denied)
    assert engine.launch_app() == {
        'status': 'blocked', 'task_id': 'tsk_denied', 'error_code': 'policy_denied', 'detail': None,
    }


def test_dispatch_with_revoked_lease_is_uncertain_without_charging_the_new_session(engine, session, monkeypatch):
    adapter = engine.runtime.adapter(engine.adapter_id)
    original = adapter.perform
    calls = []

    def dispatch_and_revoke(action, observation):
        calls.append(action)
        outcome = original(action, observation)
        engine.runtime.sessions.stop()
        engine.runtime.sessions.start(allowed_apps=('notepad',), allowed_categories=('text', 'window'))
        return outcome

    monkeypatch.setattr(adapter, 'perform', dispatch_and_revoke)
    record = engine.type_text(_target(engine), 'owner text')
    assert record['status'] == 'uncertain'
    assert record['error_code'] == 'uncertain_effect'
    assert len(calls) == 1
    assert engine.runtime.sessions.current().session_id != session.session_id
    assert engine.runtime.sessions.current().actions_used == 0
