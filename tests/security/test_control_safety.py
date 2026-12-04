"""CTRL-01 input-safety regressions (roadmap section 11, "CTRL-01 input safety").

Every case here is a way the control engine could be talked into acting on the wrong
target, the wrong application, the wrong origin, or at the wrong moment. The engine must
refuse, and it must refuse at the policy layer rather than only at dispatch.
"""

from __future__ import annotations

import time

import pytest

from jarvis.control.models import (
    ControlAction,
    ControlActionKind,
    ControlCategory,
    ControlTarget,
)
from jarvis.control.session import ControlLease, ControlSessionManager
from jarvis.control.tools import scope_target_for
from jarvis.core.errors import Refused
from jarvis.tasks.models import ActionProposal, RiskLevel


@pytest.fixture
def session(app):
    return app.control.sessions.start(
        allowed_apps=('notepad', 'browser'),
        allowed_origins=('https://example.test',),
        # 'clipboard' is deliberately not granted, so the category check has something
        # to refuse.
        allowed_categories=('pointer', 'keyboard', 'text', 'window'),
        ttl_seconds=120,
    )


@pytest.fixture
def target(app):
    window = app.control.adapter('simulator').add_window(app_id='notepad', title='Untitled - Notepad')
    return ControlTarget(
        target_id=window.target_id,
        app_id='notepad',
        kind='window',
        pid=window.pid,
        hwnd=window.hwnd,
        geometry=window.geometry,
        dpi_scale=1.0,
        foreground=True,
    )


def _proposal(app, tool_id: str, typed_args: dict, scope: str) -> ActionProposal:
    spec, _ = app.policy.registry.get(tool_id)
    proposal = ActionProposal(
        action_id='act_' + '0' * 32,
        task_id='tsk_' + '0' * 32,
        seq=1,
        tool_id=tool_id,
        tool_version=spec.version,
        typed_args=typed_args,
        risk=spec.risk,
        target=scope,
        effects=tuple(spec.effects),
        estimated_cost=0.0,
        idempotency_key='k',
        expires_at=time.time() + 600,
    )
    proposal.action_hash = proposal.compute_hash()
    return proposal


# ------------------------------------------------------------------ scope
def test_an_empty_scope_allows_nothing(app):
    """A session with no declared applications must not widen control to every app."""
    from jarvis.control.models import ControlSession

    empty = ControlSession(
        session_id='ctl_x',
        owner_id='local-owner',
        created_at=time.time(),
        expires_at=time.time() + 60,
        max_actions=10,
        allowed_apps=(),
        allowed_origins=(),
        allowed_categories=(),
    )
    assert empty.covers_app('notepad') is False
    assert empty.covers_origin('https://example.test') is False
    assert empty.covers_category(ControlCategory.POINTER) is False


def test_a_session_must_declare_an_application_and_a_category(app):
    with pytest.raises(Refused):
        app.control.sessions.start(allowed_apps=(), allowed_categories=('pointer',))
    with pytest.raises(Refused):
        app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=())


def test_an_out_of_scope_application_is_refused(app, session, target):
    action = ControlAction(kind=ControlActionKind.CLICK, target=target, x=10, y=10)
    other = target.model_copy(update={'app_id': 'chrome'})
    decision = app.control.sessions.check_action(
        action.model_copy(update={'target': other}), require_observation=False
    )
    assert decision.granted is False
    assert decision.reason == 'app_not_in_session_scope'


def test_an_out_of_scope_category_is_refused(app, session, target):
    action = ControlAction(kind=ControlActionKind.CLIPBOARD_COPY, target=target)
    decision = app.control.sessions.check_action(action, require_observation=False)
    assert decision.granted is False
    assert decision.reason == 'category_not_in_session_scope'


