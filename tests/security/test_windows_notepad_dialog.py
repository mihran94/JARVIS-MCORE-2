"""The Save As sequence must stay bound to the reviewed window, and fail closed.

A controlled fake stands in for the Windows window API and for UI Automation, so the
whole sequence can be exercised without a desktop: the dialog binding, the file name
readback, and the invocation of the bound Save control. No real window, no real
keystroke and no real dialog is involved.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from jarvis.control.adapters import windows
from jarvis.control.models import ControlTarget
from jarvis.core.errors import UncertainEffect

NOTEPAD_HWND = 100
DIALOG_HWND = 200
DESTINATION = 'C:/notepad-live/x.txt'


class FakeWindow:
    """One window in the fake window table."""

    def __init__(self, hwnd, pid, thread, class_name, title, owner=0, visible=True, parent=0):
        self.hwnd = hwnd
        self.pid = pid
        self.thread = thread
        self.class_name = class_name
        self.title = title
        self.owner = owner
        self.visible = visible
        self.parent = parent


class FakeWin32:
    """One window table behind win32gui and win32process."""

    GW_OWNER = 4
    GA_ROOTOWNER = 3

    def __init__(self, window_list):
        self.windows = {window.hwnd: window for window in window_list}

    def remove(self, hwnd):
        self.windows.pop(hwnd, None)

    # -- win32gui ------------------------------------------------------------
    def EnumWindows(self, callback, extra):
        for window in list(self.windows.values()):
            callback(window.hwnd, extra)
        return True

    def EnumChildWindows(self, parent, callback, extra):
        for window in list(self.windows.values()):
            if window.parent == parent:
                callback(window.hwnd, extra)
        return True

    def GetClassName(self, hwnd):
        return self.windows[hwnd].class_name

    def GetWindowText(self, hwnd):
        return self.windows[hwnd].title

    def IsWindowVisible(self, hwnd):
        return self.windows[hwnd].visible

    def IsWindow(self, hwnd):
        return hwnd in self.windows

    def GetWindow(self, hwnd, cmd):
        if cmd == self.GW_OWNER:
            return self.windows[hwnd].owner
        return 0

    def GetAncestor(self, hwnd, cmd):
        if cmd == self.GA_ROOTOWNER:
            return self.windows[hwnd].owner or hwnd
        return 0

    # -- win32process --------------------------------------------------------
    def GetWindowThreadProcessId(self, hwnd):
        window = self.windows[hwnd]
        return window.thread, window.pid


class FakeElementInfo:
    def __init__(self, name='', process_id=42, automation_id='', control_type='Edit'):
        self.name = name
        self.process_id = process_id
        self.automation_id = automation_id
        self.control_type = control_type


class FakeValue:
    """The UI Automation value pattern."""

    def __init__(self, control):
        self._control = control

    def SetValue(self, value):
        self._control.value = value

    @property
    def CurrentValue(self):
        if self._control.readback_value is not None:
            return self._control.readback_value
        return self._control.value


class FakeInvoke:
    """The UI Automation invoke pattern."""

    def __init__(self, control):
        self._control = control

    def Invoke(self):
        self._control.invoked = True
        if self._control.on_invoke is not None:
            self._control.on_invoke()


class FakeControl:
    def __init__(
        self, name, control_type, *, process_id=42, automation_id='', value='',
        readback_value=None, on_invoke=None,
    ):
        self.element_info = FakeElementInfo(name, process_id, automation_id, control_type)
        self.value = value
        self.readback_value = readback_value
        self.on_invoke = on_invoke
        self.invoked = False
        self.iface_value = FakeValue(self)
        self.iface_invoke = FakeInvoke(self)


class FakeUiaWindow:
    def __init__(self, controls):
        self._controls = list(controls)

    def descendants(self, control_type=None):
        if control_type is None:
            return list(self._controls)
        return [c for c in self._controls if c.element_info.control_type == control_type]


class FakeDesktop:
    def __init__(self, windows_by_handle):
        self._windows = windows_by_handle

    def window(self, handle):
        return self._windows[handle]


class FakeKeyboard:
    """Records what would have been typed, and moves the focus like Windows would."""

    def __init__(self, on_send=None):
        self.sent = []
        self.on_send = on_send

    def send_keys(self, keys, **kwargs):
        self.sent.append(keys)
        if self.on_send is not None:
            self.on_send(keys)


def _install(monkeypatch, fake_win32, uia_windows, keyboard):
    win32gui = types.ModuleType('win32gui')
    for name in (
        'EnumWindows', 'EnumChildWindows', 'GetClassName', 'GetWindowText',
        'IsWindowVisible', 'IsWindow', 'GetWindow', 'GetAncestor',
    ):
        setattr(win32gui, name, getattr(fake_win32, name))
    win32process = types.ModuleType('win32process')
    win32process.GetWindowThreadProcessId = fake_win32.GetWindowThreadProcessId
    win32con = types.ModuleType('win32con')
    win32con.GW_OWNER = FakeWin32.GW_OWNER
    win32con.GA_ROOTOWNER = FakeWin32.GA_ROOTOWNER
    win32con.CF_TEXT = 1
    win32con.CF_OEMTEXT = 7
    win32con.CF_UNICODETEXT = 13
    win32con.CF_LOCALE = 16
    pywinauto = types.ModuleType('pywinauto')
    pywinauto.Desktop = lambda backend=None: FakeDesktop(uia_windows)
    pywinauto_keyboard = types.ModuleType('pywinauto.keyboard')
    pywinauto_keyboard.send_keys = keyboard.send_keys
    pywinauto.keyboard = pywinauto_keyboard
    monkeypatch.setitem(sys.modules, 'win32gui', win32gui)
    monkeypatch.setitem(sys.modules, 'win32process', win32process)
    monkeypatch.setitem(sys.modules, 'win32con', win32con)
    monkeypatch.setitem(sys.modules, 'pywinauto', pywinauto)
    monkeypatch.setitem(sys.modules, 'pywinauto.keyboard', pywinauto_keyboard)


@pytest.fixture
def desktop(monkeypatch):
    """A Notepad window, the Save As dialog it opens, and the controls inside it."""
    notepad = FakeWindow(NOTEPAD_HWND, 42, 7, 'Notepad', 'Untitled - Notepad')
    dialog = FakeWindow(DIALOG_HWND, 42, 7, '#32770', 'Save As', owner=NOTEPAD_HWND)
    # The dialog does not exist until the Save As command is sent, exactly as
    # on the real desktop.
    fake_win32 = FakeWin32([notepad])

    foreground = {'hwnd': NOTEPAD_HWND}

    def on_send(keys):
        if keys == '^+s':
            fake_win32.windows[DIALOG_HWND] = dialog
            foreground['hwnd'] = DIALOG_HWND

    keyboard = FakeKeyboard(on_send=on_send)

    filename = FakeControl(name='File name:', control_type='Edit')
    save_button = FakeControl(
        name='Save', control_type='Button', automation_id='1',
        on_invoke=lambda: fake_win32.remove(DIALOG_HWND),
    )
    uia_windows = {
        NOTEPAD_HWND: FakeUiaWindow([]),
        DIALOG_HWND: FakeUiaWindow([filename, save_button]),
    }
    _install(monkeypatch, fake_win32, uia_windows, keyboard)
    monkeypatch.setattr(windows, '_is_windows', lambda: True)
    monkeypatch.setattr(windows, '_SAVE_DIALOG_TIMEOUT', 0.5)
    monkeypatch.setattr(windows, '_SAVE_CLOSE_TIMEOUT', 0.5)
    monkeypatch.setattr(windows, '_foreground_hwnd', lambda: foreground['hwnd'])
    monkeypatch.setattr(
        windows, '_window_identity', lambda _: (42, 'notepad.exe', 'Untitled - Notepad')
    )
    return {
        'win32': fake_win32,
        'keyboard': keyboard,
        'filename': filename,
        'save_button': save_button,
        'uia_windows': uia_windows,
        'foreground': foreground,
        'dialog': dialog,
    }


def _target() -> ControlTarget:
    return ControlTarget(
        target_id='reviewed', app_id='notepad', pid=42, hwnd=NOTEPAD_HWND,
        process_name='notepad.exe', window_title='Untitled - Notepad',
    )


def _save(adapter: windows.WindowsAdapter) -> dict:
    return adapter.save_notepad_document(
        _target(),
        Path(DESTINATION),
        check_dispatch=lambda: None,
        check_active=lambda: None,
        check_destination=lambda: None,
    )


def test_the_bound_save_control_is_used_and_no_global_enter_is_sent(desktop):
    """The save is committed by the dialog's own Save control."""
    adapter = windows.WindowsAdapter()
    detail = _save(adapter)

    assert desktop['save_button'].invoked is True
    assert desktop['keyboard'].sent == ['^+s']
    assert '{ENTER}' not in desktop['keyboard'].sent
    assert detail['committed'] is True
    assert detail['dialog_bound_to_hwnd'] == NOTEPAD_HWND


