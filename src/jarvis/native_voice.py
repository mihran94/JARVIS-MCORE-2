"""Owner-controlled, single-turn Gemini Live for the Windows native shell."""
from __future__ import annotations

import base64
import binascii
import ctypes
import io
import queue
import threading
import uuid
import wave
from array import array
from ctypes import wintypes
from time import monotonic

STATUS_PATH = '/api/gemini/status'
DEVICES_PATH = '/api/voice/devices'
TURN_PATH = '/api/gemini/turn'
CANCEL_PATH = '/api/gemini/cancel'
MAX_WAVE_BYTES = 2_880_044


def free_tier_ready(report):
    """The transport flag alone is insufficient to unlock the microphone."""
    return (
        report.get('ready') is True
        and report.get('readiness') == 'local_record_matched'
        and report.get('tier') == 'free'
    )


def reply_wave(reply):
    """Accept only the backend's bounded, 24 kHz mono PCM WAV."""
    payload = reply.get('audio')
    if not payload:
        return None
    if reply.get('mime_type') != 'audio/wav' or not isinstance(payload, str):
        raise ValueError('Unsupported reply audio.')
    if len(payload) > 4 * ((MAX_WAVE_BYTES + 2) // 3):
        raise ValueError('Reply audio exceeds the playback limit.')
    try:
        raw = base64.b64decode(payload, validate=True)
        if len(raw) > MAX_WAVE_BYTES:
            raise ValueError('Reply audio exceeds the playback limit.')
        with wave.open(io.BytesIO(raw), 'rb') as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 24000):
                raise ValueError('Unexpected reply format.')
            frames = wav.getnframes()
            if not 0 < frames <= 1_440_000 or len(wav.readframes(frames)) != 2 * frames:
                raise ValueError('Incomplete reply audio.')
    except (binascii.Error, EOFError, wave.Error) as exc:
        raise ValueError('Unreadable reply audio.') from exc
    return raw


class WindowsReplyPlayer:
    """Hold the in-memory WAV until Windows has stopped using it."""

    def __init__(self):
        self._play_sound = None
        self._buffer = None
        self._wave_frames = None
        self._started = 0.0

    def play(self, wav):
        if self._play_sound is None:
            self._play_sound = ctypes.WinDLL('winmm').PlaySoundW
            self._play_sound.argtypes = (ctypes.c_void_p, wintypes.HMODULE, wintypes.DWORD)
            self._play_sound.restype = wintypes.BOOL
        if not self.stop():
            raise RuntimeError('Previous playback could not be stopped.')
        with wave.open(io.BytesIO(wav), 'rb') as source:
            samples = array('h', source.readframes(source.getnframes()))
        audio = ctypes.create_string_buffer(wav)
        # Win32 SND_ASYNC | SND_NODEFAULT | SND_MEMORY. Keep the pointer valid.
        if not self._play_sound(ctypes.cast(audio, ctypes.c_void_p), None, 0x0007):
            raise RuntimeError('Windows could not start reply playback.')
        self._buffer = audio
        self._wave_frames = samples
        self._started = monotonic()

    def visual_samples(self, now=None):
        samples = self._wave_frames
        if samples is None:
            return ()
        if now is None:
            now = monotonic()
        offset = int((now - self._started) * 24000)
        if offset < 0 or offset >= len(samples):
            return ()
        return tuple(v / 32768 for v in samples[offset:offset+960:24])

    def stop(self):
        if self._buffer is None:
            return True
        if not self._play_sound(None, None, 0):
            return False
        self._buffer = None
        self._wave_frames = None
        return True


def request_voice_turn(client, device_id, turn_id, cancelled):
    # Re-check locally immediately before dispatch; the backend independently
    # enforces the matching key, Free Tier record, owner switch and Stop.
    if cancelled.is_set() or not free_tier_ready(client.call(STATUS_PATH)):
        return None
    if cancelled.is_set():
        return None
    return client.call(TURN_PATH, {'text': '', 'device_id': device_id,
                                   'turn_id': turn_id, 'live': True}, timeout=90)


