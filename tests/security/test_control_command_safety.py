"""Security regressions for the restricted command broker (CTRL-01).

Every case here is a way the command broker could be talked into running something
other than an allow-listed, injection-free, workspace-confined command. The broker
must refuse, and it must refuse before any process would exist.
"""

from __future__ import annotations

import time

import pytest

from jarvis.control.commands import MACHINE_SCOPE_APP_ID, SimulatedCommandRunner
from jarvis.control.session import CONTROL_R2_TOOL_IDS
from jarvis.core.errors import Refused
from jarvis.tasks.models import ActionProposal, RiskLevel


def _session(app, apps=(MACHINE_SCOPE_APP_ID,)):
    return app.control.sessions.start(
        allowed_apps=apps,
        allowed_categories=('pointer',),
        ttl_seconds=120,
    )


def _run_typed(app, tool_id: str, typed_args: dict):
    task = app.orchestrator.submit_typed_action(tool_id=tool_id, typed_args=typed_args)
    action = task['actions'][0]
    if action['status'] == 'proposed':
        task = app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    return app.orchestrator.run(task['task']['task_id'])


def _error_code(app, tool_id: str, typed_args: dict) -> str:
    result = _run_typed(app, tool_id, typed_args)
    action = result['actions'][0]
    assert action['status'] == 'failed', action
    return action['result']['error_code']


def test_the_command_tool_is_registered_as_r2(app):
    spec, _ = app.policy.registry.get('control.command_run')
    assert spec.risk is RiskLevel.R2
    assert spec.effects == ('run_allowlisted_command',)


def test_a_control_session_can_never_approve_a_command(app):
    """R2 consequences always need an exact, single-use approval."""
    from jarvis.control.tools import scope_target_for

    _session(app)
    typed_args = {'command': 'ipconfig'}
    scope = scope_target_for('control.command_run', typed_args)
    spec, _ = app.policy.registry.get('control.command_run')
    proposal = ActionProposal(
        action_id='act_' + '1' * 32,
        task_id='tsk_' + '1' * 32,
        seq=1,
        tool_id='control.command_run',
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
    decision = app.policy.evaluate(
        proposal, stopped=False, ts=time.time(), grant=app.control.sessions.grant()
    )
    assert decision.outcome == 'require_approval'
    assert decision.reason == 'R2_require_approval'
    assert 'control.command_run' in CONTROL_R2_TOOL_IDS


@pytest.mark.parametrize(
    'typed_args',
    [
        {'command': 'powershell', 'args': ['-enc', 'SQBuAHYAbwBlAGMA']},
        {'command': 'cmd', 'args': ['/c', 'dir']},
        {'command': 'ipconfig', 'args': ['& whoami']},
        {'command': 'ipconfig', 'args': ['| net user']},
        {'command': 'ipconfig', 'args': ['> C:\\Windows\\out.txt']},
        {'command': 'ipconfig', 'args': ['; del notes.txt']},
        {'command': 'ipconfig', 'args': ['$(whoami)']},
        {'command': 'ipconfig', 'args': ['%COMSPEC%']},
        {'command': 'ipconfig', 'args': ['`whoami`']},
        {'command': 'ipconfig', 'args': ['\\\\server\\share']},
        {'command': 'type', 'args': ['C:\\Windows\\win.ini']},
        {'command': 'type', 'args': ['..\\..\\etc\\passwd']},
    ],
)
def test_a_command_that_is_not_allow_listed_never_runs(app, typed_args):
    runner = SimulatedCommandRunner()
    app.control.commands.set_runner(runner)
    _session(app)

    code = _error_code(app, 'control.command_run', typed_args)
    assert code in {
        'command_not_allowlisted',
        'command_argument_count',
        'command_argument_rejected',
        'path_outside_workspace',
        'command_path_missing',
    }
    assert runner.calls == []


def test_a_session_for_another_application_does_not_authorise_a_command(app):
    runner = SimulatedCommandRunner()
    app.control.commands.set_runner(runner)
    _session(app, apps=('notepad',))

    code = _error_code(app, 'control.command_run', {'command': 'ipconfig'})
    assert code == 'machine_scope_not_in_session_scope'
    assert runner.calls == []


def test_no_session_means_no_command(app):
    runner = SimulatedCommandRunner()
    app.control.commands.set_runner(runner)
    code = _error_code(app, 'control.command_run', {'command': 'ipconfig'})
    assert code == 'no_active_control_session'
    assert runner.calls == []


def test_the_emergency_stop_refuses_further_commands(app):
    runner = SimulatedCommandRunner()
    app.control.commands.set_runner(runner)
    _session(app)
    app.control.emergency_stop(actor='owner')

    code = _error_code(app, 'control.command_run', {'command': 'ipconfig'})
    assert code == 'no_active_control_session'
    assert runner.calls == []


def test_the_command_tool_is_not_the_default_command_runner(app):
    """The default wiring cannot execute anything until it is authorised."""
    from jarvis.control.commands import SubprocessCommandRunner

    runner = app.control.commands.runner
    assert isinstance(runner, SubprocessCommandRunner)
    assert runner.available() is False
    assert app.control.capability_report()['command_broker']['available'] is False


def test_the_arguments_schema_forbids_unknown_fields(app):
    """A model cannot smuggle an extra field into a command."""
    from pydantic import ValidationError

    from jarvis.control.tools import CommandRunArgs

    with pytest.raises(ValidationError):
        CommandRunArgs.model_validate({'command': 'ipconfig', 'shell': True})
    with pytest.raises(ValidationError):
        CommandRunArgs.model_validate({'command': 'ipconfig', 'cwd': 'C:\\Windows'})


def test_the_command_tool_cannot_write_a_file(app):
    """The command tool declares no file effect, so the policy layer expects none."""
    spec, _ = app.policy.registry.get('control.command_run')
    assert spec.writes_file is False


def test_an_unapproved_tool_cannot_be_reached_by_name(app):
    """Only registered tools exist; an unregistered id is refused outright."""
    assert app.policy.registry.known('control.command_shell') is False
    with pytest.raises(Refused):
        app.policy.registry.get('control.command_shell')

def test_the_command_tool_is_reachable_through_the_existing_control_route(api_client):
    """The app needs no new route: the existing typed-action endpoint carries it."""
    client, csrf = api_client
    response = client.post(
        '/api/control/actions',
        json={'tool_id': 'control.command_run', 'typed_args': {'command': 'ipconfig'}},
        headers={'X-Jarvis-CSRF': csrf},
    )
    assert response.status_code == 201, response.text
    task = response.json()
    action = task['actions'][0]
    assert action['tool_id'] == 'control.command_run'
    assert action['risk'] == 'R2'
    assert action['status'] == 'proposed'
    assert task['task']['status'] == 'WAITING_APPROVAL'
    assert action['target'] == 'app=jarvis.machine'

def test_the_control_status_route_publishes_the_new_capabilities(api_client):
    client, _ = api_client
    body = client.get('/api/control/status').json()
    assert body['command_broker']['scope_app_id'] == 'jarvis.machine'
    assert body['command_broker']['available'] is False
    assert body['downloads']['transport'] == 'disabled'
    assert {row['engine'] for row in body['browsers']['engines']} == {
        'chromium',
        'chrome',
        'msedge',
        'firefox',
    }
    assert body['applications']
