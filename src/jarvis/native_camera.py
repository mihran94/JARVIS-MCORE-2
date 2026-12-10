"""Opt-in, local-only camera view for the native desktop.

OpenCV is optional; the application never installs it or uses a browser fallback.
No frame is saved or sent. The UI holds at most one waiting frame.
"""
from __future__ import annotations

import queue
import threading


class CameraUnavailable(RuntimeError):
    """No supported local camera could be opened."""


def _open_camera():
    try:
        import cv2
    except (ImportError, OSError):
        raise CameraUnavailable(
            'Local camera preview needs the optional OpenCV component. Nothing was opened.'
        ) from None

    capture = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not capture.isOpened():
        capture.release()
        raise CameraUnavailable('Camera not available. Check Windows camera access and other apps.')

    def frame():
        ok, image = capture.read()
        if not ok or image is None:
            return None
        h, w = image.shape[:2]
        scale = min(1.0, 480 / max(w, 1), 300 / max(h, 1))
        if scale < 1:
            w, h = max(1, int(w * scale)), max(1, int(h * scale))
            image = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        return f'P6\n{w} {h}\n255\n'.encode('ascii') + rgb.tobytes()

    return frame, capture.release


class PreviewSession:
    """Capture on one worker; cancellation immediately discards pending frames."""

    def __init__(self, opener=_open_camera, *, idle_wait=0.07):
        self._opener = opener
        self._idle_wait = idle_wait
        self._cancel = threading.Event()
        self._frames: queue.Queue[bytes] = queue.Queue(maxsize=1)
        self.failure: str | None = None
        self.thread = threading.Thread(target=self._run, name='jarvis-native-camera', daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self._cancel.set()
        self._take()

    def _take(self):
        try:
            return self._frames.get_nowait()
        except queue.Empty:
            return None

    def latest(self):
        if self._cancel.is_set():
            return None
        item = self._take()
        return None if self._cancel.is_set() else item

    def _run(self):
        release = None
        try:
            if self._cancel.is_set():
                return
            take_frame, release = self._opener()
            misses = 0
            while not self._cancel.is_set():
                frame = take_frame()
                if self._cancel.is_set():
                    break
                if frame is None:
                    misses += 1
                    if misses >= 5:
                        raise CameraUnavailable('Camera stopped returning images.')
                else:
                    misses = 0
                    self._take()
                    self._frames.put_nowait(frame)
                self._cancel.wait(self._idle_wait)
        except CameraUnavailable as exc:
            if not self._cancel.is_set():
                self.failure = str(exc)
        except Exception:
            if not self._cancel.is_set():
                self.failure = 'Camera could not be used. Check Windows camera permissions.'
        finally:
            try:
                if release is not None:
                    release()
            finally:
                if self._cancel.is_set():
                    self._take()


def attach_camera(parent, root, is_enabled):
    """Create controls without opening the device. Return idempotent stop callback."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    status = tk.StringVar(value='Camera is off.')
    ttk.Label(parent, text='Camera', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
    ttk.Label(parent, text='Local preview only. Nothing is recorded, saved or sent.',
              wraplength=255, justify='left').pack(anchor='w', pady=(5, 8))
    ttk.Label(parent, textvariable=status, wraplength=255,
              justify='left').pack(anchor='w', pady=(0, 6))
    controls = ttk.Frame(parent)
    controls.pack(anchor='w')
    screen = ttk.Label(parent)
    screen.pack(anchor='w', pady=8)
    session = None
    shown = None
    pending = None
    active = False

    def stop():
        nonlocal active, shown, pending
        active = False
        if session is not None:
            session.stop()
        if pending is not None:
            root.after_cancel(pending)
            pending = None
        shown = None
        screen.configure(image='')
        status.set('Camera is off.')
        stop_button.configure(state='disabled')
        start_button.configure(state='normal')

    def tick():
        nonlocal pending, shown
        pending = None
        if not active or not is_enabled():
            stop()
            return
        if not session.thread.is_alive():
            error = session.failure
            stop()
            if error:
                status.set(error)
            return
        frame = session.latest()
        if frame is not None:
            try:
                shown = tk.PhotoImage(master=root, data=frame, format='PPM')
                screen.configure(image=shown)
                status.set('Camera is on. Preview stays on this PC.')
            except tk.TclError:
                stop()
                status.set('Camera image could not be displayed.')
                return
        pending = root.after(100, tick)

    def start():
        nonlocal session, active, pending
        if not is_enabled():
            status.set('Camera is off while the backend is offline or stopped.')
            return
        if session is not None and session.thread.is_alive():
            status.set('Waiting for the previous camera session to close.')
            return
        if not messagebox.askokcancel('Start camera',
                                      'Turn on the default camera for an on-screen preview only?',
                                      parent=root, default='cancel'):
            return
        if not is_enabled():
            stop()
            return
        session = PreviewSession()
        active = True
        status.set('Opening camera…')
        start_button.configure(state='disabled')
        stop_button.configure(state='normal')
        session.start()
        pending = root.after(100, tick)

    start_button = ttk.Button(controls, text='Start camera', command=start)
    start_button.pack(side='left', padx=(0, 6))
    stop_button = ttk.Button(controls, text='Stop camera', command=stop, state='disabled')
    stop_button.pack(side='left')
    return stop
