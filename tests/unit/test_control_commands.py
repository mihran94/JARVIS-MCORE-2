"""Unit tests for the restricted command broker (CTRL-01).

The command broker is the only "shell" the control engine offers, so these tests are
mostly about what it refuses: anything outside the fixed table, anything that looks
like an injection, and any path that leaves the approved workspace.
"""

from __future__ import annotations

import subprocess
import time

import pytest

from jarvis.control.commands import (
    COMMAND_ALLOWLIST,
    MACHINE_SCOPE_APP_ID,
    ArgumentPolicy,
    CommandBroker,
    SimulatedCommandRunner,
    SubprocessCommandRunner,
    validate_command,
)
from jarvis.control.session import CONTROL_R2_TOOL_IDS
from jarvis.core.errors import Refused
from jarvis.tasks.models import ActionProposal, RiskLevel


def _machine_session(app):
    return app.control.sessions.start(
        allowed_apps=(MACHINE_SCOPE_APP_ID,),
        allowed_categories=('pointer',),
        ttl_seconds=120,
    )


def _run_typed(app, tool_id: str, typed_args: dict):
    """Submit one typed action, approve it exactly, and run it."""
    task = app.orchestrator.submit_typed_action(tool_id=tool_id, typed_args=typed_args)
    action = task['actions'][0]
    if action['status'] == 'proposed':
        task = app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    return app.orchestrator.run(task['task']['task_id'])


def _refusal(app, tool_id: str, typed_args: dict) -> str:
    """Run one typed action that is expected to be refused, and return the error code."""
    result = _run_typed(app, tool_id, typed_args)
    action = result['actions'][0]
    assert action['status'] == 'failed', action
    return action['result']['error_code']


# ------------------------------------------------------------------- the table
def test_the_allow_list_is_a_fixed_table_of_read_only_commands():
    programs = {item.program for item in COMMAND_ALLOWLIST}
    assert programs == {
        'ipconfig',
        'systeminfo',
        'tasklist',
        'ver',
        'whoami',
        'hostname',
        'where',
        'dir',
        'type',
    }
    for item in COMMAND_ALLOWLIST:
        assert item.summary
        assert item.policy in set(ArgumentPolicy)
        assert item.min_args <= item.max_args


def test_no_allow_listed_command_is_a_path_or_a_shell():
    for item in COMMAND_ALLOWLIST:
        assert '/' not in item.program
        assert item.program.islower()
        assert item.program.isalpha()


def test_an_unknown_program_is_refused(tmp_path):
    with pytest.raises(Refused) as excinfo:
        validate_command('powershell', (), tmp_path)
    assert excinfo.value.code == 'command_not_allowlisted'


def test_a_program_that_is_merely_close_to_an_allowed_one_is_refused(tmp_path):
    with pytest.raises(Refused) as excinfo:
        validate_command('ipconfig.exe', (), tmp_path)
    assert excinfo.value.code == 'command_not_allowlisted'

# ------------------------------------------------------------------- injection
@pytest.mark.parametrize(
    'argument',
    [
        '& whoami',
        '| net user',
        '> out.txt',
        '< in.txt',
        '; dir',
        'x`whoami`',
        '$(whoami)',
        '%COMSPEC%',
        'a&b',
        'dir /q',
        'a b\\\\server\\share',
        'CON',
        'NUL.txt',
        '..\\..\\windows\\system32',
    ],
)
def test_an_argument_that_looks_like_an_injection_is_refused(tmp_path, argument):
    with pytest.raises(Refused) as excinfo:
        validate_command('type', (argument,), tmp_path)
    assert excinfo.value.code in {
        'command_argument_rejected',
        'path_outside_workspace',
        'command_path_missing',
    }


def test_an_expansion_is_refused_before_the_command_is_even_selected(tmp_path):
    with pytest.raises(Refused) as excinfo:
        validate_command('ipconfig', ('%PATH%',), tmp_path)
    assert excinfo.value.code == 'command_argument_count'


def test_a_program_that_takes_no_argument_takes_none(tmp_path):
    assert validate_command('ipconfig', (), tmp_path) == ('ipconfig',)
    with pytest.raises(Refused) as excinfo:
        validate_command('ipconfig', ('/all',), tmp_path)
    assert excinfo.value.code == 'command_argument_count'


def test_where_only_accepts_an_executable_name(tmp_path):
    assert validate_command('where', ('notepad.exe',), tmp_path) == ('where', 'notepad.exe')
    with pytest.raises(Refused) as excinfo:
        validate_command('where', ('C:\\Windows\\notepad.exe',), tmp_path)
    assert excinfo.value.code == 'command_argument_rejected'


def test_a_path_argument_must_stay_inside_the_workspace(tmp_path):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    (workspace / 'notes.txt').write_text('hello', encoding='utf-8')
    outside = tmp_path / 'secret.txt'
    outside.write_text('secret', encoding='utf-8')

    assert validate_command('type', ('notes.txt',), workspace) == (
        'type',
        str(workspace / 'notes.txt'),
    )
    with pytest.raises(Refused) as excinfo:
        validate_command('type', (str(outside),), workspace)
    assert excinfo.value.code == 'path_outside_workspace'


