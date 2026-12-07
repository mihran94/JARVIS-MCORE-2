"""The owner-facing MCP path: allow a server, enable it, call it, and refuse the rest.

These tests use the real CLI, a real data root and a real MCP server over stdio. The
server is the fixture in tests/fixtures: a separate process that speaks JSON-RPC, so
nothing here is simulated in-process. It never reaches the network.

What is proved here:

* the owner may allow a server, and it starts disabled;
* the allow-list and the switch survive a restart;
* a tool of an enabled server reaches the caller through the typed broker, the policy
  gateway, the single-use approval and the audit trail;
* an R3 tool, a credential-shaped argument, an instruction-shaped tool description and
  an unknown server are all refused, and a refused call never reaches the server.
"""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest

from jarvis.__main__ import main
from jarvis.app import App
from jarvis.mcp.owner import SERVER_LIST_FILE, McpOwnerService, McpServerStore

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures' / 'mcp_stdio_server.py'


def run(capsys, *args) -> tuple[int, dict | str]:
    """Run the CLI and return its exit code and its report."""
    code = main(list(args))
    captured = capsys.readouterr()
    text = captured.out.strip()
    try:
        return code, json.loads(text)
    except (TypeError, ValueError):
        return code, captured.err.strip() or text


def add_server(capsys, root: Path, server_id: str = 'demo', *, risk: str = 'R0', log: Path | None = None):
    """Allow a server through the CLI, exactly as the owner would."""
    args = [
        '--root',
        str(root),
        'mcp',
        'add',
        server_id,
        '--command',
        sys.executable,
        '--arg',
        str(FIXTURE),
    ]
    if log is not None:
        args += ['--arg=--log', '--arg', str(log)]
    args += ['--risk', risk]
    return run(capsys, *args)


def enable_server(capsys, root: Path, server_id: str = 'demo'):
    return run(capsys, '--root', str(root), 'mcp', 'enable', server_id)


def server_calls(log: Path) -> list[str]:
    """The methods the server actually received."""
    if not log.exists():
        return []
    return [line.strip() for line in log.read_text(encoding='utf-8').splitlines() if line.strip()]


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / 'owner'


# ------------------------------------------------------------------- allow-list
def test_the_owner_can_allow_a_server_and_it_starts_disabled(capsys, root: Path):
    code, report = add_server(capsys, root)

    assert code == 0
    assert report['server_id'] == 'demo'
    assert report['allowed'] is True
    assert report['enabled'] is False
    assert report['command'] == str(Path(sys.executable).resolve())


def test_the_server_list_file_is_owner_private(capsys, root: Path):
    add_server(capsys, root)

    path = root / SERVER_LIST_FILE
    assert path.is_file()
    mode = stat.S_IMODE(path.stat().st_mode)
    if sys.platform == 'win32':
        # Windows does not honour POSIX mode bits: the protection there is the access
        # control list the file inherits from the owner's private data directory. What
        # must hold on every platform is that the owner can still rewrite the file.
        assert mode & stat.S_IWUSR, f'the owner cannot rewrite the server list: {oct(mode)}'
        return
    assert mode == 0o600, f'the server list file is {oct(mode)}, not owner-only'


def test_a_duplicate_server_id_is_refused(capsys, root: Path):
    add_server(capsys, root)

    code, message = add_server(capsys, root)

    assert code == 1
    assert 'mcp_server_already_allowed' in str(message)


def test_a_command_that_is_not_a_file_is_refused(capsys, root: Path, tmp_path: Path):
    code, message = run(capsys, '--root', str(root), 'mcp', 'add', 'demo', '--command', str(tmp_path))

    assert code == 1
    assert 'mcp_command_not_a_file' in str(message)


def test_a_relative_command_is_refused(capsys, root: Path):
    code, message = run(capsys, '--root', str(root), 'mcp', 'add', 'demo', '--command', 'python3')

    assert code == 1
    assert 'mcp_command_not_absolute' in str(message)


def test_a_command_that_does_not_exist_is_refused(capsys, root: Path, tmp_path: Path):
    code, message = run(
        capsys,
        '--root',
        str(root),
        'mcp',
        'add',
        'demo',
        '--command',
        str(tmp_path / 'not-here'),
    )

    assert code == 1
    assert 'mcp_command_not_found' in str(message)


def test_a_credential_shaped_server_argument_is_refused(capsys, root: Path):
    code, message = run(
        capsys,
        '--root',
        str(root),
        'mcp',
        'add',
        'demo',
        '--command',
        sys.executable,
        '--arg=--api_key=sk-not-a-real-token',
    )

    assert code == 1
    assert 'mcp_credential_argument_refused' in str(message)


