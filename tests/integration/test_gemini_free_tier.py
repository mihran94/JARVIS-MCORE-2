"""Free-tier dispatch requires verified credential binding and explicit owner enablement."""
import hashlib
import json

import pytest

from jarvis.core.credential_file import FileCredentialStore
from jarvis.core.errors import Refused
from jarvis.core.json_file import write_json_object
from jarvis.providers.gemini_free_tier import FreeTierGemini


@pytest.mark.parametrize('with_audio', [True, False])
def test_legacy_voice_settings_and_end_of_audio_signal(app, monkeypatch, with_audio):
    from contextlib import nullcontext

    import websockets.sync.client
    from websockets.exceptions import ConnectionClosedOK

    sent = []
    content = {'inputTranscription': {'text': 'தமிழில்'}, 'turnComplete': True}
    if with_audio:
        content['modelTurn'] = {'parts': [{'inlineData': {'mimeType': 'audio/pcm;rate=24000', 'data': 'AAA='}}]}
    messages = iter([
        {'setupComplete': {}},
        {'serverContent': content},
        {'serverContent': {'outputTranscription': {'text': 'வணக்கம்'}}},
        {'serverContent': {'inputTranscription': {'text': ' வணக்கம்'}}},
    ])

    class Connection:
        def send(self, message):
            sent.append(json.loads(message))

        def recv(self, **kwargs):
            message = next(messages, None)
            if message is None:
                raise ConnectionClosedOK(None, None)
            return json.dumps(message)

    monkeypatch.setattr(websockets.sync.client, 'connect', lambda *args, **kwargs: nullcontext(Connection()))
    reply = FreeTierGemini(app).exchange('fixture', '', bytes(3200))
    assert sent[0]['setup']['inputAudioTranscription']['languageCodes'] == ['ta-IN', 'en-IN']
    detection = sent[0]['setup']['realtimeInputConfig']['automaticActivityDetection']
    assert detection['silenceDurationMs'] == 1000 and not detection.get('disabled')
    assert sent[1]['realtimeInput']['audio']['mimeType'] == 'audio/pcm;rate=16000'
    assert sent[2:] == [{'realtimeInput': {'audioStreamEnd': True}}]
    assert reply['text'] == 'வணக்கம்' and reply['input_text'] == 'தமிழில் வணக்கம்'
    assert bool(reply['audio']) is with_audio


@pytest.mark.parametrize('interrupted', [False, True])
def test_hands_free_voice_sends_one_activity_and_never_plays_interrupted_audio(app, monkeypatch, interrupted):
    import base64
    import io
    import wave
    from contextlib import nullcontext

    import websockets.sync.client
    from websockets.exceptions import ConnectionClosedOK

    sent = []
    voice_chunk = {'inlineData': {'mimeType': 'audio/pcm;rate=24000', 'data': 'AQACAA=='}}
    service = verified(app)
    service.reply_turn_id = 'active-reply'
    messages = iter([
        {'setupComplete': {}},
        {'serverContent': {'inputTranscription': {'text': 'வணக்கம்.இன்று '}}},
        {'serverContent': {
            'outputTranscription': {'text': 'நல்லா கேட்குது.சொல்'},
            'modelTurn': {'parts': [voice_chunk]},
        }},
        {'serverContent': {'interrupted': True, 'turnComplete': True}} if interrupted else {
            'serverContent': {
                'outputTranscription': {'text': 'லுங்க.'},
                'modelTurn': {'parts': [voice_chunk]},
                'generationComplete': True,
            },
        },
        {'serverContent': {'inputTranscription': {'text': 'எப்படி இருக்கீங்க?'}}},
    ])

    class Connection:
        def send(self, message):
            sent.append(json.loads(message))

        def recv(self, **kwargs):
            message = next(messages, None)
            if message is None:
                raise ConnectionClosedOK(None, None)
            content = message.get('serverContent', {})
            if content.get('generationComplete') or content.get('interrupted'):
                available = service.status('active-reply')['reply_audio']
                assert base64.b64decode(available['pcm']) == bytes([1, 0, 2, 0])
                assert available['next_offset'] == 4
                assert 'reply_audio' not in service.status('different-turn')
            return json.dumps(message)

    def forbid_replay_wait(*args):
        pytest.fail('A captured utterance should be sent without replay delays')

    monkeypatch.setattr(websockets.sync.client, 'connect', lambda *args, **kwargs: nullcontext(Connection()))
    monkeypatch.setattr(service.cancelled, 'wait', forbid_replay_wait)
    reply = service.exchange('fixture', '', bytes(6400), manual_activity=True)
    assert sent[0]['setup']['realtimeInputConfig'] == {'automaticActivityDetection': {'disabled': True}}
    assert sent[1] == {'realtimeInput': {'activityStart': {}}}
    assert sent[-1] == {'realtimeInput': {'activityEnd': {}}}
    assert [len(base64.b64decode(frame['realtimeInput']['audio']['data'])) for frame in sent[2:-1]] == [3200, 3200]
    assert reply['input_text'] == 'வணக்கம். இன்று எப்படி இருக்கீங்க?'
    if interrupted:
        assert reply['audio'] == reply['text'] == ''
    else:
        assert reply['text'] == 'நல்லா கேட்குது. சொல்லுங்க.'
        with wave.open(io.BytesIO(base64.b64decode(reply['audio'])), 'rb') as wav:
            assert wav.readframes(4) == bytes([1, 0, 2, 0]) * 2
        assert base64.b64decode(service.status('active-reply', 4)['reply_audio']['pcm']) == bytes([1, 0, 2, 0])
    service.cancel('active-reply')
    assert service.status('active-reply')['reply_audio']['pcm'] == ''
    assert service.status('active-reply')['reply_audio']['interrupted']


