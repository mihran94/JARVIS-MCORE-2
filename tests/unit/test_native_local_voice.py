import sys
import types

import pytest

from jarvis.native_local_voice import attach_local_voice


class Variable:
    def __init__(self, value=None):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class Widget:
    def __init__(self, parent, **options):
        self.options = options
        parent.append(self)

    def pack(self, **_):
        pass

    def configure(self, **options):
        self.options.update(options)


@pytest.fixture
def local_ui(monkeypatch):
    parent, pending, reviewed = [], [], []
    tk = types.ModuleType('tkinter')
    tk.StringVar = Variable
    tk.ttk = types.SimpleNamespace(Label=Widget, Button=Widget, Combobox=Widget)
    tk.filedialog = types.SimpleNamespace(askopenfilename=lambda **_: '')
    tk.messagebox = types.SimpleNamespace(askyesno=lambda *_, **__: False)
    monkeypatch.setitem(sys.modules, 'tkinter', tk)
    refresh, invalidate, _ = attach_local_voice(
        parent, object(), None, lambda *args: pending.append(args),
        lambda: True, lambda: True, reviewed.append)

    def widget(text):
        return next(w for w in parent if w.options.get('text') == text)

    return types.SimpleNamespace(tk=tk, refresh=refresh, invalidate=invalidate,
                                 pending=pending, parent=parent, widget=widget)


def complete_readiness(ui, devices):
    ui.pending[-2][1]({'configured': True, 'reason': 'Ready'})
    ui.pending[-1][1](({'active_this_launch': True}, {'devices': devices}))


def test_unplugged_mic_disables_capture_but_keeps_wav_available(local_ui):
    local_ui.refresh()
    complete_readiness(local_ui, [])
    assert local_ui.widget('Speak locally (3 seconds)').options['state'] == 'disabled'
    assert local_ui.widget('Choose WAV and transcribe locally').options['state'] == 'normal'
    assert local_ui.parent[-1].options['textvariable'].get() == 'No compatible local microphone found.'


def test_failed_device_refresh_clears_previous_selection(local_ui):
    local_ui.refresh()
    complete_readiness(local_ui, [{'device_id': 'a', 'name': 'Headset', 'sample_rate': 16000, 'channels': 1}])
    assert local_ui.widget('Speak locally (3 seconds)').options['state'] == 'normal'

    local_ui.refresh()
    local_ui.pending[-2][1]({'configured': True, 'reason': 'Ready'})
    local_ui.pending[-1][2]('Backend unavailable')
    assert local_ui.widget('Speak locally (3 seconds)').options['state'] == 'disabled'
    picker = next(w for w in local_ui.parent if 'values' in w.options and w.options.get('width') != 8)
    assert picker.options['values'] == ()
    assert picker.options['textvariable'].get() == ''
    assert 'could not be checked' in local_ui.parent[-1].options['textvariable'].get()


def test_stale_status_callback_is_ignored(local_ui):
    local_ui.refresh()
    old_failure = local_ui.pending[-1][2]
    local_ui.refresh()
    complete_readiness(local_ui, [])
    old_failure('Late failure')
    assert local_ui.parent[-1].options['textvariable'].get() == 'No compatible local microphone found.'


def test_invalidation_while_wav_dialog_is_open_does_not_send_file(local_ui):
    local_ui.refresh()
    complete_readiness(local_ui, [])

    def choose(**_):
        local_ui.invalidate()
        return 'speech.wav'

    local_ui.tk.filedialog.askopenfilename = choose
    local_ui.widget('Choose WAV and transcribe locally').options['command']()
    assert len(local_ui.pending) == 2


def test_invalidation_during_mic_consent_does_not_save_preference(local_ui):
    def consent(*_, **__):
        local_ui.invalidate()
        return True

    local_ui.tk.messagebox.askyesno = consent
    local_ui.widget('Enable local mic for next launch').options['command']()
    assert not local_ui.pending
