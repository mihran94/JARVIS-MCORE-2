"""The control adapters exercise the actual python -m jarvis CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def invoke(root: Path, *args: str, raw: bytes = b'') -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, '-m', 'jarvis', '--root', str(root), 'control', *args],
        input=raw,
        capture_output=True,
        check=False,
        timeout=20,
    )


def test_known_status_only_does_not_create_database(tmp_path):
    root = tmp_path / 'not-created'
    status = invoke(root, 'status')
    assert status.returncode == 0, status.stderr
    assert json.loads(status.stdout) == {'initialized': False, 'stopped': None, 'tasks': []}
    assert not root.exists()


def test_cli_and_bot_share_only_recorded_status_and_stop(data_root, app, report_task):
    with app.db.tx() as cursor:
        cursor.execute('UPDATE tasks SET goal = ?', ('private owner text',))
    cli = invoke(data_root, 'status')
    bot = invoke(data_root, 'bot', raw=b'{"command":"status"}')
    assert cli.returncode == bot.returncode == 0
    assert cli.stdout == bot.stdout
    view = json.loads(cli.stdout)
    assert view['initialized'] is True
    assert view['stopped'] is False
    assert {'task_id', 'status'} == set(view['tasks'][0])
    assert b'private owner text' not in bot.stdout
    app.orchestrator.emergency_stop()
    assert json.loads(invoke(data_root, 'status').stdout)['stopped'] is True
    stopped = invoke(data_root, 'coding-preview', '--coding-provider', 'openai', raw=b'Fix tests')
    assert stopped.returncode == 1
    assert b'control_stopped' in stopped.stderr


def test_coding_preview_is_sanitized_and_does_not_send(tmp_path):
    root = tmp_path / 'not-created'
    result = invoke(root, 'coding-preview', '--coding-provider', 'openai',
                    raw='இந்த bug-ஐ சரி பார், C:\\Users\\Owner\\project credentials.json'.encode())
    assert result.returncode == 0, result.stderr
    draft = json.loads(result.stdout)
    assert 'இந்த bug' in draft['text']
    assert 'credentials.json' not in draft['text']
    assert 'Owner' not in draft['text']
    assert draft['destination'].startswith('https://')
    assert draft['sent'] is False
    assert 'approval_id' not in draft
    assert not root.exists()


def test_bot_refuses_actions_extra_fields_and_duplicates(tmp_path):
    root = tmp_path / 'not-created'
    help_result = invoke(root, 'bot', raw=b'{"command":"help"}')
    assert help_result.returncode == 0
    assert json.loads(help_result.stdout) == {'commands': ['help', 'status'], 'read_only': True}
    for incoming in (
        b'{"command":"stop"}',
        b'{"command":"status","root":"different"}',
        b'{"command":"help","command":"status"}',
        b'{"command":"status"}\n{"command":"help"}',
        b'x' * 1025,
    ):
        result = invoke(root, 'bot', raw=incoming)
        assert result.returncode == 1
        assert result.stdout == b''
    assert not root.exists()


def test_bad_existing_database_fails_closed(tmp_path):
    (tmp_path / 'state.sqlite3').write_bytes(b'not a database')
    result = invoke(tmp_path, 'status')
    assert result.returncode == 1
    assert b'control_unavailable' in result.stderr
    assert result.stdout == b''
