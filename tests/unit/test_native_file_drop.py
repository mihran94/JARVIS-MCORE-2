from __future__ import annotations

import sys

import pytest

from jarvis.native_file_drop import attach_file_drop, drop_label


def test_drop_label_keeps_only_safe_bounded_basename():
    assert drop_label((r'C:\temp\Project notes.txt',)) == 'Project notes.txt (selected only)'
    assert drop_label((r'C:\temp\Folder',)) == 'Folder (selected only)'
    assert drop_label((r'C:\file' + '\u202e' + '.txt',)) == 'file.txt (selected only)'
    assert len(drop_label(('C:\\' + 'x' * 310,))) < 150
    for value in (r'\\server\share\x', r'C:relative.txt', 'https://a/b', r'C:\file:alternate'):
        assert drop_label((value,)) == 'Choose a local file or folder.'
    assert drop_label(('a', 'b')) == 'Drop one local file or folder at a time.'


@pytest.mark.skipif(sys.platform != 'win32', reason='Win32 file drop')
def test_real_windows_drop_message_to_tk_widget():
    import ctypes as c
    import tkinter as tk
    from ctypes import wintypes as w

    class DropFiles(c.Structure):
        _fields_ = [('offset', w.DWORD), ('point', w.POINT),
                    ('nonclient', w.BOOL), ('wide', w.BOOL)]

    def bind(dll, name, args, restype):
        fn = getattr(dll, name)
        fn.argtypes, fn.restype = args, restype
        return fn

    memory, ui = c.WinDLL('kernel32'), c.WinDLL('user32')
    alloc = bind(memory, 'GlobalAlloc', [w.UINT, c.c_size_t], w.HGLOBAL)
    lock = bind(memory, 'GlobalLock', [w.HGLOBAL], c.c_void_p)
    unlock = bind(memory, 'GlobalUnlock', [w.HGLOBAL], w.BOOL)
    send = bind(ui, 'SendMessageW', [w.HWND, w.UINT, w.WPARAM, w.LPARAM], c.c_ssize_t)
    received = []
    root = tk.Tk()
    root.withdraw()
    try:
        label = tk.Label(root)
        label.pack()
        root.update_idletasks()
        detach = attach_file_drop(label, lambda paths: received.append(drop_label(paths)))
        assert detach is not None

        def drop(*paths):
            names = ('\0'.join(paths) + '\0\0').encode('utf-16-le')
            header = bytes(DropFiles(c.sizeof(DropFiles), w.POINT(), False, True))
            data = header + names
            handle = alloc(0x42, len(data))
            assert handle
            address = lock(handle)
            assert address
            c.memmove(address, data, len(data))
            unlock(handle)
            assert send(label.winfo_id(), 0x0233, handle, 0) == 0
            root.update_idletasks()

        drop(r'C:\fixture\example.txt')
        drop(r'C:\fixture\a.txt', r'C:\fixture\b.txt')
        assert received == ['example.txt (selected only)', 'Drop one local file or folder at a time.']
        detach()
        detach()
    finally:
        root.destroy()
