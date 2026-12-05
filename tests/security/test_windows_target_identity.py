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
