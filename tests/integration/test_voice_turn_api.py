"""The voice turn over the local API.

The API is the door the HUD uses, so it carries the same rules: a session is
required, a state change needs the CSRF header, and the report never claims a
microphone or a live provider.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from jarvis.api.auth import CSRF_HEADER
from support import REPORT_GOAL


def command(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run the CLI the way the owner runs it."""
    return subprocess.run(
        [sys.executable, '-m', 'jarvis', '--root', str(root), *args],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def _post(client, csrf, text, **kwargs):
    return client.post(
        '/api/voice/turn',
        json={'text': text, **kwargs},
        headers={CSRF_HEADER: csrf},
    )


def test_the_status_route_needs_an_owner_session(api_factory):
    client, _ = api_factory(authenticated=False)
    response = client.get('/api/voice/status')
    assert response.status_code == 401


def test_the_status_route_reports_the_readiness(api_client):
    client, _ = api_client
    response = client.get('/api/voice/status')
    assert response.status_code == 200
    body = response.json()
    assert body['live_sessions'] == 0
    assert {row['provider_id'] for row in body['providers']} >= {'gemini_live', 'openai'}
    assert body['wake']['acoustic_detector'] == 'not_configured'


def test_a_turn_without_the_csrf_header_is_refused(api_client):
    client, _ = api_client
    response = client.post('/api/voice/turn', json={'text': 'Hey Jarvis, list the windows'})
    assert response.status_code == 403


def test_a_turn_runs_the_task(api_client):
    client, csrf = api_client
    response = _post(client, csrf, 'Hey Jarvis, list the windows on this machine')
    assert response.status_code == 200
    body = response.json()
    assert body['status'] == 'answered'
    assert body['task_status'] == 'SUCCEEDED'
    assert body['task_id']
    assert body['speaker'] == 'fixture'
    assert body['audio_written'] is False


def test_a_turn_without_the_wake_phrase_runs_nothing(api_client):
    client, csrf = api_client
    response = _post(client, csrf, 'list the windows on this machine')
    assert response.status_code == 200
    body = response.json()
    assert body['status'] == 'ignored'
    assert body['task_id'] is None


def test_an_empty_turn_is_refused(api_client):
    client, csrf = api_client
    response = _post(client, csrf, '')
    assert response.status_code == 422


def test_the_emergency_stop_refuses_a_turn(api_client):
    client, csrf = api_client
    client.post('/api/emergency-stop', headers={CSRF_HEADER: csrf})
    response = _post(client, csrf, 'Hey Jarvis, list the windows on this machine')
    assert response.status_code == 403
    assert response.json()['error_code']

def test_the_command_exits_zero_when_the_task_succeeded(tmp_path):
    root = tmp_path / 'data'
    result = command(root, 'voice', 'turn', '--text', 'Hey Jarvis, list the windows on this machine')
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['outcome'] == 'succeeded'


def test_the_command_does_not_exit_zero_while_the_task_waits_for_an_approval(tmp_path):
    root = tmp_path / 'data'
    result = command(root, 'voice', 'turn', '--text', 'Hey Jarvis, ' + REPORT_GOAL)
    assert result.returncode == 1, result.stdout
    payload = json.loads(result.stdout)
    assert payload['outcome'] == 'awaiting_approval'
    assert payload['task_status'] == 'WAITING_APPROVAL'


def test_the_command_does_not_exit_zero_when_the_wake_gate_held(tmp_path):
    root = tmp_path / 'data'
    result = command(root, 'voice', 'turn', '--text', 'list the windows on this machine')
    assert result.returncode == 1, result.stdout
    assert json.loads(result.stdout)['outcome'] == 'ignored'