def test_an_unapproved_origin_is_refused_at_the_policy_layer(app, session):
    """The destination origin must be inside the session scope, checked by the policy."""
    typed_args = {
        'target': {
            'target_id': 'tab_1',
            'app_id': 'browser',
            'kind': 'tab',
            'url': 'https://evil.test/page',
        },
        'url': 'https://evil.test/page',
    }
    scope = scope_target_for('control.browser_navigate', typed_args)
    assert 'origin=https://evil.test' in scope

    proposal = _proposal(app, 'control.browser_navigate', typed_args, scope)
    decision = app.policy.evaluate(
        proposal, stopped=False, ts=time.time(), grant=app.control.sessions.grant()
    )
    assert decision.outcome == 'require_approval'
    assert decision.reason == 'R1_require_approval'


def test_an_approved_origin_is_granted(app, session):
    typed_args = {
        'target': {
            'target_id': 'tab_1',
            'app_id': 'browser',
            'kind': 'tab',
            'url': 'https://example.test/page',
        },
        'url': 'https://example.test/page',
    }
    scope = scope_target_for('control.browser_navigate', typed_args)
    proposal = _proposal(app, 'control.browser_navigate', typed_args, scope)
    decision = app.policy.evaluate(
        proposal, stopped=False, ts=time.time(), grant=app.control.sessions.grant()
    )
    assert decision.outcome == 'allow'
    assert decision.reason == 'control_session_grant'


def test_a_submission_is_never_granted_by_a_session(app, session):
    """R2 consequences always need an exact, single-use approval."""
    typed_args = {
        'target': {'target_id': 'tab_1', 'app_id': 'browser', 'kind': 'tab', 'url': 'https://example.test/p'},
        'selector': '#submit',
    }
    scope = scope_target_for('control.browser_submit', typed_args)
    proposal = _proposal(app, 'control.browser_submit', typed_args, scope)
    assert proposal.risk is RiskLevel.R2
    decision = app.policy.evaluate(
        proposal, stopped=False, ts=time.time(), grant=app.control.sessions.grant()
    )
    assert decision.outcome == 'require_approval'
    assert decision.reason == 'R2_require_approval'


# ------------------------------------------------------------- observations
def test_a_stale_observation_is_refused(app, session, target):
    adapter = app.control.adapter('simulator')
    observation = adapter.observe(target)
    stale = observation.model_copy(update={'observed_at': time.time() - 3600})
    action = ControlAction(kind=ControlActionKind.CLICK, target=target, x=10, y=10)
    decision = app.control.sessions.check_action(action, observation=stale)
    assert decision.granted is False
    assert decision.reason == 'stale_observation'


def test_a_missing_observation_is_refused(app, session, target):
    action = ControlAction(kind=ControlActionKind.CLICK, target=target, x=10, y=10)
    decision = app.control.sessions.check_action(action, observation=None)
    assert decision.granted is False
    assert decision.reason == 'no_fresh_observation'


def test_a_target_identity_mismatch_is_refused(app, session, target):
    adapter = app.control.adapter('simulator')
    observation = adapter.observe(target)
    other = target.model_copy(update={'target_id': 'tgt_other'})
    action = ControlAction(kind=ControlActionKind.CLICK, target=other, x=10, y=10)
    decision = app.control.sessions.check_action(action, observation=observation)
    assert decision.granted is False
    assert decision.reason == 'target_identity_mismatch'


def test_a_process_mismatch_is_refused(app, session, target):
    adapter = app.control.adapter('simulator')
    observation = adapter.observe(target)
    other = target.model_copy(update={'pid': target.pid + 1})
    action = ControlAction(kind=ControlActionKind.CLICK, target=other, x=10, y=10)
    decision = app.control.sessions.check_action(action, observation=observation)
    assert decision.granted is False
    assert decision.reason == 'process_mismatch'


def test_a_window_handle_mismatch_is_refused(app, session, target):
    adapter = app.control.adapter('simulator')
    observation = adapter.observe(target)
    other = target.model_copy(update={'hwnd': (target.hwnd or 0) + 1})
    action = ControlAction(kind=ControlActionKind.CLICK, target=other, x=10, y=10)
    decision = app.control.sessions.check_action(action, observation=observation)
    assert decision.granted is False
    assert decision.reason == 'window_handle_mismatch'