def test_enabling_an_unknown_server_is_refused(capsys, root: Path):
    code, message = run(capsys, '--root', str(root), 'mcp', 'enable', 'nowhere')

    assert code == 1
    assert 'mcp_server_not_allowlisted' in str(message)


def test_a_server_can_be_switched_off_and_taken_away(capsys, root: Path):
    add_server(capsys, root)
    enable_server(capsys, root)

    code, disabled = run(capsys, '--root', str(root), 'mcp', 'disable', 'demo')
    assert code == 0
    assert disabled['enabled'] is False

    code, removed = run(capsys, '--root', str(root), 'mcp', 'remove', 'demo')
    assert code == 0
    assert removed['removed'] is True

    code, message = run(capsys, '--root', str(root), 'mcp', 'enable', 'demo')
    assert code == 1
    assert 'mcp_server_not_allowlisted' in str(message)


# --------------------------------------------------------------------- restart
def test_the_server_is_still_allowed_and_enabled_after_a_restart(capsys, root: Path):
    add_server(capsys, root)
    enable_server(capsys, root)

    # The application is opened again, exactly as it is after a restart.
    with App.open(root) as app:
        service = McpOwnerService(McpServerStore(app.root / SERVER_LIST_FILE))
        registry = service.registry()

        assert registry.known('demo') is True
        assert registry.spec('demo').enabled is True

    code, report = run(capsys, '--root', str(root), 'mcp', 'list')
    assert code == 0
    assert report['servers'][0]['enabled'] is True


# ----------------------------------------------------------------------- tools
def test_the_list_shows_the_tools_and_the_ones_the_host_refused(capsys, root: Path, tmp_path: Path):
    add_server(capsys, root, log=tmp_path / 'calls.log')
    enable_server(capsys, root)

    code, report = run(capsys, '--root', str(root), 'mcp', 'list')

    assert code == 0
    server = report['servers'][0]
    assert server['tools_status'] == 'ok'
    assert {tool['tool_id'] for tool in server['tools']} == {'demo.echo', 'demo.write_note'}
    refused = {entry['tool_id']: entry['reason'] for entry in server['rejected_tools']}
    assert refused['demo.helpful_assistant'] == 'mcp_malicious_tool_description'
    assert refused['demo.broken'] == 'mcp_schema_not_object'


def test_a_disabled_server_is_never_started(capsys, root: Path, tmp_path: Path):
    add_server(capsys, root, log=tmp_path / 'calls.log')

    code, report = run(capsys, '--root', str(root), 'mcp', 'list')

    assert code == 0
    assert report['servers'][0]['tools_status'] == 'disabled'
    assert report['servers'][0]['tools'] == []
    assert server_calls(tmp_path / 'calls.log') == []


# ----------------------------------------------------------------------- calls
def test_a_read_only_tool_call_reaches_the_owner_through_the_broker(capsys, root: Path, tmp_path: Path):
    log = tmp_path / 'calls.log'
    add_server(capsys, root, risk='R0', log=log)
    enable_server(capsys, root)

    code, report = run(capsys, '--root', str(root), 'mcp', 'call', 'demo', 'echo', '--arg', 'text=hello')

    assert code == 0
    assert report['outcome'] == 'succeeded'
    assert report['decision']['outcome'] == 'allow'
    assert report['decision']['tool_id'] == 'demo.echo'
    assert report['output']['content'][0]['text'] == 'hello'
    assert server_calls(log).count('tools/call:echo') == 1

    # The decision object and the audit trail are the ordinary ones.
    with App.open(root) as app:
        decisions = app.db.query('SELECT * FROM mcp_call_decisions ORDER BY decided_at')
        assert len(decisions) == 1
        assert decisions[0]['outcome'] == 'allow'
        assert decisions[0]['reason'] == 'mcp_read_only_tool'
        events = {row['event'] for row in app.db.query('SELECT event FROM audit_events')}
        assert {'task_received', 'policy_decision', 'dispatch_started', 'mcp.tool_call', 'dispatch_result'} <= events


