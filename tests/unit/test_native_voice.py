import base64
import io
import sys
import threading
import types
import wave

import pytest

from jarvis import native_voice


READY = {'ready': True, 'readiness': 'local_record_matched', 'tier': 'free'}


def wav_reply(channels=1):
    output = io.BytesIO()
    with wave.open(output, 'wb') as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(2)
        audio.setframerate(24000)
        audio.writeframes(b'\x00\x00' * channels * 500)
    raw = output.getvalue()
    return {'audio': base64.b64encode(raw).decode(), 'mime_type': 'audio/wav'}, raw


def test_reply_format_is_bounded_and_validated():
    reply, raw = wav_reply()
    assert native_voice.reply_wave(reply) == raw
    assert native_voice.reply_wave({'audio': ''}) is None
    with pytest.raises(ValueError):
        native_voice.reply_wave(wav_reply(channels=2)[0])
    with pytest.raises(ValueError):
        native_voice.reply_wave({**reply, 'audio': 'not-valid-base64'})
    with pytest.raises(ValueError):
        native_voice.reply_wave({**reply, 'audio': base64.b64encode(raw[:-5]).decode()})


class Client:
    def __init__(self):
        self.readiness = READY
        self.calls = []
        self.turn_reply = {**wav_reply()[0], 'input_text': 'Hello', 'text': 'Hi', 'capture_closed': True}
        self.cancel_reply = {'closed': True}

    def call(self, path, body=None, **options):
        self.calls.append((path, body, options))
        if path == native_voice.STATUS_PATH:
            return self.readiness
        if path == native_voice.DEVICES_PATH:
            return {'devices': [{'device_id': 'a', 'name': 'Mock microphone'}], 'preferred_input': 'a'}
        if path == native_voice.TURN_PATH:
            return self.turn_reply
        if path == native_voice.CANCEL_PATH:
            return self.cancel_reply
        raise AssertionError(path)


def test_matched_local_free_tier_and_turn_id_are_required():
    client = Client()
    event = threading.Event()
    client.readiness = {'ready': True, 'readiness': 'transport_ready'}
    assert native_voice.request_voice_turn(client, 'mic', 'id', event) is None
    assert len(client.calls) == 1
    client.calls.clear()
    event.set()
    assert native_voice.request_voice_turn(client, 'mic', 'id', event) is None
    assert not client.calls
    event.clear()
    client.readiness = READY
    assert native_voice.request_voice_turn(client, 'mic', 'id', event)['capture_closed'] is True
    assert client.calls[-1] == (native_voice.TURN_PATH,
                                {'text': '', 'device_id': 'mic', 'turn_id': 'id', 'live': True},
                                {'timeout': 90})


class Variable:
    def __init__(self, value=None):
        self.value = value

    def get(self):
        return self.value

    def set(self, val):
        self.value = val


class Widget:
    def __init__(self, parent, **options):
        self.options = options
        self.index = -1
        self.children = []
        parent.children.append(self)

    def pack(self, **_):
        pass

    def configure(self, **options):
        self.options.update(options)

    def bind(self, *_):
        pass

    def current(self, index=None):
        if index is not None:
            self.index = index
        return self.index

    def instate(self, modes):
        return self.options.get('state') in modes

    def click(self):
        if self.options.get('state') != 'disabled':
            self.options['command']()


@pytest.fixture
def native_ui(monkeypatch):
    scheduled = []
    root = types.SimpleNamespace(after=lambda _delay, fn: scheduled.append(fn))
    parent = types.SimpleNamespace(children=[])
    controls = types.SimpleNamespace(**dict.fromkeys(
        ['Label', 'Combobox', 'Checkbutton', 'Button', 'Frame'], Widget))
    tk = types.ModuleType('tkinter')
    tk.StringVar = tk.BooleanVar = Variable
    tk.ttk = controls
    monkeypatch.setitem(sys.modules, 'tkinter', tk)
    fake_threads = []
    monkeypatch.setattr(native_voice.threading, 'Thread', lambda *, target, daemon:
                        types.SimpleNamespace(start=lambda: fake_threads.append(target)))
    speaker = []
    monkeypatch.setattr(native_voice, 'WindowsReplyPlayer',
                        lambda: types.SimpleNamespace(play=lambda value: speaker.append(value),
                                                      stop=lambda: (speaker.clear() or True)))
    client, chat, enabled = Client(), [], [True]
    refresh, stop, mute = native_voice.attach_voice(parent, root, client, lambda: enabled[0], chat.append)

    def pump():
        while fake_threads:
            fake_threads.pop(0)()
        scheduled.pop(0)()

    def control(text, tree=parent):
        for widget in tree.children:
            if widget.options.get('text') == text:
                return widget
            child = control(text, widget)
            if child:
                return child
        return None

    return types.SimpleNamespace(refresh=refresh, stop=stop, mute=mute, client=client, chat=chat,
                                 control=control, pump=pump, speaker=speaker, enabled=enabled)


def consent(ui):
    permission = ui.control('Allow Google Gemini audio for one turn')
    permission.options['variable'].set(True)
    permission.click()


def test_explicit_mic_consent_spoken_text_and_manual_reply_playback(native_ui):
    ui = native_ui
    ui.refresh()
    ui.pump()
    ui.control('Start Live turn').click()
    assert not any(path == native_voice.TURN_PATH for path, _, _ in ui.client.calls)
    consent(ui)
    ui.control('Start Live turn').click()
    ui.pump()
    assert ui.chat == ['You said: Hello', 'Gemini Live: Hi']
    assert len([code for code, _, _ in ui.client.calls if code == native_voice.TURN_PATH]) == 1
    assert ui.control('Start Live turn').instate(('disabled',))
    assert not ui.speaker
    ui.control('Play reply').click()
    assert ui.speaker == [wav_reply()[1]]
    ui.control('Interrupt').click()
    assert not ui.speaker


def test_leaving_voice_cancels_before_capture_and_discards_late_results(native_ui):
    ui = native_ui
    ui.refresh()
    ui.pump()
    consent(ui)
    ui.control('Start Live turn').click()
    ui.stop()
    ui.pump()
    calls = [code for code, _, _ in ui.client.calls]
    assert native_voice.TURN_PATH not in calls
    assert native_voice.CANCEL_PATH in calls
    assert not ui.chat and not ui.speaker


def test_unconfirmed_cancel_fails_closed_until_retry(native_ui):
    ui = native_ui
    ui.refresh()
    ui.pump()
    consent(ui)
    ui.control('Start Live turn').click()
    ui.client.cancel_reply = {}
    ui.control('Interrupt').click()
    ui.pump()
    consent(ui)
    assert ui.control('Start Live turn').instate(('disabled',))
    ui.client.cancel_reply = {'closed': True}
    ui.control('Interrupt').click()
    ui.pump()
    consent(ui)
    assert not ui.control('Start Live turn').instate(('disabled',))



def test_keyboard_mute_path_never_opens_mic_and_requires_fresh_consent(native_ui):
    ui = native_ui
    ui.refresh()
    ui.pump()
    consent(ui)
    ui.mute()
    assert ui.control('Unmute')
    assert ui.control('Start Live turn').instate(('disabled',))
    ui.mute()
    assert ui.control('Mute')
    assert ui.control('Start Live turn').instate(('disabled',))
    assert not any(path == native_voice.TURN_PATH for path, _, _ in ui.client.calls)