def test_a_dpi_mismatch_is_refused(app, session, target):
    adapter = app.control.adapter('simulator')
    observation = adapter.observe(target)
    other = target.model_copy(update={'dpi_scale': 2.0})
    action = ControlAction(kind=ControlActionKind.CLICK, target=other, x=10, y=10)
    decision = app.control.sessions.check_action(action, observation=observation)
    assert decision.granted is False
    assert decision.reason == 'dpi_mismatch'


def test_a_window_that_is_not_foreground_is_refused(app, session, target):
    adapter = app.control.adapter('simulator')
    window = adapter.windows[0]
    window.foreground = False
    observation = adapter.observe(target)
    action = ControlAction(kind=ControlActionKind.CLICK, target=target, x=10, y=10)
    decision = app.control.sessions.check_action(action, observation=observation)
    assert decision.granted is False
    assert decision.reason == 'target_not_foreground'


# ------------------------------------------------------------------- runtime
def test_owner_interference_aborts_the_action(app, session, target):
    adapter = app.control.adapter('simulator')
    adapter.owner_interference = True
    observation = adapter.observe(target)
    action = ControlAction(kind=ControlActionKind.TYPE_TEXT, target=target, text='hello')
    outcome = app.control.execute(action, observation=observation)
    assert outcome.ok is False
    assert outcome.error_code == 'owner_intervened'
    assert adapter.typed_text == []


def test_emergency_stop_releases_keys_and_ends_the_session(app, session, target):
    adapter = app.control.adapter('simulator')
    action = ControlAction(
        kind=ControlActionKind.KEY_PRESS,
        target=target,
        keys=('ctrl',),
    )
    adapter.perform(action, adapter.observe(target))
    assert adapter.pressed

    report = app.control.emergency_stop(actor='owner')
    assert report['stopped'] is True
    assert adapter.pressed == []
    assert adapter.released_all is True
    assert app.control.sessions.current().state == 'stopped'


def test_the_desktop_lease_is_exclusive():
    lease = ControlLease()
    lease.acquire('ctl_one')
    with pytest.raises(Refused):
        lease.acquire('ctl_two')
    lease.release('ctl_one')
    lease.acquire('ctl_two')


def test_a_second_controller_cannot_hold_the_lease(app, session):
    """A second controller must not be able to drive the same desktop."""
    other = ControlSessionManager(lease=app.control.sessions.lease)
    with pytest.raises(Refused):
        other.start(allowed_apps=('notepad',), allowed_categories=('pointer',))


def test_the_action_budget_is_enforced(app, session, target):
    app.control.sessions._session = session.model_copy(update={'max_actions': 1})
    action = ControlAction(kind=ControlActionKind.CLICK, target=target, x=10, y=10)
    app.control.execute(action)
    decision = app.control.sessions.check_action(action, require_observation=False)
    assert decision.granted is False
    assert decision.reason == 'session_action_budget_exhausted'


def test_an_expired_session_refuses_actions(app, target):
    app.control.sessions.start(
        allowed_apps=('notepad',),
        allowed_categories=('pointer',),
        ttl_seconds=1,
    )
    app.control.sessions._session = app.control.sessions.current().model_copy(
        update={'expires_at': time.time() - 1}
    )
    action = ControlAction(kind=ControlActionKind.CLICK, target=target, x=10, y=10)
    decision = app.control.sessions.check_action(action, require_observation=False)
    assert decision.granted is False
    assert decision.reason == 'session_expired'


def test_observation_outside_a_session_is_refused(app, target):
    adapter = app.control.adapter('simulator')
    observation = adapter.observe(target)
    action = ControlAction(kind=ControlActionKind.OBSERVE, target=target)
    decision = app.control.sessions.check_action(action, observation=observation)
    assert decision.granted is False
    assert decision.reason == 'no_active_control_session'


