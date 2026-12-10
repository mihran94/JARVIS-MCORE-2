import sys

from jarvis import desktop, native_desktop
from jarvis.app import App
from jarvis.native_operations import describe_companion, mission_payload
from jarvis.native_workspace import disk_percent, reminder_request


def test_native_review_omits_expired_or_nonwaiting_actions():
    action = {'status': 'proposed', 'action_id': 'a', 'action_hash': 'a' * 64, 'expires_at': 10,
              'tool_id': 'files.write', 'target': 'output.txt', 'typed_args': {'text': 'example'},
              'risk': 'R2', 'effects': ['write_file']}
    result = {'task': {'status': 'WAITING_APPROVAL'}, 'actions': [action]}
    assert native_desktop.available_actions(result, now=9) == [action]
    assert native_desktop.available_actions(result, now=10) == []
    assert native_desktop.available_actions({'task': {'status': 'QUEUED'}, 'actions': [action]}, now=9) == []
    review = native_desktop.action_review_text(action)
    assert all(value in review for value in ('output.txt', 'example', 'write_file', 'a' * 64))


def test_native_first_run_uses_authenticated_backend_without_webview(tmp_path, monkeypatch):
    seen = []

    def show(port, token):
        client = native_desktop.NativeClient(port, token)
        assert client.call('/api/status')['stopped'] is False
        assert client.call('/api/tasks')['tasks'] == []
        result = client.call('/api/tasks', {'goal': '/system-status', 'locale': 'auto'})
        assert result['task']['status'] == 'SUCCEEDED'
        seen.append(result['task']['task_id'])
        assert client.call('/api/tasks')['tasks'][0]['task_id'] == seen[0]
        plugins = client.call('/api/plugins')['plugins']
        assert {'computer-use', 'dot-handoff'} <= {p['id'] for p in plugins}
        result = client.call('/api/plugins/dot-handoff', {'enabled': True}, method='PUT')
        assert next(p for p in result['plugins'] if p['id'] == 'dot-handoff')['enabled'] is True
        draft = client.call('/api/dot/preview', {'link': 'https://chatgpt.com/c/00000000-0000-4000-8000-000000000001',
                                                  'goal': 'Review a sample task.'})
        assert draft['sent'] is False
        assert 'Review a sample task' in draft['text']
        note = client.call('/api/memory/notes', {'content': 'Windows native test note'})
        assert any(row['memory_id'] == note['memory_id']
                   for row in client.call('/api/memory/notes/search', {'query': 'native test'})['items'])
        from time import time
        reminder = client.call('/api/scheduler/local-routines', reminder_request('Native test reminder', '10', time()))
        assert any(row['schedule_id'] == reminder['schedule_id']
                   for row in client.call('/api/scheduler/local-routines')['items'])
        assert client.call('/api/news')['items'] == []
        assert 'ram_percent' in client.call('/api/system')
        mission = client.call('/api/missions', mission_payload('Native mission test', 'Inspect\nReport'))
        assert any(row['mission_id'] == mission['mission_id'] for row in client.call('/api/missions')['missions'])
        mobile = client.call('/api/mobile/pairing-review')
        assert mobile['devices'] == [] and mobile['requests'] == []
        assert 'None' in describe_companion(mobile)
        assert client.call('/api/gemini/status')['ready'] is False
        client.call('/api/emergency-stop', {})
        assert client.call('/api/status')['stopped'] is True
        assert client.call('/api/auth/logout', {})['ok'] is True

    if sys.platform != 'win32':
        import pytest
        pytest.skip('Native Windows shell requires Windows')
    monkeypatch.setattr(native_desktop, 'show', show)
    def no_webview():
        raise AssertionError('The native path must not load WebView')
    monkeypatch.setattr(desktop, '_load_webview', no_webview)
    with App.open(tmp_path / 'state', provider='local-workflows') as app:
        assert desktop.run(app, port=0, native=True) == 0
    assert len(seen) == 1


def test_native_workspace_validates_local_input():
    import pytest
    assert reminder_request(' Call ', '2', 30)['due_at'] == 150
    assert disk_percent({'disk_total_bytes': 400, 'disk_free_bytes': 100}) == 75
    assert disk_percent({'disk_total_bytes': 400, 'disk_free_bytes': None}) is None
    for value in ('0', '-1', '1.5', '525601'):
        with pytest.raises(ValueError):
            reminder_request('Call', value, 30)

def test_native_local_dictation_is_one_shot_cancellable_and_offline(tmp_path, monkeypatch):
    import json
    from pathlib import Path

    import pytest

    from jarvis.api import server
    from jarvis.offline import local_wake

    if sys.platform != 'win32':
        pytest.skip('Native Windows shell requires Windows')
    path = '/api/voice/local-dictation'
    calls = []
    import threading
    meter_ready, release_capture = threading.Event(), threading.Event()

    def fixture_capture(devices, device, stopped, listening, meter):
        assert device == 'input:fixture' and not stopped()
        listening()
        calls.append('capture')
        for n in range(24):
            meter(n / 24)
        meter_ready.set()
        assert release_capture.wait(5)
        return b'\x11\x01' * 48000

    def fixture_transcribe(pcm, language, directory, stopped):
        assert len(pcm) == 96000 and language == 'ta' and not stopped()
        calls.append('offline')
        return {'text': 'வணக்கம் ஜார்விஸ்', 'language': 'ta'}

    monkeypatch.setattr(server, 'local_speech_status', lambda model: {'configured': True})
    monkeypatch.setattr(local_wake, '_check_engine', lambda: None)
    monkeypatch.setattr(local_wake, '_model_directory', lambda model: Path(model))
    monkeypatch.setattr(local_wake, '_capture', fixture_capture)
    monkeypatch.setattr(local_wake, '_run_worker', fixture_transcribe)

    def verify(port, token):
        client = native_desktop.NativeClient(port, token)
        def arm():
            return client.call(path + '/arm', {'device_id': 'input:fixture'})['token']
        def listen(t):
            return client.call(f'{path}/{t}/listen?language=ta', {})
        cancelled = arm()
        assert client.call(f'{path}/{cancelled}', {}, method='DELETE')['cancelled']
        with pytest.raises(RuntimeError):
            listen(cancelled)
        assert not calls
        granted = arm()
        from concurrent.futures import ThreadPoolExecutor
        meter_url = f'{path}/{granted}/meter'
        assert client.call(meter_url) == {'listening': False, 'peaks': []}
        with ThreadPoolExecutor(max_workers=1) as pool:
            capture = pool.submit(listen, granted)
            try:
                assert meter_ready.wait(4)
                assert client.call(meter_url) == {
                    'listening': True, 'peaks': [n / 24 for n in range(6, 24)],
                }
                assert client.call(f'{path}/not-the-token/meter') == {'listening': False, 'peaks': []}
            finally:
                release_capture.set()
            data = capture.result(5)
        assert client.call(meter_url) == {'listening': False, 'peaks': []}
        assert data['language'] == 'ta' and data['microphone_closed']
        assert data['provider_called'] is False and data['task_started'] is False
        with pytest.raises(RuntimeError):
            listen(granted)
        assert calls == ['capture', 'offline']
        client.call('/api/emergency-stop', {})
        with pytest.raises(RuntimeError):
            arm()
        assert client.call('/api/tasks')['tasks'] == []

    monkeypatch.setattr(native_desktop, 'show', verify)
    with App.open(tmp_path / 'state', provider='local-workflows') as app:
        (app.root / 'audio.json').write_text(json.dumps({'enabled': True}), encoding='utf-8')
        assert desktop.run(app, port=0, native=True) == 0