def test_a_path_argument_must_exist(tmp_path):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    with pytest.raises(Refused) as excinfo:
        validate_command('type', ('missing.txt',), workspace)
    assert excinfo.value.code == 'command_path_missing'


def test_type_needs_a_file_and_dir_needs_a_directory(tmp_path):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    (workspace / 'notes.txt').write_text('hello', encoding='utf-8')

    with pytest.raises(Refused) as excinfo:
        validate_command('type', ('.',), workspace)
    assert excinfo.value.code == 'command_path_not_a_file'

    with pytest.raises(Refused) as excinfo:
        validate_command('dir', ('notes.txt',), workspace)
    assert excinfo.value.code == 'command_path_not_a_directory'


# --------------------------------------------------------------------- runner
def test_the_simulated_runner_never_starts_a_process(tmp_path):
    runner = SimulatedCommandRunner()
    result = runner.run(('ipconfig',), cwd=tmp_path, timeout_seconds=5)
    assert result.runner_id == 'simulated'
    assert result.exit_code == 0
    assert runner.calls == [('ipconfig',)]
    assert runner.working_directories == [str(tmp_path)]


def test_the_subprocess_runner_is_disabled_by_default(tmp_path):
    runner = SubprocessCommandRunner()
    assert runner.available() is False
    with pytest.raises(Refused) as excinfo:
        runner.run(('ipconfig',), cwd=tmp_path, timeout_seconds=5)
    assert excinfo.value.code == 'command_execution_not_authorised'


def test_the_subprocess_runner_never_uses_a_shell(tmp_path):
    """The runner passes an argument vector and never a command string."""
    recorded: dict[str, object] = {}

    class _FakeProcess:
        pid = 4242
        returncode = 0

        def communicate(self, timeout=None):
            recorded['timeout'] = timeout
            return b'ok', b''

    def _popen(argv, **kwargs):
        recorded['argv'] = argv
        recorded['kwargs'] = kwargs
        return _FakeProcess()

    runner = SubprocessCommandRunner(authorised=True, popen_factory=_popen)
    result = runner.run(('ipconfig',), cwd=tmp_path, timeout_seconds=5)
    assert recorded['argv'] == ['ipconfig']
    assert recorded['kwargs']['shell'] is False
    assert result.exit_code == 0
    assert result.stdout == 'ok'


