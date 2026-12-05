"""The CLI: non-destructive doctor, and the same policy gates as the API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jarvis.__main__ import main
from support import REPORT_GOAL


def run(capsys, *args) -> tuple[int, dict | str]:
    code = main(list(args))
    captured = capsys.readouterr()
    text = captured.out.strip()
    try:
        return code, json.loads(text)
    except (TypeError, ValueError):
        return code, captured.err.strip() or text


def test_doctor_writes_nothing(capsys, tmp_path: Path):
    root = tmp_path / 'never-created'
    code, report = run(capsys, '--root', str(root), 'doctor')
    assert code == 0
    assert report['provider'] == 'mock'
    assert report['network_requests'] is False
    assert report['writes_performed'] is False
    assert report['data_root_exists'] is False
    assert not root.exists()


def test_doctor_reports_each_dependency(capsys, tmp_path: Path):
    _, report = run(capsys, '--root', str(tmp_path / 'x'), 'doctor')
    names = {check['name'] for check in report['checks']}
    assert {
        'python_3_12_or_newer',
        'psutil',
        'fastapi',
        'uvicorn',
        'pydantic',
        'websockets',
        'pytest',
        'httpx',
        'node_for_react_hud',
        'data_root_parent_writable',
    } <= names
    assert report['ok'] is True


def test_capabilities(capsys, tmp_path: Path):
    code, report = run(capsys, '--root', str(tmp_path / 'd'), 'capabilities')
    assert code == 0
    assert report['phase'] == 1


def test_full_cli_workflow(capsys, tmp_path: Path):
    root = str(tmp_path / 'd')

    code, created = run(capsys, '--root', root, 'submit', REPORT_GOAL)
    assert code == 0
    task_id = created['task']['task_id']
    assert created['task']['status'] == 'WAITING_APPROVAL'

    pending = [a for a in created['actions'] if a['status'] == 'proposed'][0]

    code, approved = run(capsys, '--root', root, 'approve', pending['action_id'], pending['action_hash'])
    assert code == 0
    assert approved['task']['status'] == 'QUEUED'

    code, finished = run(capsys, '--root', root, 'run', task_id)
    assert code == 0
    assert finished['task']['status'] == 'SUCCEEDED'
    assert Path(finished['actions'][1]['result']['output']['path']).is_file()

    code, shown = run(capsys, '--root', root, 'show', task_id)
    assert code == 0
    assert shown['task']['status'] == 'SUCCEEDED'

    code, status = run(capsys, '--root', root, 'status')
    assert code == 0
    assert status['audit']['chain']['intact'] is True


def test_cli_refuses_a_wrong_hash(capsys, tmp_path: Path):
    root = str(tmp_path / 'd')
    _, created = run(capsys, '--root', root, 'submit', REPORT_GOAL)
    pending = [a for a in created['actions'] if a['status'] == 'proposed'][0]

    code, message = run(capsys, '--root', root, 'approve', pending['action_id'], '0' * 64)
    assert code == 1
    assert 'Refused' in str(message)


def test_cli_stop_blocks_submit(capsys, tmp_path: Path):
    root = str(tmp_path / 'd')
    code, stopped = run(capsys, '--root', root, 'stop')
    assert code == 0
    assert stopped['stopped'] is True

    code, message = run(capsys, '--root', root, 'submit', 'check my pc status')
    assert code == 1
    assert 'Emergency stop' in str(message)

    code, resumed = run(capsys, '--root', root, 'resume')
    assert code == 0
    assert resumed['stopped'] is False


def test_cli_run_on_a_blocked_task_returns_nonzero(capsys, tmp_path: Path):
    root = str(tmp_path / 'd')
    _, created = run(capsys, '--root', root, 'submit', 'send an email to my accountant')
    assert created['task']['status'] == 'BLOCKED'
    code, _ = run(capsys, '--root', root, 'run', created['task']['task_id'])
    assert code == 1


def test_cli_audit_command(capsys, tmp_path: Path):
    root = str(tmp_path / 'd')
    run(capsys, '--root', root, 'submit', 'check my pc status')
    code, report = run(capsys, '--root', root, 'audit', '--limit', '10')
    assert code == 0
    assert report['chain']['intact'] is True
    assert report['count'] > 0


def test_cli_recover_command(capsys, tmp_path: Path):
    code, report = run(capsys, '--root', str(tmp_path / 'd'), 'recover')
    assert code == 0
    assert report == {'reconciled': [], 'resumable': [], 'resumed': []}


def test_unknown_provider_is_refused(capsys, tmp_path: Path):
    code, message = run(capsys, '--root', str(tmp_path / 'd'), '--provider', 'gemini-live', 'status')
    assert code == 1
    assert 'not available in Phase 1' in str(message)


def test_help_does_not_require_a_data_root(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(['--help'])
    assert excinfo.value.code == 0


def test_credential_status_reports_booleans_and_writes_nothing(capsys, tmp_path: Path):
    root = tmp_path / 'never-created'
    code, report = run(capsys, '--root', str(root), 'credential', 'status')
    assert code == 0
    assert report['credential_file'].endswith('credentials.json')
    assert {row['provider_id'] for row in report['providers']} == {
        'gemini_live',
        'groq',
        'minimax',
        'openai',
    }
    for row in report['providers']:
        assert row['in_file'] is False
        assert set(row) == {'provider_id', 'environment_variable', 'in_environment', 'in_file'}
    assert not root.exists(), 'status must not create the data root'


def test_credential_set_stores_without_printing_the_value(capsys, tmp_path: Path, monkeypatch):
    monkeypatch.setattr('getpass.getpass', lambda prompt='': 'super-secret')
    code, report = run(capsys, '--root', str(tmp_path), 'credential', 'set', 'gemini_live')
    assert code == 0
    assert report['stored'] is True
    captured = capsys.readouterr()
    assert 'super-secret' not in captured.out
    assert 'super-secret' not in captured.err

    code, status = run(capsys, '--root', str(tmp_path), 'credential', 'status')
    row = next(item for item in status['providers'] if item['provider_id'] == 'gemini_live')
    assert row['in_file'] is True

    code, cleared = run(capsys, '--root', str(tmp_path), 'credential', 'clear', 'gemini_live')
    assert code == 0
    assert cleared['removed'] is True


def test_credential_refuses_an_empty_value_and_an_unknown_provider(capsys, tmp_path: Path, monkeypatch):
    monkeypatch.setattr('getpass.getpass', lambda prompt='': '   ')
    code, message = run(capsys, '--root', str(tmp_path), 'credential', 'set', 'gemini_live')
    assert code == 1
    assert 'empty' in str(message).lower()

    code, message = run(capsys, '--root', str(tmp_path), 'credential', 'set', 'not-a-provider')
    assert code == 1
    assert 'unknown provider' in str(message).lower()


def test_doctor_reports_which_provider_credentials_exist_without_values(capsys, tmp_path: Path, monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    root = tmp_path / 'never-created'
    code, report = run(capsys, '--root', str(root), 'doctor')
    names = {check['name'] for check in report['checks']}
    assert {f'provider_credential_{provider}' for provider in ('gemini_live', 'openai', 'minimax', 'groq')} <= names
    for check in report['checks']:
        if check['name'].startswith('provider_credential_'):
            assert check['required'] is False
            assert check['ok'] is False
            assert check['install_command'].startswith('jarvis credential set ')
    # The doctor still writes nothing.
    assert report['writes_performed'] is False
    assert report['data_root_exists'] is False
