"""The native SendInput layer builds the documented structures, and nothing else.

These cases run on every platform: the structure building is plain ctypes, and it is
proved here so that the Windows path has a tested foundation even where no desktop
exists.
"""

from __future__ import annotations

import os

import pytest

from jarvis.control.adapters import sendinput


def test_the_normalised_point_is_the_middle_of_the_virtual_desktop():
    x, y = sendinput.normalise_point(1920, 1080, virtual=(0, 0, 3840, 2160))
    assert x == sendinput.VIRTUAL_DESKTOP_UNITS // 2
    assert y == sendinput.VIRTUAL_DESKTOP_UNITS // 2


def test_the_normalised_point_follows_a_monitor_that_is_not_at_the_origin():
    """A second monitor to the left of the origin is mapped, not clamped."""
    x, y = sendinput.normalise_point(-960, 540, virtual=(-1920, 0, 3840, 2160))
    assert 0 <= x < sendinput.VIRTUAL_DESKTOP_UNITS
    assert 0 <= y < sendinput.VIRTUAL_DESKTOP_UNITS


def test_a_point_outside_the_virtual_desktop_is_refused():
    with pytest.raises(ValueError):
        sendinput.normalise_point(4000, 100, virtual=(0, 0, 3840, 2160))
    with pytest.raises(ValueError):
        sendinput.normalise_point(-10, 100, virtual=(0, 0, 3840, 2160))


def test_a_virtual_desktop_without_area_is_refused():
    with pytest.raises(ValueError):
        sendinput.normalise_point(0, 0, virtual=(0, 0, 0, 0))


def test_the_mouse_move_is_absolute_over_the_virtual_desktop():
    event = sendinput.mouse_move(100, 200, virtual=(0, 0, 3840, 2160))
    assert event.type == sendinput.INPUT_MOUSE
    flags = event.mi.dwFlags
    assert flags & sendinput.MOUSEEVENTF_MOVE
    assert flags & sendinput.MOUSEEVENTF_ABSOLUTE
    assert flags & sendinput.MOUSEEVENTF_VIRTUALDESK


def test_the_mouse_buttons_map_to_the_documented_flags():
    assert sendinput.mouse_button('left', down=True).mi.dwFlags == sendinput.MOUSEEVENTF_LEFTDOWN
    assert sendinput.mouse_button('left', down=False).mi.dwFlags == sendinput.MOUSEEVENTF_LEFTUP
    assert sendinput.mouse_button('right', down=True).mi.dwFlags == sendinput.MOUSEEVENTF_RIGHTDOWN
    with pytest.raises(ValueError):
        sendinput.mouse_button('middle', down=True)


def test_a_key_is_addressed_by_its_scan_code():
    event = sendinput.key_scan(30)
    assert event.type == sendinput.INPUT_KEYBOARD
    assert event.ki.wScan == 30
    assert event.ki.wVk == 0
    assert event.ki.dwFlags & sendinput.KEYEVENTF_SCANCODE
    assert not event.ki.dwFlags & sendinput.KEYEVENTF_KEYUP
    released = sendinput.key_scan(30, up=True)
    assert released.ki.dwFlags & sendinput.KEYEVENTF_KEYUP


def test_the_wheel_keeps_the_documented_sign():
    assert sendinput.mouse_wheel(120).mi.mouseData == 120
    assert sendinput.mouse_wheel(-120).mi.mouseData == 0xFFFFFF88


def test_sendinput_is_reported_as_unavailable_off_windows():
    ok, detail = sendinput.available()
    if os.name == 'nt':  # pragma: no cover - the CI legs that reach here are Windows
        assert ok is True
    else:
        assert ok is False
        assert 'Windows' in detail


def test_sending_nothing_is_a_no_op():
    assert sendinput.send_events([]) == 0
