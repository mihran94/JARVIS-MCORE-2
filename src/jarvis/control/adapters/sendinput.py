"""Native Windows SendInput.

The control engine already sends input through pywinauto, which drives the same
Windows input queue. This module exists for the cases where the pointer and the
keyboard have to be moved as one atomic, normalised input stream: it builds the
INPUT structures that SendInput accepts, and it never sends anything by itself.

The structure building is plain ctypes and is therefore exercised on every platform,
including CI. Nothing here talks to a window, and nothing here is a second
automation system: the adapter that owns the desktop decides whether to use it.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

#: The documented input event types.
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

#: Mouse movement is normalised to the virtual desktop, so this is the flag that
#: makes the coordinates independent of the monitor layout.
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800

#: Keyboard events.
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
KEYEVENTF_EXTENDEDKEY = 0x0001

#: The virtual desktop is 65536 units wide and high in normalised coordinates.
VIRTUAL_DESKTOP_UNITS = 65536


class MOUSEINPUT(ctypes.Structure):
    """The documented mouse event payload."""

    _fields_ = [
        ('dx', wintypes.LONG),
        ('dy', wintypes.LONG),
        ('mouseData', wintypes.DWORD),
        ('dwFlags', wintypes.DWORD),
        ('time', wintypes.DWORD),
        ('dwExtraInfo', ctypes.POINTER(wintypes.ULONG)),
    ]


class KEYBDINPUT(ctypes.Structure):
    """The documented keyboard event payload."""

    _fields_ = [
        ('wVk', wintypes.WORD),
        ('wScan', wintypes.WORD),
        ('dwFlags', wintypes.DWORD),
        ('time', wintypes.DWORD),
        ('dwExtraInfo', ctypes.POINTER(wintypes.ULONG)),
    ]


class HARDWAREINPUT(ctypes.Structure):
    """The documented hardware event payload."""

    _fields_ = [
        ('uMsg', wintypes.DWORD),
        ('wParamL', wintypes.WORD),
        ('wParamH', wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [
        ('mi', MOUSEINPUT),
        ('ki', KEYBDINPUT),
        ('hi', HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    """One documented input event."""

    _anonymous_ = ('union',)
    _fields_ = [
        ('type', wintypes.DWORD),
        ('union', _INPUTUNION),
    ]


def normalise_point(x: int, y: int, *, virtual: tuple[int, int, int, int]) -> tuple[int, int]:
    """Map a point on the virtual desktop to the normalised SendInput coordinates.

    The virtual desktop is the union of every monitor, so a point outside it is
    refused by the caller rather than clamped here: a clamped point would silently
    click something else.
    """
    left, top, width, height = virtual
    if width <= 0 or height <= 0:
        raise ValueError('the virtual desktop has no area')
    if not (left <= x < left + width and top <= y < top + height):
        raise ValueError(f'the point ({x}, {y}) is outside the virtual desktop')
    nx = int((x - left) * VIRTUAL_DESKTOP_UNITS / width)
    ny = int((y - top) * VIRTUAL_DESKTOP_UNITS / height)
    return max(0, min(VIRTUAL_DESKTOP_UNITS - 1, nx)), max(0, min(VIRTUAL_DESKTOP_UNITS - 1, ny))


def mouse_move(x: int, y: int, *, virtual: tuple[int, int, int, int]) -> INPUT:
    """One absolute mouse movement over the virtual desktop."""
    nx, ny = normalise_point(x, y, virtual=virtual)
    event = INPUT(type=INPUT_MOUSE)
    event.mi = MOUSEINPUT(
        dx=nx,
        dy=ny,
        mouseData=0,
        dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
        time=0,
        dwExtraInfo=None,
    )
    return event


def mouse_button(button: str, *, down: bool) -> INPUT:
    """One mouse button press or release."""
    flags = {
        ('left', True): MOUSEEVENTF_LEFTDOWN,
        ('left', False): MOUSEEVENTF_LEFTUP,
        ('right', True): MOUSEEVENTF_RIGHTDOWN,
        ('right', False): MOUSEEVENTF_RIGHTUP,
    }
    try:
        flag = flags[(button, down)]
    except KeyError:
        raise ValueError(f'unsupported mouse button: {button}') from None
    event = INPUT(type=INPUT_MOUSE)
    event.mi = MOUSEINPUT(
        dx=0,
        dy=0,
        mouseData=0,
        dwFlags=flag,
        time=0,
        dwExtraInfo=None,
    )
    return event


def mouse_wheel(delta: int) -> INPUT:
    """One wheel notch. The sign is the documented direction."""
    event = INPUT(type=INPUT_MOUSE)
    event.mi = MOUSEINPUT(
        dx=0,
        dy=0,
        mouseData=ctypes.c_ulong(delta).value & 0xFFFFFFFF,
        dwFlags=MOUSEEVENTF_WHEEL,
        time=0,
        dwExtraInfo=None,
    )
    return event


def key_scan(scan_code: int, *, up: bool = False, extended: bool = False) -> INPUT:
    """One key event addressed by its scan code.

    A scan code is used rather than a virtual key, so the key is produced by the
    keyboard layout of the owner rather than by the active layout of the process.
    """
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_EXTENDEDKEY if extended else 0)
    if up:
        flags |= KEYEVENTF_KEYUP
    event = INPUT(type=INPUT_KEYBOARD)
    event.ki = KEYBDINPUT(
        wVk=0,
        wScan=scan_code,
        dwFlags=flags,
        time=0,
        dwExtraInfo=None,
    )
    return event


def send_events(events: list[INPUT]) -> int:
    """Send the built events through SendInput and return how many were accepted.

    This is the only place that touches the desktop, and it is only reached on
    Windows.
    """
    if not events:
        return 0
    import os

    if os.name != 'nt':
        raise RuntimeError('SendInput is only available on Windows')
    array = (INPUT * len(events))(*events)
    sent: int = ctypes.windll.user32.SendInput(  # type: ignore[attr-defined]
        len(events), ctypes.byref(array), ctypes.sizeof(INPUT)
    )
    return int(sent)


def available() -> tuple[bool, str]:
    """Whether SendInput can be used here, and why not when it cannot."""
    import os

    if os.name != 'nt':
        return False, 'SendInput is only available on Windows'
    try:
        probe = ctypes.windll.user32.SendInput
    except Exception as exc:  # noqa: BLE001 - any failure means it is unavailable
        return False, f'SendInput is unavailable: {exc}'
    return bool(probe), 'SendInput is available'