def verified(app):
    FileCredentialStore(app.root / 'credentials.json').set('gemini_live', 'fixture-key')
    app.provider_settings.set_authorised('gemini_live', True)
    write_json_object(app.root / 'gemini-free-tier.json', {
        'billing_tier': 'free', 'model': 'models/gemini-4-live',
        'key_sha256': hashlib.sha256(b'fixture-key').hexdigest(),
    })
    return FreeTierGemini(app)


def test_changed_credential_fails_closed(app):
    service = verified(app)
    assert service.status()['ready']
    FileCredentialStore(app.root / 'credentials.json').set('gemini_live', 'changed')
    assert not service.status()['ready']


def test_cancel_waits_for_in_flight_microphone_acquisition(app, monkeypatch):
    import threading
    from types import SimpleNamespace

    service = verified(app)
    acquiring = threading.Event()
    release = threading.Event()
    cancel_started = threading.Event()
    acknowledged = threading.Event()
    capture = SimpleNamespace(closed=False)
    capture.close = lambda: setattr(capture, 'closed', True)
    capture.read_frame = lambda: None
    def open_capture(_):
        acquiring.set()
        assert release.wait(5)
        return capture
    monkeypatch.setattr(app.repos, 'is_stopped', lambda: False)
    monkeypatch.setattr(app.voice.devices, 'select', lambda _: SimpleNamespace(sample_rate=16000, channels=1))
    monkeypatch.setattr(app.voice.devices, 'open_capture', open_capture)
    exchanged = []
    monkeypatch.setattr(service, 'exchange', lambda *args: exchanged.append(args))
    def run():
        with pytest.raises(Refused):
            service.turn('', 'fixture', 'opening')
    def cancel():
        cancel_started.set()
        service.cancel('opening')
        assert capture.closed
        acknowledged.set()
    worker = threading.Thread(target=run)
    stopper = threading.Thread(target=cancel)
    worker.start()
    try:
        assert acquiring.wait(5)
        stopper.start()
        assert cancel_started.wait(5)
        assert not acknowledged.wait(0.05)
    finally:
        release.set()
        worker.join(5)
        if stopper.ident is not None:
            stopper.join(5)
    assert not worker.is_alive() and not stopper.is_alive()
    assert acknowledged.is_set() and capture.closed
    assert not exchanged and not service.lock.locked()


def test_other_turn_cancellation_does_not_close_current_resources(app):
    from types import SimpleNamespace

    service = verified(app)
    closed = []
    service.turn_id = 'current'
    service.capture = SimpleNamespace(close=lambda: closed.append('capture'))
    service.cancel('older')
    assert not closed and not service.cancelled.is_set()
    service.cancel('current')
    assert closed == ['capture'] and service.cancelled.is_set()


def test_cancel_arriving_before_turn_prevents_exchange(app, monkeypatch):
    service = verified(app)
    exchanged = []
    monkeypatch.setattr(service, 'exchange', lambda *args: exchanged.append(args))
    service.cancel('pending-turn')
    with pytest.raises(Refused):
        service.turn('hello', turn_id='pending-turn')
    assert not exchanged
    assert not service.lock.locked()


def test_stop_and_disabled_provider_block_exchange(app):
    service = verified(app)
    app.orchestrator.emergency_stop()
    with pytest.raises(Refused):
        service.turn('hello')
    app.provider_settings.set_authorised('gemini_live', False)
    assert not service.status()['ready']