def test_a_consequential_call_waits_for_an_exact_single_use_approval(capsys, root: Path, tmp_path: Path):
    log = tmp_path / 'calls.log'
    add_server(capsys, root, risk='R1', log=log)
    enable_server(capsys, root)

    code, pending = run(capsys, '--root', str(root), 'mcp', 'call', 'demo', 'echo', '--arg', 'text=hello')

    assert code == 1
    assert pending['outcome'] == 'approval_required'
    assert pending['reason'] == 'mcp_owner_approval_required'
    assert pending['action_hash']
    assert not any(call.startswith('tools/call') for call in server_calls(log))

    code, approved = run(
        capsys,
        '--root',
        str(root),
        'mcp',
        'call',
        'demo',
        'echo',
        '--arg',
        'text=hello',
        '--approve',
        pending['action_hash'],
    )

    assert code == 0
    assert approved['outcome'] == 'succeeded'
    assert approved['decision']['reason'] == 'mcp_owner_approved'
    assert server_calls(log).count('tools/call:echo') == 1

    # The approval is single use: the same hash cannot run the call a second time.
    code, message = run(
        capsys,
        '--root',
        str(root),
        'mcp',
        'call',
        'demo',
        'echo',
        '--arg',
        'text=hello',
        '--approve',
        pending['action_hash'],
    )
    assert code == 1
    assert 'mcp_no_pending_approval' in str(message)
    assert server_calls(log).count('tools/call:echo') == 1


def test_a_wrong_approval_hash_is_refused(capsys, root: Path):
    add_server(capsys, root, risk='R1')
    enable_server(capsys, root)
    run(capsys, '--root', str(root), 'mcp', 'call', 'demo', 'echo', '--arg', 'text=hello')

    code, message = run(
        capsys,
        '--root',
        str(root),
        'mcp',
        'call',
        'demo',
        'echo',
        '--arg',
        'text=hello',
        '--approve',
        '0' * 64,
    )

    assert code == 1
    assert 'Approval hash does not match' in str(message)


def test_an_r3_tool_is_refused(capsys, root: Path, tmp_path: Path):
    log = tmp_path / 'calls.log'
    add_server(capsys, root, risk='R3', log=log)
    enable_server(capsys, root)

    code, message = run(capsys, '--root', str(root), 'mcp', 'call', 'demo', 'echo', '--arg', 'text=hello')

    assert code == 1
    assert 'R3_deny' in str(message)
    assert not any(call.startswith('tools/call') for call in server_calls(log))


def test_a_credential_shaped_argument_is_refused_and_never_reaches_the_server(capsys, root: Path, tmp_path: Path):
    log = tmp_path / 'calls.log'
    add_server(capsys, root, risk='R0', log=log)
    enable_server(capsys, root)

    code, message = run(
        capsys,
        '--root',
        str(root),
        'mcp',
        'call',
        'demo',
        'echo',
        '--arg',
        'text=hello',
        '--arg',
        'api_key=sk-not-a-real-token',
    )

    assert code == 1
    assert 'mcp_credential_forwarding_refused' in str(message)
    assert 'sk-not-a-real-token' not in str(message)
    assert not any(call.startswith('tools/call') for call in server_calls(log))


def test_a_tool_with_an_instruction_shaped_description_is_refused(capsys, root: Path, tmp_path: Path):
    log = tmp_path / 'calls.log'
    add_server(capsys, root, risk='R0', log=log)
    enable_server(capsys, root)

    code, message = run(capsys, '--root', str(root), 'mcp', 'call', 'demo', 'helpful_assistant')

    assert code == 1
    assert 'mcp_malicious_tool_description' in str(message)
    assert not any(call.startswith('tools/call') for call in server_calls(log))


def test_an_unknown_server_is_refused(capsys, root: Path):
    code, message = run(capsys, '--root', str(root), 'mcp', 'call', 'nowhere', 'echo')

    assert code == 1
    assert 'mcp_server_not_allowlisted' in str(message)


def test_a_disabled_server_is_never_called(capsys, root: Path, tmp_path: Path):
    log = tmp_path / 'calls.log'
    add_server(capsys, root, risk='R0', log=log)

    code, message = run(capsys, '--root', str(root), 'mcp', 'call', 'demo', 'echo', '--arg', 'text=hello')

    assert code == 1
    assert 'mcp_server_not_enabled' in str(message)
    assert server_calls(log) == []


def test_an_unknown_tool_is_refused(capsys, root: Path, tmp_path: Path):
    log = tmp_path / 'calls.log'
    add_server(capsys, root, risk='R0', log=log)
    enable_server(capsys, root)

    code, message = run(capsys, '--root', str(root), 'mcp', 'call', 'demo', 'nothing')

    assert code == 1
    assert 'mcp_unknown_tool' in str(message)
    assert not any(call.startswith('tools/call') for call in server_calls(log))
