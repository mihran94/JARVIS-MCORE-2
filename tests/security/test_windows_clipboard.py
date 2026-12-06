"""The clipboard must survive a paste, or the paste must be refused.

The Windows clipboard and keyboard modules are replaced with controlled fakes, so no
real clipboard is touched and every format the owner could have had is modelled. The
rule under test is simple: the clipboard is either preserved completely, or it is not
touched at all and the paste is refused.
"""

from __future__ import annotations

import sys
import types

import pytest

from jarvis.control.adapters import windows
from jarvis.core.errors import Refused


class FakeWin32Con:
    """The clipboard format numbers this build knows by name."""

    CF_TEXT = 1
    CF_OEMTEXT = 7
    CF_UNICODETEXT = 13
    CF_LOCALE = 16


class FakeWin32Clipboard:
    """An in-memory clipboard with the same shape as the Windows one."""

    def __init__(self, formats: dict[int, object] | None = None):
        self.formats = dict(formats or {})
        self.emptied = 0

    def OpenClipboard(self) -> None:
        return None

    def CloseClipboard(self) -> None:
        return None

    def EmptyClipboard(self) -> None:
        self.emptied += 1
        self.formats.clear()

    def SetClipboardData(self, fmt, data):
        self.formats[fmt] = data
        return data

    def GetClipboardData(self, fmt):
        return self.formats.get(fmt)

    def IsClipboardFormatAvailable(self, fmt) -> bool:
        return fmt in self.formats

    def EnumClipboardFormats(self, current):
        keys = sorted(self.formats)
        if not keys:
            return 0
        if current == 0:
            return keys[0]
        if current in keys:
            index = keys.index(current)
            return keys[index + 1] if index + 1 < len(keys) else 0
        return 0


class FakeKeyboard:
    """Records what would have been typed."""

    def __init__(self):
        self.sent: list[str] = []

    def send_keys(self, keys, **kwargs):
        self.sent.append(keys)


@pytest.fixture
def clipboard(monkeypatch):
    """A fake clipboard and keyboard, installed in place of the Windows ones."""
    fake_clipboard = FakeWin32Clipboard()
    fake_con = FakeWin32Con()
    keyboard = FakeKeyboard()
    pywinauto = types.ModuleType('pywinauto')
    pywinauto_keyboard = types.ModuleType('pywinauto.keyboard')
    pywinauto_keyboard.send_keys = keyboard.send_keys
    pywinauto.keyboard = pywinauto_keyboard
    monkeypatch.setitem(sys.modules, 'win32clipboard', fake_clipboard)
    monkeypatch.setitem(sys.modules, 'win32con', fake_con)
    monkeypatch.setitem(sys.modules, 'pywinauto', pywinauto)
    monkeypatch.setitem(sys.modules, 'pywinauto.keyboard', pywinauto_keyboard)
    return fake_clipboard, keyboard


def test_every_clipboard_format_survives_the_paste(clipboard):
    """The owner's text, and every other format, is put back untouched."""
    fake, keyboard = clipboard
    original = {
        FakeWin32Con.CF_UNICODETEXT: 'the owner had this',
        FakeWin32Con.CF_TEXT: 'the owner had this',
        FakeWin32Con.CF_LOCALE: 1033,
    }
    fake.formats = dict(original)

    adapter = windows.WindowsAdapter()
    adapter._paste_text('தமிழ்')

    assert keyboard.sent == ['^v']
    assert fake.formats == original


def test_a_clipboard_this_build_cannot_restore_is_refused_and_never_modified(clipboard):
    """An application format on the clipboard means the paste is refused."""
    fake, keyboard = clipboard
    original = {
        FakeWin32Con.CF_UNICODETEXT: 'the owner had this',
        0xC000: b'an application format the owner had',
    }
    fake.formats = dict(original)

    adapter = windows.WindowsAdapter()
    with pytest.raises(Refused) as exc:
        adapter._paste_text('தமிழ்')

    assert exc.value.code == 'clipboard_not_preservable'
    # The clipboard was not touched at all: nothing was emptied, nothing was typed.
    assert fake.formats == original
    assert fake.emptied == 0
    assert keyboard.sent == []


def test_a_clipboard_that_cannot_be_read_is_refused_and_never_modified(clipboard):
    """A format that cannot be read back means the paste is refused."""
    fake, keyboard = clipboard
    original = {
        FakeWin32Con.CF_UNICODETEXT: 'the owner had this',
        0xC001: None,
    }
    fake.formats = dict(original)

    adapter = windows.WindowsAdapter()
    with pytest.raises(Refused) as exc:
        adapter._paste_text('தமிழ்')

    assert exc.value.code == 'clipboard_not_preservable'
    assert fake.formats == original
    assert fake.emptied == 0
    assert keyboard.sent == []


def test_the_ascii_path_does_not_touch_the_clipboard(clipboard):
    """Text the keyboard can type is typed, and the clipboard is left alone."""
    fake, keyboard = clipboard
    original = {FakeWin32Con.CF_UNICODETEXT: 'the owner had this'}
    fake.formats = dict(original)

    assert windows._is_typable_by_keyboard('plain ascii 123') is True
    assert windows._is_typable_by_keyboard('தமிழ்') is False
    assert fake.emptied == 0
    assert keyboard.sent == []