def test_api_requires_session_csrf_and_passes_turn(app, api_factory, monkeypatch):
    verified(app)
    calls = []
    def exchange(self, key, text, audio):
        calls.append((text, audio))
        return {'text': 'fixture reply', 'audio': '', 'tier': 'free'}
    monkeypatch.setattr(FreeTierGemini, 'exchange', exchange)
    anonymous, _ = api_factory(authenticated=False)
    assert anonymous.post('/api/gemini/turn', json={'text': 'hello'}).status_code == 401
    client, csrf = api_factory()
    assert client.post('/api/gemini/turn', json={'text': 'hello'}).status_code == 403
    result = client.post('/api/gemini/turn', json={'text': 'hello'}, headers={'X-Jarvis-CSRF': csrf})
    assert result.status_code == 200
    assert result.json()['text'] == 'fixture reply'
    assert calls == [('hello', b'')]


def test_attachments_require_typed_chat_and_are_forwarded_once(app, api_factory, monkeypatch):
    verified(app)
    calls = []

    def exchange(self, key, text, audio, *, attachments=None):
        calls.append((text, audio, attachments))
        return {'text': 'fixture reply'}

    monkeypatch.setattr(FreeTierGemini, 'exchange', exchange)
    client, csrf = api_factory()
    headers = {'X-Jarvis-CSRF': csrf}
    files = [{'name': 'draft.txt', 'text': 'Previewed தமிழ் text'}]
    assert client.post('/api/gemini/turn', headers=headers, json={
        'text': '', 'device_id': 'fixture', 'live': True, 'attachments': files,
    }).status_code == 400
    assert client.post('/api/gemini/turn', headers=headers, json={
        'text': 'summarise', 'attachments': [{'name': 'file.txt', 'text': 'a' * 5000}] * 2,
    }).status_code == 400
    assert calls == []
    assert client.post('/api/gemini/turn', headers=headers, json={
        'text': 'summarise', 'attachments': files,
    }).status_code == 200
    assert client.post('/api/gemini/turn', headers=headers, json={'text': 'hello'}).status_code == 200
    assert calls == [('summarise', b'', files), ('hello', b'', None)]


def test_muting_capture_discards_old_frames_and_unmute_uses_fresh_capture(app, monkeypatch):
    from types import SimpleNamespace
    service = verified(app)
    captures = []
    def open_capture(device_id):
        capture = SimpleNamespace(closed=False, reads=0)
        def close():
            capture.closed = True
        def read():
            capture.reads += 1
            if len(captures) == 1:
                service.cancel('old-turn')
                return SimpleNamespace(samples=(111,), sample_rate=16000, channels=1)
            return SimpleNamespace(samples=(222,), sample_rate=16000, channels=1) if capture.reads == 1 else None
        capture.close = close
        capture.read_frame = read
        captures.append(capture)
        return capture
    monkeypatch.setattr(app.voice.devices, 'select', lambda _: SimpleNamespace(sample_rate=16000, channels=1))
    monkeypatch.setattr(app.voice.devices, 'open_capture', open_capture)
    sent = []
    monkeypatch.setattr(service, 'exchange', lambda key, text, audio: sent.append(audio) or {'text': 'fixture'})
    with pytest.raises(Refused):
        service.turn('', 'fixture', 'old-turn')
    assert captures[0].closed and not sent and not service.lock.locked()
    service.turn('', 'fixture', 'fresh-turn')
    assert len(captures) == 2 and captures[1].closed
    assert sent == [b'\xde\x00']
    assert service.status()['phase'] == 'idle'
    assert service.status()['last_voice_turn'] == {
        'state': 'finished', 'transcribed': False, 'audio_ready': False,
    }


