"""The Windows Notepad save must refuse before it sends anything it cannot undo.

Native identity and focus are replaced with controlled facts, so no live desktop
input and no real window is involved. The guards under test are the ones that decide
whether a keystroke is sent at all.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.control.adapters import windows
from jarvis.control.models import ControlTarget
from jarvis.core.errors import Refused


@pytest.fixture
def target():
    return ControlTarget(
        target_id='reviewed', app_id='notepad', pid=42, hwnd=100,
        process_name='notepad.exe', window_title='Untitled - Notepad',
    )


def test_the_save_refuses_when_the_notepad_window_is_not_the_foreground(target, monkeypatch):
    """The focus is checked before the first input of the save."""
    monkeypatch.setattr(windows, '_window_identity', lambda _: (42, 'notepad.exe', 'Untitled - Notepad'))
    monkeypatch.setattr(windows, '_is_windows', lambda: True)
    monkeypatch.setattr(windows, '_foreground_hwnd', lambda: 999)
    adapter = windows.WindowsAdapter()
    with pytest.raises(Refused) as exc:
        adapter.save_notepad_document(
            target,
            Path('C:/notepad-live/x.txt'),
            check_dispatch=lambda: None,
            check_active=lambda: None,
            check_destination=lambda: None,
        )
    assert exc.value.code == 'target_not_foreground'


def test_a_taken_destination_stops_the_run_before_anything_is_dispatched(target, monkeypatch):
    """The destination is asked about before the Save As command is sent."""
    monkeypatch.setattr(windows, '_window_identity', lambda _: (42, 'notepad.exe', 'Untitled - Notepad'))
    monkeypatch.setattr(windows, '_is_windows', lambda: True)
    monkeypatch.setattr(windows, '_foreground_hwnd', lambda: 100)
    adapter = windows.WindowsAdapter()
    calls: list[str] = []

    def refuse_destination() -> None:
        calls.append('destination')
        raise Refused('taken', code='destination_exists')

    with pytest.raises(Refused) as exc:
        adapter.save_notepad_document(
            target,
            Path('C:/notepad-live/x.txt'),
            check_dispatch=lambda: calls.append('dispatch'),
            check_active=lambda: calls.append('active'),
            check_destination=refuse_destination,
        )
    assert exc.value.code == 'destination_exists'
    # Nothing else ran, so no keystroke was sent and no window was touched.
    assert calls == ['destination']


def test_a_changed_window_identity_stops_the_run_before_anything_is_dispatched(target, monkeypatch):
    """The live identity is measured again before the save."""
    monkeypatch.setattr(windows, '_window_identity', lambda _: (43, 'notepad.exe', 'Untitled - Notepad'))
    monkeypatch.setattr(windows, '_is_windows', lambda: True)
    monkeypatch.setattr(windows, '_foreground_hwnd', lambda: 100)
    adapter = windows.WindowsAdapter()
    calls: list[str] = []
    with pytest.raises(Refused) as exc:
        adapter.save_notepad_document(
            target,
            Path('C:/notepad-live/x.txt'),
            check_dispatch=lambda: calls.append('dispatch'),
            check_active=lambda: calls.append('active'),
            check_destination=lambda: calls.append('destination'),
        )
    assert exc.value.code == 'target_identity_mismatch'
    assert calls == []


def test_the_save_is_never_available_off_windows(target, monkeypatch):
    """The adapter refuses to pretend it can drive a desktop it cannot see."""
    monkeypatch.setattr(windows, '_is_windows', lambda: False)
    adapter = windows.WindowsAdapter()
    with pytest.raises(Refused) as exc:
        adapter.save_notepad_document(
            target,
            Path('/tmp/notepad-live/x.txt'),
            check_dispatch=lambda: None,
            check_active=lambda: None,
            check_destination=lambda: None,
        )
    assert exc.value.code == 'windows_input_unavailable'