def test_a_changed_filename_is_refused_before_anything_is_committed(desktop, monkeypatch):
    """The field is read back, and a path that is not the approved one stops the save."""
    desktop['filename'].readback_value = 'C:/somewhere-else/other.txt'
    adapter = windows.WindowsAdapter()
    with pytest.raises(UncertainEffect) as exc:
        _save(adapter)
    assert 'not the approved' in str(exc.value)
    assert desktop['save_button'].invoked is False
    assert '{ENTER}' not in desktop['keyboard'].sent


def test_a_save_control_that_cannot_be_bound_refuses_instead_of_pressing_enter(desktop):
    """No bound control means no fallback keystroke."""
    desktop['uia_windows'][DIALOG_HWND] = FakeUiaWindow([desktop['filename']])
    adapter = windows.WindowsAdapter()
    with pytest.raises(UncertainEffect) as exc:
        _save(adapter)
    assert 'Save control' in str(exc.value)
    assert desktop['save_button'].invoked is False
    assert '{ENTER}' not in desktop['keyboard'].sent


def test_a_dialog_that_is_not_owned_by_the_reviewed_window_is_refused(desktop, monkeypatch):
    """A dialog from somewhere else is never used."""
    desktop['dialog'].owner = 0
    adapter = windows.WindowsAdapter()
    with pytest.raises(UncertainEffect) as exc:
        _save(adapter)
    assert 'not bound' in str(exc.value)
    assert desktop['save_button'].invoked is False


def test_a_dialog_from_another_process_is_refused(desktop):
    """The dialog must belong to the reviewed Notepad process."""
    desktop['dialog'].pid = 99
    desktop['dialog'].thread = 11
    adapter = windows.WindowsAdapter()
    with pytest.raises(UncertainEffect) as exc:
        _save(adapter)
    assert 'not bound' in str(exc.value)
    assert desktop['save_button'].invoked is False