def attach_voice(parent, root, client, is_enabled, write_chat, *, on_player=None):
    """Mount controls and return (refresh, stop) for the parent shell.

    Invoke refresh when showing the Voice tab and stop on departure, Stop,
    or before closing the root. All widget writes run on the Tk thread.
    """
    import tkinter as tk
    from tkinter import ttk

    player = WindowsReplyPlayer()
    if on_player is not None:
        on_player(player.visual_samples)
    jobs = queue.SimpleQueue()
    state = {'ready': False, 'refreshing': False, 'turn_id': None,
             'cancel_event': None, 'cancelling': False, 'blocked': False,
             'reply': None, 'muted': False, 'visible': False, 'devices': [],
             'playback_uncertain': False}

    status = tk.StringVar(value='Mic off. Open this tab to check local readiness.')
    selected_device = tk.StringVar()
    permission = tk.BooleanVar(value=False)

    ttk.Label(parent, text='Gemini Live', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    ttk.Label(parent, text=('One turn per click. Gemini receives speech from the selected microphone. '
                           'The microphone does not start on tab open.'), wraplength=275,
              justify='left').pack(anchor='w', pady=(6, 8))
    ttk.Label(parent, text='Microphone').pack(anchor='w')
    devices = ttk.Combobox(parent, textvariable=selected_device, state='readonly')
    devices.pack(fill='x', pady=(0, 7))

    def submit_job(callback, operation):
        def work():
            try:
                jobs.put((callback, operation(), None))
            except Exception:
                jobs.put((callback, None, 'The local backend could not complete the request.'))
        threading.Thread(target=work, daemon=True).start()

    def set_buttons():
        enabled = state['visible'] and is_enabled()
        inactive = not (state['turn_id'] or state['cancelling'] or state['blocked']
                        or state['playback_uncertain'])
        valid_input = 0 <= devices.current() < len(state['devices'])
        can_start = enabled and state['ready'] and inactive and not state['muted'] and valid_input
        start_button.configure(state='normal' if can_start and permission.get() else 'disabled')
        play_button.configure(state='normal' if enabled and inactive and state['reply'] and not state['muted']
                              else 'disabled')
        interrupt_button.configure(state='normal' if state['turn_id'] or state['reply']
                                   or state['playback_uncertain'] else 'disabled')
        device_state = 'readonly' if enabled and inactive else 'disabled'
        devices.configure(state=device_state)

    def update_status(result, error):
        state['refreshing'] = False
        if not state['visible']:
            return
        if error:
            state['ready'] = False
            status.set('Mic off. Could not check Gemini or microphone readiness.')
            set_buttons()
            return
        report, device_report = result
        state['ready'] = free_tier_ready(report)
        prior = devices.current()
        old_id = state['devices'][prior][0] if 0 <= prior < len(state['devices']) else None
        state['devices'] = [(d['device_id'], d.get('name') or 'Microphone')
                            for d in device_report.get('devices', []) if d.get('device_id')]
        devices.configure(values=[f'{i + 1}. {name}' for i, (_, name) in enumerate(state['devices'])])
        preferred = old_id or device_report.get('preferred_input')
        index = next((i for i, (device_id, _) in enumerate(state['devices'])
                      if device_id == preferred), 0)
        if state['devices']:
            devices.current(index)
        else:
            selected_device.set('')
        if not (state['blocked'] or state['turn_id'] or state['playback_uncertain']):
            if not state['ready']:
                status.set('Mic off. ' + str(report.get('reason') or 'Free Tier is not confirmed.'))
            elif not state['devices']:
                status.set('Mic off. No JARVIS microphone available.')
            else:
                status.set('Mic off. Ready for one owner-approved turn.')
        set_buttons()

    def refresh():
        state['visible'] = True
        set_buttons()
        if not state['refreshing'] and not state['turn_id']:
            state['refreshing'] = True
            submit_job(update_status, lambda: (client.call(STATUS_PATH), client.call(DEVICES_PATH)))

    def finish_cancel(turn_id, result, error):
        if state['turn_id'] != turn_id:
            return
        state['cancelling'] = False
        if not error and isinstance(result, dict) and result.get('closed') is True:
            state['blocked'] = False
            state['turn_id'] = state['cancel_event'] = None
            if not state['playback_uncertain']:
                status.set('Mic off. Turn closed.')
            else:
                status.set('Mic off. Reply playback stop is unconfirmed; retry Interrupt.')
        else:
            state['blocked'] = True
            status.set('Mic closure unconfirmed. Retry Interrupt or use Emergency Stop.')
        set_buttons()

    def stop(*, leave=True):
        if leave:
            state['visible'] = False
        permission.set(False)
        state['reply'] = None
        state['playback_uncertain'] = not player.stop()
        if state['playback_uncertain']:
            status.set('Windows could not confirm that reply playback stopped. Retry Interrupt.')
        turn_id = state['turn_id']
        if turn_id and not state['cancelling']:
            state['cancel_event'].set()
            state['blocked'] = False
            state['cancelling'] = True
            status.set('Closing microphone and Gemini turn…')
            submit_job(lambda result, error: finish_cancel(turn_id, result, error),
                       lambda: client.call(CANCEL_PATH, {'turn_id': turn_id}))
        if not turn_id and not state['playback_uncertain']:
            status.set('Mic off. Reply playback stopped.')
        set_buttons()

    def finish_turn(turn_id, result, error):
        if state['turn_id'] != turn_id or state['cancelling'] or state['blocked']:
            return
        if error:
            stop(leave=False)
            return
        if result is None:
            state['ready'] = False
            state['turn_id'] = state['cancel_event'] = None
            status.set('Mic off. Free Tier is not confirmed; no voice request was made.')
        elif result.get('capture_closed') is not True:
            stop(leave=False)
            return
        else:
            state['turn_id'] = state['cancel_event'] = None
            if state['visible'] and is_enabled() and not state['muted']:
                try:
                    state['reply'] = reply_wave(result)
                except ValueError:
                    state['reply'] = None
                if result.get('input_text'):
                    write_chat('You said: ' + str(result['input_text']))
                if result.get('text'):
                    write_chat('Gemini Live: ' + str(result['text']))
                status.set('Mic off. ' + ('Reply ready to play.' if state['reply'] else 'Turn finished.'))
        set_buttons()

    def start():
        if start_button.instate(('disabled',)) or not is_enabled() or not permission.get():
            return
        selected = devices.current()
        if not 0 <= selected < len(state['devices']):
            return
        turn_id = uuid.uuid4().hex
        cancelled = threading.Event()
        state['turn_id'], state['cancel_event'], state['reply'] = turn_id, cancelled, None
        permission.set(False)
        if not player.stop():
            state['playback_uncertain'] = True
            state['turn_id'] = state['cancel_event'] = None
            status.set('Windows could not stop reply playback. No microphone request was made.')
            set_buttons()
            return
        status.set('One Live turn in progress. Speak, or choose Interrupt.')
        set_buttons()
        device_id = state['devices'][selected][0]
        submit_job(lambda result, error: finish_turn(turn_id, result, error),
                   lambda: request_voice_turn(client, device_id, turn_id, cancelled))

    def play():
        if play_button.instate(('disabled',)) or not is_enabled():
            return
        try:
            player.play(state['reply'])
            status.set('Mic off. Playing reply; Interrupt stops playback.')
        except (OSError, RuntimeError, EOFError, wave.Error):
            status.set('Windows could not play the reply.')

    def toggle_mute():
        state['muted'] = not state['muted']
        mute_button.configure(text='Unmute' if state['muted'] else 'Mute')
        if state['muted']:
            stop(leave=False)
            if not state['turn_id'] and not state['playback_uncertain']:
                status.set('Muted. Microphone will not start.')
        elif not (state['blocked'] or state['playback_uncertain']):
            status.set('Unmuted. Microphone stays off until you start a turn.')
        set_buttons()

    def tick():
        if state['visible'] and not is_enabled():
            stop()
        while True:
            try:
                callback, value, error = jobs.get_nowait()
            except queue.Empty:
                break
            callback(value, error)
        root.after(100, tick)

    permission_box = ttk.Checkbutton(parent, text='Allow Google Gemini audio for one turn',
                                     variable=permission, command=set_buttons)
    permission_box.pack(anchor='w')
    row = ttk.Frame(parent)
    row.pack(fill='x', pady=8)
    start_button = ttk.Button(row, text='Start Live turn', command=start, state='disabled')
    start_button.pack(side='left')
    interrupt_button = ttk.Button(row, text='Interrupt', command=lambda: stop(leave=False), state='disabled')
    interrupt_button.pack(side='left')
    mute_button = ttk.Button(row, text='Mute', command=toggle_mute)
    mute_button.pack(side='left')
    play_button = ttk.Button(parent, text='Play reply', command=play, state='disabled')
    play_button.pack(anchor='w')
    ttk.Button(parent, text='Check readiness', command=refresh).pack(anchor='w', pady=(4, 6))
    ttk.Label(parent, textvariable=status, wraplength=275, justify='left').pack(anchor='w')
    devices.bind('<<ComboboxSelected>>', lambda _event: set_buttons())
    root.after(100, tick)
    return refresh, stop, toggle_mute
