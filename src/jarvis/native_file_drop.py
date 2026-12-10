"""Receive an Explorer drop on one native Tk control; never open the dropped path."""
from __future__ import annotations

import re
import sys
import unicodedata
from contextlib import suppress
from pathlib import PureWindowsPath

_DROP_FILES = 0x0233
_NC_DESTROY = 0x0082


def drop_label(paths: tuple[str, ...]) -> str:
    if len(paths) != 1:
        return 'Drop one local file or folder at a time.'
    path = paths[0]
    if not re.match(r'^[A-Za-z]:[\\/]', path) or len(path) > 32767:
        return 'Choose a local file or folder.'
    name = PureWindowsPath(path).name
    if not name or name in ('.', '..') or ':' in name:
        return 'Choose a local file or folder.'
    cleaned = ''.join(c for c in name if unicodedata.category(c) not in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp'))
    if not cleaned.strip():
        return 'Choose a local file or folder.'
    return (cleaned[:120] + ('…' if len(cleaned) > 120 else '') + ' (selected only)')


def attach_file_drop(widget, receive):
    """Return a detach callback or None. Must run on the Tk window thread."""
    if sys.platform != 'win32':
        return None

    import ctypes as c
    from ctypes import wintypes as w
    from tkinter import TclError

    shell = c.WinDLL('shell32', use_last_error=True)
    controls = c.WinDLL('comctl32', use_last_error=True)
    proc_type = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM, c.c_size_t, c.c_size_t)

    def bind(dll, name, args, result):
        fn = getattr(dll, name)
        fn.argtypes, fn.restype = args, result
        return fn

    accept = bind(shell, 'DragAcceptFiles', [w.HWND, w.BOOL], None)
    query = bind(shell, 'DragQueryFileW', [w.HANDLE, w.UINT, w.LPWSTR, w.UINT], w.UINT)
    finish = bind(shell, 'DragFinish', [w.HANDLE], None)
    install = bind(controls, 'SetWindowSubclass', [w.HWND, proc_type, c.c_size_t, c.c_size_t], w.BOOL)
    remove = bind(controls, 'RemoveWindowSubclass', [w.HWND, proc_type, c.c_size_t], w.BOOL)
    forward = bind(controls, 'DefSubclassProc', [w.HWND, w.UINT, w.WPARAM, w.LPARAM], c.c_ssize_t)
    handle = widget.winfo_id()
    attached = False

    def detach():
        nonlocal attached
        if attached:
            accept(handle, False)
            remove(handle, dispatch, 1)
            attached = False

    @proc_type
    def dispatch(hwnd, message, wp, lp, _subclass_id, _data):
        if message == _NC_DESTROY:
            detach()
        if message != _DROP_FILES:
            return forward(hwnd, message, wp, lp)
        paths = ()
        try:
            if wp and query(wp, 0xFFFFFFFF, None, 0) == 1:
                size = query(wp, 0, None, 0)
                if 0 < size <= 32767:
                    buffer = c.create_unicode_buffer(size + 1)
                    if query(wp, 0, buffer, len(buffer)) == size:
                        paths = (buffer.value,)
        finally:
            if wp:
                finish(wp)
        # Keep Tk work out of the native window callback.
        with suppress(RuntimeError, TclError):
            widget.after_idle(lambda: receive(paths) if attached else None)
        return 0

    if not install(handle, dispatch, 1, 0):
        return None
    attached = True
    accept(handle, True)
    return detach