@pytest.mark.parametrize(('speech', 'noise'), [(True, 0), (False, 0), (True, 300), (False, 300)])
def test_live_voice_waits_for_a_pause_and_sends_only_detected_speech(app, monkeypatch, speech, noise):
    import struct
    import threading
    from types import SimpleNamespace

    rate = 16000
    frame_size = rate // 10
    service = verified(app)
    closed = []
    sent = []
    # Include a short mid-sentence pause and a final pause before a different sound.
    levels = [noise] * 20
    levels += [700] * 32 + [noise] * 16 + [900] * 38 + [noise] * 5 + [450] + [noise] * 13 + [1300] if speech else [noise] * 30
    frames = iter(levels)
    first_block = threading.Event()
    reads = 0

    def read_frame():
        nonlocal reads
        reads += 1
        if speech and reads == 22:
            assert first_block.wait(timeout=2), 'speech must reach the transport during capture'
        level = next(frames, None)
        if level is not None:
            return SimpleNamespace(samples=(level,) * frame_size, sample_rate=rate, channels=1)

    capture = SimpleNamespace(
        close=lambda: closed.append(True),
        read_frame=read_frame,
    )
    monkeypatch.setattr(app.voice.devices, 'select', lambda _: SimpleNamespace(sample_rate=rate, channels=1))
    monkeypatch.setattr(app.voice.devices, 'open_capture', lambda _: capture)

    def exchange(key, text, audio, *, manual_activity):
        assert manual_activity
        first = next(audio)
        assert not closed
        first_block.set()
        sent.append(first + b''.join(audio))
        assert closed == [True]
        return {'input_text': 'தமிழில் வணக்கம்', 'audio': 'fixture'}

    monkeypatch.setattr(service, 'exchange', exchange)
    if speech:
        result = service.turn('', 'fixture', 'live-turn', live=True)
        assert result['input_text'] == 'தமிழில் வணக்கம்'
        assert sent == [b''.join(struct.pack('<h', level) * frame_size for level in levels[13:-1])]
        assert service.status('live-turn')['reply_audio']['speech_ended_at_ms'] > 0
    else:
        with pytest.raises(Refused, match='No speech detected'):
            service.turn('', 'fixture', 'quiet-turn', live=True)
        assert not sent
    assert closed == [True]


def test_interrupt_stops_live_upload_without_replaying_buffered_audio(app, monkeypatch):
    import threading
    from types import SimpleNamespace

    service = verified(app)
    first_sent = threading.Event()
    reads = 0
    sent = []

    def read_frame():
        nonlocal reads
        reads += 1
        if reads == 2:
            assert first_sent.wait(timeout=2)
            service.cancel('active-live')
        return SimpleNamespace(samples=(700,) * 1600, sample_rate=16000, channels=1)

    capture = SimpleNamespace(closed=False, read_frame=read_frame)
    capture.close = lambda: setattr(capture, 'closed', True)
    monkeypatch.setattr(app.voice.devices, 'select', lambda _: SimpleNamespace(sample_rate=16000, channels=1))
    monkeypatch.setattr(app.voice.devices, 'open_capture', lambda _: capture)

    def exchange(key, text, blocks, *, manual_activity):
        assert manual_activity
        sent.append(next(blocks))
        first_sent.set()
        sent.extend(blocks)
        pytest.fail('A cancelled microphone turn must not complete')

    monkeypatch.setattr(service, 'exchange', exchange)
    with pytest.raises(Refused, match='Gemini turn stopped'):
        service.turn('', 'fixture', 'active-live', live=True)
    assert len(sent) == 1
    assert capture.closed and not service.lock.locked()
    assert service.status()['last_voice_turn']['state'] == 'cancelled'


@pytest.mark.parametrize('rate,channels', [(16000, 1), (44100, 1), (48000, 1), (48000, 2), (8000, 1)])
def test_native_microphone_formats_become_bounded_mono_16k(rate, channels):
    import struct

    from jarvis.providers.gemini_free_tier import mono_16khz

    # Constant PCM proves gain and duration across fractional and integer ratios.
    output = mono_16khz([1234] * (rate * channels), rate, channels)
    assert len(output) == 32000
    assert set(struct.unpack('<16000h', output)) == {1234}


def test_downmix_averages_channels_and_has_no_state_between_turns():
    from jarvis.providers.gemini_free_tier import mono_16khz

    assert mono_16khz([1000, -1000] * 480, 48000, 2) == b'\x00\x00' * 160
    assert mono_16khz([222] * 3, 48000, 1) == b'\xde\x00'
    assert mono_16khz([], 44100, 1) == b''


def test_quiet_microphone_gain_is_bounded_and_preserves_silence():
    import struct

    from jarvis.providers.gemini_free_tier import mono_16khz

    assert mono_16khz([0] * 6, 48000, 1, boost_quiet_input=True) == bytes(4)
    quiet = mono_16khz([2000] * 3 + [-500] * 3, 48000, 1, boost_quiet_input=True)
    assert struct.unpack('<2h', quiet) == (12000, -3000)
    very_quiet = mono_16khz([10] * 3, 48000, 1, boost_quiet_input=True)
    assert struct.unpack('<h', very_quiet) == (80,)


@pytest.mark.parametrize('samples,rate,channels', [([1], 48000, 2), ([40000], 16000, 1),
    ([0] * 96001, 16000, 1), ([0], 96000, 1), ([0], 16000, 0)])
def test_bad_or_unbounded_microphone_pcm_is_refused(samples, rate, channels):
    from jarvis.providers.gemini_free_tier import mono_16khz

    with pytest.raises(Refused):
        mono_16khz(samples, rate, channels)