# ----------------------------------------------------------------------- API
@pytest.mark.parametrize(
    'path',
    [
        '/api/control/session',
        '/api/control/session/stop',
        '/api/control/actions',
        '/api/control/emergency-stop',
        '/api/selfdev/run',
    ],
)
def test_new_post_routes_require_the_csrf_header(api_client, path):
    client, _ = api_client
    response = client.post(path, json={})
    assert response.status_code == 403
    assert response.json()['error_code'] == 'csrf_failed'


@pytest.mark.parametrize(
    'path',
    [
        '/api/control/session',
        '/api/control/actions',
        '/api/control/emergency-stop',
        '/api/selfdev/run',
    ],
)
def test_new_post_routes_reject_a_foreign_origin(api_client, path):
    client, csrf = api_client
    response = client.post(path, json={}, headers={'X-Jarvis-CSRF': csrf, 'Origin': 'http://evil.test'})
    assert response.status_code == 403
    assert response.json()['error_code'] == 'origin_not_allowed'


@pytest.mark.parametrize(
    'path',
    [
        '/api/control/session',
        '/api/control/actions',
        '/api/control/emergency-stop',
        '/api/selfdev/run',
    ],
)
def test_new_post_routes_reject_a_foreign_host(api_client, path):
    client, csrf = api_client
    response = client.post(
        path, json={}, headers={'X-Jarvis-CSRF': csrf, 'Host': 'jarvis.attacker.test'}
    )
    assert response.status_code == 403
    assert response.json()['error_code'] == 'host_not_allowed'


def test_control_status_is_readable_without_a_session(api_client):
    client, _ = api_client
    body = client.get('/api/control/status').json()
    assert body['controller_on'] is False
    assert 'simulator' in body['adapters']


def test_selfdev_status_reports_unauthorised_providers(api_client):
    client, _ = api_client
    body = client.get('/api/selfdev/status').json()
    statuses = {item['provider_id']: item['status'] for item in body['providers']}
    assert statuses['mock'] == 'mock'
    assert statuses['minimax'] == 'not_authorised'
    assert statuses['openai'] == 'not_authorised'


def test_selfdev_gaps_are_reported_from_the_traceability_map(api_client):
    client, _ = api_client
    body = client.get('/api/selfdev/gaps').json()
    ids = {gap['requirement_id'] for gap in body['gaps']}
    assert {'CORE-01', 'SEC-01', 'CTRL-01', 'DEV-SELF-01'} <= ids


def test_starting_a_control_session_over_http_succeeds(api_client):
    """A positive round trip: the handler body runs, not just the middleware."""
    client, csrf = api_client
    response = client.post(
        '/api/control/session',
        json={
            'allowed_apps': ['notepad'],
            'allowed_origins': [],
            'allowed_categories': ['pointer', 'text'],
            'ttl_seconds': 60,
        },
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 201, response.text
    session = response.json()
    assert session['state'] == 'active'
    assert session['allowed_apps'] == ['notepad']
    assert session['allowed_categories'] == ['pointer', 'text']
    assert session['lease_holder']

    status = client.get('/api/control/status').json()
    assert status['controller_on'] is True
    assert status['session']['session_id'] == session['session_id']

    stopped = client.post('/api/control/session/stop', headers={'X-Jarvis-CSRF': csrf})
    assert stopped.status_code == 200
    assert stopped.json()['state'] == 'stopped'


def test_a_control_session_without_scope_is_refused_over_http(api_client):
    client, csrf = api_client
    response = client.post(
        '/api/control/session',
        json={'allowed_apps': [], 'allowed_origins': [], 'allowed_categories': []},
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 403
    assert response.json()['error_code'] == 'control_session_refused'


def test_a_selfdev_run_with_an_unauthorised_provider_is_blocked(api_client):
    client, csrf = api_client
    response = client.post(
        '/api/selfdev/run',
        json={'provider_id': 'minimax', 'max_retries': 0},
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 200, response.text
    bundle = response.json()
    assert bundle['status'] == 'blocked'
    assert bundle['activated'] is False
    assert bundle['merged'] is False