def test_the_subprocess_runner_kills_the_process_tree_on_a_timeout(tmp_path):
    killed: list[int] = []

    class _FakeProcess:
        pid = 4242
        returncode = None

        def __init__(self):
            self.calls = 0

        def communicate(self, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise subprocess.TimeoutExpired(cmd=['ipconfig'], timeout=timeout)
            return b'partial', b''

    runner = SubprocessCommandRunner(
        authorised=True,
        popen_factory=lambda argv, **kwargs: _FakeProcess(),
        killer=killed.append,
    )
    result = runner.run(('ipconfig',), cwd=tmp_path, timeout_seconds=1)
    assert result.timed_out is True
    assert result.exit_code is None
    assert killed == [4242]


def test_the_subprocess_runner_truncates_a_huge_output(tmp_path):
    class _FakeProcess:
        pid = 1
        returncode = 0

        def communicate(self, timeout=None):
            return b'x' * 5000, b''

    runner = SubprocessCommandRunner(
        authorised=True,
        popen_factory=lambda argv, **kwargs: _FakeProcess(),
        max_output_bytes=100,
    )
    result = runner.run(('ipconfig',), cwd=tmp_path, timeout_seconds=5)
    assert result.truncated is True
    assert len(result.stdout) == 100


def test_the_broker_exposes_the_table_it_enforces():
    broker = CommandBroker(runner=SimulatedCommandRunner())
    assert broker.available() is True
    assert [item.program for item in broker.allowed_commands()] == [
        item.program for item in COMMAND_ALLOWLIST
    ]


# ----------------------------------------------------------------------- tool
def test_the_command_tool_needs_an_active_session(app):
    app.control.commands.set_runner(SimulatedCommandRunner())
    assert _refusal(app, 'control.command_run', {'command': 'ipconfig'}) == 'no_active_control_session'


def test_the_command_tool_needs_the_machine_scope_in_the_session(app):
    app.control.commands.set_runner(SimulatedCommandRunner())
    app.control.sessions.start(
        allowed_apps=('notepad',),
        allowed_categories=('pointer',),
        ttl_seconds=60,
    )
    code = _refusal(app, 'control.command_run', {'command': 'ipconfig'})
    assert code == 'machine_scope_not_in_session_scope'


def test_the_command_tool_runs_an_allow_listed_command(app):
    runner = SimulatedCommandRunner(outputs={'ipconfig': 'Windows IP Configuration'})
    app.control.commands.set_runner(runner)
    _machine_session(app)

    result = _run_typed(app, 'control.command_run', {'command': 'ipconfig'})
    action = result['actions'][0]
    assert action['status'] == 'succeeded', action
    assert action['result']['output']['argv'] == ['ipconfig']
    assert action['result']['output']['exit_code'] == 0
    assert runner.calls == [('ipconfig',)]
    assert runner.working_directories == [str(app.workspace)]

    records = action['evidence']
    assert records, 'the command must leave evidence'
    detail = records[0]['detail']
    assert 'ipconfig' in detail
    assert 'exit_code' in detail
    assert records[0]['checksum']


def test_the_command_tool_refuses_a_command_outside_the_table(app):
    runner = SimulatedCommandRunner()
    app.control.commands.set_runner(runner)
    _machine_session(app)

    code = _refusal(
        app, 'control.command_run', {'command': 'powershell', 'args': ['-enc', 'AAA']}
    )
    assert code == 'command_not_allowlisted'
    assert runner.calls == []


def test_the_command_tool_refuses_an_injection_before_anything_runs(app):
    runner = SimulatedCommandRunner()
    app.control.commands.set_runner(runner)
    _machine_session(app)

    code = _refusal(app, 'control.command_run', {'command': 'type', 'args': ['notes.txt & whoami']})
    assert code == 'command_argument_rejected'
    assert runner.calls == []


def test_the_command_tool_recovers_after_a_refusal(app):
    """A refused command leaves the session usable for a later, valid one."""
    runner = SimulatedCommandRunner(outputs={'ipconfig': 'ok'})
    app.control.commands.set_runner(runner)
    _machine_session(app)

    code = _refusal(app, 'control.command_run', {'command': 'del', 'args': ['C:\\Windows\\*']})
    assert code == 'command_not_allowlisted'

    result = _run_typed(app, 'control.command_run', {'command': 'ipconfig'})
    assert result['actions'][0]['status'] == 'succeeded'
    assert runner.calls == [('ipconfig',)]


def test_the_command_tool_counts_against_the_session_budget(app):
    app.control.commands.set_runner(SimulatedCommandRunner())
    session = _machine_session(app)
    before = session.actions_used
    _run_typed(app, 'control.command_run', {'command': 'ipconfig'})
    assert app.control.sessions.current().actions_used == before + 1


# --------------------------------------------------------------------- policy
def test_the_command_tool_is_never_granted_by_a_control_session(app):
    """R2 always needs an exact, single-use approval."""
    from jarvis.control.tools import scope_target_for

    _machine_session(app)
    typed_args = {'command': 'ipconfig'}
    scope = scope_target_for('control.command_run', typed_args)
    assert scope == f'app={MACHINE_SCOPE_APP_ID}'

    spec, _ = app.policy.registry.get('control.command_run')
    assert spec.risk is RiskLevel.R2
    proposal = ActionProposal(
        action_id='act_' + '0' * 32,
        task_id='tsk_' + '0' * 32,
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


def test_the_session_grant_never_covers_the_r2_control_tools(app):
    _machine_session(app)
    grant = app.control.sessions.grant()
    assert (
        grant.covers(
            tool_id='control.command_run',
            target=f'app={MACHINE_SCOPE_APP_ID}',
            effects=('run_allowlisted_command',),
        )
        is False
    )
    assert (
        grant.covers(
            tool_id='control.browser_download',
            target='app=chrome',
            effects=('download_file_to_workspace',),
        )
        is False
    )


def test_the_machine_scope_id_is_not_an_application_id(app):
    """The reserved scope must never collide with an installed program."""
    from jarvis.control.inventory import build_inventory

    ids = {item.app_id for item in build_inventory()}
    assert MACHINE_SCOPE_APP_ID not in ids


def test_an_exhausted_budget_refuses_the_command_before_it_runs(app):
    runner = SimulatedCommandRunner()
    app.control.commands.set_runner(runner)
    session = _machine_session(app)
    app.control.sessions._session = session.model_copy(update={'max_actions': 0})

    code = _refusal(app, 'control.command_run', {'command': 'ipconfig'})
    assert code == 'session_action_budget_exhausted'
    assert runner.calls == []

def test_a_link_inside_the_workspace_cannot_reach_a_file_outside_it(tmp_path):
    """Containment is lexical, so a link must never be followed out of the workspace."""
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    secret = tmp_path / 'secret.txt'
    secret.write_text('secret', encoding='utf-8')
    link = workspace / 'link.txt'
    try:
        link.symlink_to(secret)
    except (OSError, NotImplementedError):
        pytest.skip('this platform does not allow symlinks in the test workspace')

    with pytest.raises(Refused) as excinfo:
        validate_command('type', ('link.txt',), workspace)
    assert excinfo.value.code == 'command_argument_rejected'


def test_a_link_to_a_directory_is_refused_too(tmp_path):
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    link = workspace / 'linked'
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('this platform does not allow symlinks in the test workspace')

    with pytest.raises(Refused) as excinfo:
        validate_command('dir', ('linked',), workspace)
    assert excinfo.value.code == 'command_argument_rejected'