def test_brio_rate_is_converted_after_capture_closes(app, monkeypatch):
    from types import SimpleNamespace

    from jarvis.voice.devices import CountingCapture
    from jarvis.voice.models import AudioFrame

    service = verified(app)
    capture = CountingCapture('brio', [AudioFrame(frame_id='native', index=0, timestamp=0,
        sample_rate=44100, channels=1, samples=(777,) * 4410)])
    monkeypatch.setattr(app.voice.devices, 'select', lambda _: SimpleNamespace(sample_rate=44100, channels=1))
    monkeypatch.setattr(app.voice.devices, 'open_capture', lambda _: capture)
    def exchange(key, text, audio):
        assert capture.closed and len(audio) == 3200
        return {'text': 'fixture reply'}
    monkeypatch.setattr(service, 'exchange', exchange)
    assert service.turn('', 'brio', 'fresh-brio')['text'] == 'fixture reply'
    assert capture.closed and not service.lock.locked()


def test_desktop_close_releases_audio_and_refuses_new_gemini_turn(app, monkeypatch):
    from types import SimpleNamespace

    service = verified(app)
    released = []
    service.capture = SimpleNamespace(close=lambda: released.append('microphone'))
    service.socket = SimpleNamespace(close=lambda: released.append('websocket'))
    service.reply_pcm.extend(b'fixture')
    monkeypatch.setattr(service, 'exchange', lambda *args: pytest.fail('A closed server must not call Gemini'))
    service.close()
    assert released == ['microphone', 'websocket']
    assert not service.reply_pcm
    with pytest.raises(Refused, match='closing'):
        service.turn('hello')
    assert not service.lock.locked()


def test_settings_distinguishes_saved_key_local_record_and_live_use(app, api_client, monkeypatch):
    client, csrf = api_client
    header = {'X-Jarvis-CSRF': csrf}
    endpoint = '/api/providers/gemini_live'
    monkeypatch.setattr(FreeTierGemini, 'exchange', lambda *args: pytest.fail('Settings must not call Gemini'))
    empty = client.get('/api/gemini/status').json()
    assert empty['readiness'] == 'gemini_key_missing'
    saved = client.post(endpoint, headers=header, json={'credential': 'owner-local-fixture'}).json()['provider']
    assert saved['credential'] == 'present'
    assert saved['free_tier_verified'] is False
    assert saved['gemini_readiness'] == 'gemini_disabled'
    assert 'owner-local-fixture' not in json.dumps(saved)
    enabled = client.post(endpoint, headers=header, json={'owner_enabled': True}).json()['provider']
    assert enabled['gemini_readiness'] == 'gemini_free_tier_unconfirmed'
    verified(app)
    matching = client.get('/api/gemini/status').json()
    assert matching['ready'] is True
    assert matching['readiness'] == 'local_record_matched'
    assert matching['last_voice_turn'] is None
    rotated = client.post(endpoint, headers=header, json={'credential': 'rotated-fixture'}).json()['provider']
    assert rotated['credential'] == 'present'
    assert rotated['free_tier_verified'] is False
    assert rotated['gemini_readiness'] == 'gemini_free_tier_unconfirmed'


def test_local_audio_preference_is_owner_bound_and_takes_effect_only_after_restart(api_client, app):
    from jarvis.core.json_file import read_json_object, write_json_object

    client, csrf = api_client
    path = app.root / 'audio.json'
    write_json_object(path, {'input_device': 'keep-this', 'enabled': False})
    original_manager = app.voice.devices
    endpoint = '/api/voice/local-audio'
    assert client.get(endpoint).json() == {
        'enabled': False, 'active_this_launch': False, 'restart_required': False,
    }
    assert client.put(endpoint, json={'enabled': True}).status_code == 403
    headers = {'X-Jarvis-CSRF': csrf}
    assert client.put(endpoint, headers=headers, json={'enabled': 'true'}).status_code == 422
    app.orchestrator.emergency_stop()
    assert client.put(endpoint, headers=headers, json={'enabled': True}).status_code >= 400
    assert read_json_object(path)['enabled'] is False
    app.orchestrator.emergency_resume()
    assert client.put(endpoint, headers=headers, json={'enabled': True}).json() == {
        'enabled': True, 'active_this_launch': False, 'restart_required': True,
    }
    assert app.voice.devices is original_manager
    assert read_json_object(path) == {'input_device': 'keep-this', 'enabled': True}
    assert client.put(endpoint, headers=headers, json={'enabled': False}).json() == {
        'enabled': False, 'active_this_launch': False, 'restart_required': False,
    }
