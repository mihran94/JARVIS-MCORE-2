"""Native local WAV transcription: no automatic submission or provider calls."""
import base64
import re
from urllib.parse import urlencode

from .offline.local_speech import MAX_WAV_BYTES

PATH = '/api/voice/offline-stt'
MIC = '/api/voice/local-dictation'


def wav_request(path, language):
    with open(path, 'rb') as wav:
        data = wav.read(MAX_WAV_BYTES + 1)
    if not data or len(data) > MAX_WAV_BYTES:
        raise ValueError('Choose a non-empty local WAV under 15 seconds.')
    return {'audio': base64.b64encode(data).decode('ascii'), 'language': language}


def attach_local_voice(parent, root, client, request, enabled, active, review,
                       on_meter=lambda listening, peaks: None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    label = tk.StringVar(value='Check the local speech engine before choosing a WAV.')
    language = tk.StringVar(value='auto')
    state = {'ready': False, 'busy': False, 'generation': 0, 'token': None, 'mic': False}
    selected_device = tk.StringVar()
    devices = {}
    mic_status = tk.StringVar(value='Mic off. No cloud requests.')

    ttk.Label(parent, text='Local Voice', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    ttk.Label(parent, text='Offline transcription. No Gemini, background listening or automatic task execution.',
              wraplength=310).pack(anchor='w')
    ttk.Combobox(parent, textvariable=language, values=('auto', 'ta', 'en', 'fr'),
                 state='readonly', width=8).pack(anchor='w')
    ttk.Label(parent, textvariable=label, wraplength=310).pack(anchor='w', pady=8)

    def sync():
        ready = state['ready'] and not state['busy'] and enabled()
        action.configure(state='normal' if ready else 'disabled')
        record.configure(state='normal' if ready and state['mic'] and devices else 'disabled')

    def invalidate():
        state['generation'] += 1
        on_meter(False, ())
        token = state['token']
        state['token'] = None
        if token:
            request(lambda: client.call(f'{MIC}/{token}', {}, method='DELETE'), lambda _data: None)
        state['ready'] = False
        state['mic'] = False
        state['busy'] = False
        devices.clear()
        selected_device.set('')
        device_picker.configure(values=())
        label.set('Check the local speech engine before choosing a WAV.')
        mic_status.set('Mic off. No cloud requests.')
        sync()

    def refresh():
        invalidate()
        generation = state['generation']
        label.set('Checking the local speech engine…')
        mic_status.set('Checking local microphone readiness…')

        def current():
            return generation == state['generation'] and active()

        def loaded(payload):
            if not current():
                return
            state['ready'] = payload.get('configured') is True
            label.set(str(payload.get('reason') or 'Local engine unavailable.'))
            sync()
        request(lambda: client.call(PATH), loaded,
                lambda error: label.set(error) if current() else None)

        def loaded_mic(result):
            if not current():
                return
            preference, inventory = result
            devices.clear()
            for item in inventory.get('devices', []):
                if item.get('sample_rate') == 16000 and item.get('channels') == 1 and item.get('device_id'):
                    devices[f"{item.get('name', 'Microphone')} ({len(devices)+1})"] = item['device_id']
            device_picker.configure(values=list(devices))
            preferred = inventory.get('preferred_input')
            selected_device.set(next((k for k, v in devices.items() if v == preferred), next(iter(devices), '')))
            state['mic'] = preference.get('active_this_launch') is True
            if not state['mic']:
                mic_status.set('Local microphone is off. Enable it for the next launch.')
            elif not devices:
                mic_status.set('No compatible local microphone found.')
            else:
                mic_status.set('Mic off. Click once to listen for 3 seconds.')
            sync()

        def mic_unavailable(_error):
            if current():
                mic_status.set('Local microphone could not be checked. Try Check local readiness again.')
                sync()

        request(lambda: (client.call('/api/voice/local-audio'), client.call('/api/voice/devices')),
                loaded_mic, mic_unavailable)

    def enable_mic():
        generation = state['generation']

        def current():
            return generation == state['generation'] and active() and enabled()

        if not current() or not messagebox.askyesno(
                'Enable local microphone?', 'Allow manual local mic capture after restart? No audio leaves this PC.',
                parent=root) or not current():
            return

        def saved(data):
            if current():
                if data.get('restart_required'):
                    mic_status.set('Saved. Restart JARVIS to use the local microphone.')
                else:
                    refresh()

        request(lambda: client.call('/api/voice/local-audio', {'enabled': True}, method='PUT'),
                saved, lambda error: mic_status.set(error) if current() else None)

    def record_mic():
        device = devices.get(selected_device.get())
        if not (device and state['ready'] and state['mic'] and not state['busy'] and active() and enabled()):
            return
        generation = state['generation']
        query = urlencode({'language': language.get()})
        state['busy'] = True
        mic_status.set('Starting one 3-second local microphone capture.')
        sync()
        def valid():
            return generation == state['generation'] and active() and enabled()
        def failed(message):
            if valid():
                state['token'] = None
                on_meter(False, ())
                state['busy'] = False
                mic_status.set(message)
                sync()
        def finished(payload):
            if not valid():
                return
            if payload.get('microphone_closed') is not True:
                failed('Microphone closure could not be verified.')
                return
            text = str(payload.get('text') or '').strip()
            failed('Mic closed. ' + ('Transcript in main input for review.' if text and review(text)
                                     else 'Transcript: ' + text if text else 'No speech recognized.'))
        def poll_meter(token):
            if not valid() or state['token'] != token:
                return
            def received(payload):
                if not valid() or state['token'] != token:
                    return
                listening = payload.get('listening') is True
                peaks = payload.get('peaks', [])
                if not isinstance(peaks, list):
                    peaks = []
                on_meter(listening, tuple(min(1.0, max(0.0, p)) for p in peaks[-18:]
                                          if type(p) in (float, int)) if listening else ())
                root.after(100, lambda: poll_meter(token))
            request(lambda: client.call(f'{MIC}/{token}/meter', timeout=1), received,
                    lambda _error: received({}))

        def armed(payload):
            token = payload.get('token')
            if not isinstance(token, str) or re.fullmatch(r'[0-9a-f]{32}', token) is None:
                failed('The backend did not arm local capture.')
                return
            if not valid():
                request(lambda: client.call(f'{MIC}/{token}', {}, method='DELETE'), lambda _data: None)
                return
            state['token'] = token
            request(lambda: client.call(f'{MIC}/{token}/listen?{query}', {}, timeout=55), finished, failed)
            poll_meter(token)
        request(lambda: client.call(f'{MIC}/arm', {'device_id': device}), armed, failed)

    def cancel_mic():
        invalidate()
        mic_status.set('Stop requested. No further capture was armed.')
        if active():
            refresh()


    def transcribe():
        if not (active() and enabled() and state['ready'] and not state['busy']):
            return
        generation = state['generation']
        path = filedialog.askopenfilename(parent=root, title='Choose a local WAV',
                                         filetypes=(('PCM WAV', '*.wav'),))
        if (not path or generation != state['generation'] or not active()
                or not enabled() or not state['ready'] or state['busy']):
            return
        selected = language.get()
        state['busy'] = True
        label.set('Transcribing locally…')
        sync()
        def finish(text):
            if generation != state['generation'] or not active() or not enabled():
                return
            state['busy'] = False
            label.set(text)
            sync()
        def completed(payload):
            if generation != state['generation'] or not active() or not enabled():
                return
            text = str(payload.get('text') or '').strip()
            if not text:
                finish('No speech was recognized.')
            elif review(text):
                finish('Transcript is in the main input. Review it before submitting.')
            else:
                finish('Main input already has a draft. Transcript: ' + text)
        request(lambda: client.call(PATH, wav_request(path, selected), timeout=55), completed, finish)

    action = ttk.Button(parent, text='Choose WAV and transcribe locally', command=transcribe, state='disabled')
    action.pack(anchor='w')
    ttk.Button(parent, text='Check local readiness', command=refresh).pack(anchor='w', pady=6)
    device_picker = ttk.Combobox(parent, textvariable=selected_device, state='readonly')
    device_picker.pack(fill='x', pady=(8, 3))
    record = ttk.Button(parent, text='Speak locally (3 seconds)', command=record_mic, state='disabled')
    record.pack(anchor='w')
    ttk.Button(parent, text='Cancel local mic', command=cancel_mic).pack(anchor='w')
    ttk.Button(parent, text='Enable local mic for next launch', command=enable_mic).pack(anchor='w')
    ttk.Label(parent, textvariable=mic_status, wraplength=310).pack(anchor='w', pady=8)
    return refresh, invalidate, cancel_mic
