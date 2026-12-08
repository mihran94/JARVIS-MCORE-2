"""The Windows adapter must measure identity before reading controls or sending input.

Native identity measurement is replaced with controlled facts: no live desktop input.
"""

from __future__ import annotations

import pytest

from jarvis.control.adapters import windows
from jarvis.control.adapters.base import UnsupportedTarget
from jarvis.control.models import ControlAction, ControlActionKind, ControlTarget


@pytest.fixture
def target():
    return ControlTarget(target_id='reviewed', app_id='notepad', pid=42, hwnd=100,
                         process_name='notepad.exe', window_title='Untitled - Notepad')


def test_exact_live_process_identity_is_accepted(target, monkeypatch):
    monkeypatch.setattr(windows, '_window_identity', lambda _: (42, 'notepad.exe', 'Untitled - Notepad'))
    windows.WindowsAdapter()._assert_window_identity(target)


@pytest.mark.parametrize('actual', [
    (43, 'notepad.exe', 'Untitled - Notepad'),
    (42, 'chrome.exe', 'Untitled - Notepad'),
    (42, 'notepad.exe', 'Different reviewed document'),
    (42, '', 'Untitled - Notepad'),
])
def test_changed_identity_is_refused_before_control_read_or_input(target, monkeypatch, actual):
    monkeypatch.setattr(windows, '_window_identity', lambda _: actual)
    adapter = windows.WindowsAdapter()
    # Refusal happens before win32gui/pywinauto are imported by observe/perform.
    with pytest.raises(UnsupportedTarget):
        adapter.observe(target)
    action = ControlAction(kind=ControlActionKind.TYPE_TEXT, target=target, text='must not be typed')
    result = adapter.perform(action, None)
    assert not result.ok and result.error_code == 'target_identity_mismatch'


def test_missing_native_identity_is_a_refusal(target, monkeypatch):
    def unavailable(_):
        raise OSError('measurement unavailable')

    monkeypatch.setattr(windows, '_window_identity', unavailable)
    with pytest.raises(UnsupportedTarget):
        windows.WindowsAdapter().observe(target)


@pytest.mark.parametrize('field', ['pid', 'hwnd'])
def test_unmeasured_target_cannot_reach_the_os(target, monkeypatch, field):
    def forbidden(_):
        pytest.fail('unmeasured target reached the native lookup')

    monkeypatch.setattr(windows, '_window_identity', forbidden)
    with pytest.raises(UnsupportedTarget):
        windows.WindowsAdapter()._assert_window_identity(target.model_copy(update={field: None}))


def test_repeated_enumeration_preserves_same_window_identity(monkeypatch):
    import sys
    from types import SimpleNamespace

    snapshot = SimpleNamespace(title='Untitled - Notepad', created=20.0)
    monkeypatch.setattr(windows, 'os', SimpleNamespace(name='nt'))
    monkeypatch.setattr(windows, '_foreground_hwnd', lambda: 100)
    monkeypatch.setattr(windows, '_dpi_for_window', lambda hwnd: 1.0)
    monkeypatch.setitem(sys.modules, 'win32gui', SimpleNamespace(
        EnumWindows=lambda callback, extra: callback(100, extra),
        IsWindowVisible=lambda hwnd: True,
        GetWindowText=lambda hwnd: snapshot.title,
        GetClassName=lambda hwnd: 'Notepad',
        GetWindowRect=lambda hwnd: (0, 0, 640, 480),
    ))
    monkeypatch.setitem(sys.modules, 'win32process', SimpleNamespace(GetWindowThreadProcessId=lambda hwnd: (5, 42)))
    monkeypatch.setitem(sys.modules, 'psutil', SimpleNamespace(
        Process=lambda pid: SimpleNamespace(name=lambda: 'notepad.exe', create_time=lambda: snapshot.created),
    ))

    adapter = windows.WindowsAdapter()
    original = adapter.list_targets()[0]
    assert adapter.list_targets()[0].identity() == original.identity()
    snapshot.title = 'New title - Notepad'
    assert adapter.list_targets()[0].identity() == original.identity()
    snapshot.created += 1
    assert adapter.list_targets()[0].identity() != original.identity()


def test_native_text_readback_decodes_all_utf16_code_units(monkeypatch):
    import sys
    from types import SimpleNamespace

    expected = 'JARVIS — தமிழ் 😀'
    payload = expected.encode('utf-16-le')
    units = len(payload) // 2

    def send_message(handle, message, size, buffer):
        if message == 1:
            return units
        assert size == units + 1
        buffer[:len(payload)] = payload
        return units

    monkeypatch.setitem(sys.modules, 'win32con', SimpleNamespace(WM_GETTEXTLENGTH=1, WM_GETTEXT=2))
    monkeypatch.setitem(sys.modules, 'win32gui', SimpleNamespace(
        SendMessage=send_message, PyMakeBuffer=lambda size: memoryview(bytearray(size)),
    ))
    assert windows.WindowsAdapter()._read_native_text(100) == expected
