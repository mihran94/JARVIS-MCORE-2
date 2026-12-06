"""The new desktop capabilities, against controlled Windows facts.

No real window, no real screen and no real desktop are involved: the window API and
UI Automation are replaced with controlled fakes, so the logic is proved on every
platform. What is proved here is the logic, not Windows.
"""

from __future__ import annotations

import sys
import types

import pytest

from jarvis.control.adapters import windows
from jarvis.core.errors import Refused


class FakeElementInfo:
    def __init__(self, name='', control_type='Button', automation_id='', enabled=True, pid=42):
        self.name = name
        self.control_type = control_type
        self.automation_id = automation_id
        self.enabled = enabled
        self.process_id = pid


class FakeRectangle:
    def __init__(self, left=10, top=20, width=300, height=200):
        self.left = left
        self.top = top

    def width(self):
        return self.width_value

    def height(self):
        return self.height_value


class FakeElement:
    def __init__(self, name, control_type='Button', automation_id='', children=None, pid=42):
        self.element_info = FakeElementInfo(name, control_type, automation_id, True, pid)
        self._children = children or []

    def children(self):
        return list(self._children)

    def rectangle(self):
        rectangle = FakeRectangle()
        rectangle.width_value = 300
        rectangle.height_value = 200
        return rectangle


class FakeUiaWindow:
    """Stands in for the pywinauto wrapper, which carries the element info too."""

    def __init__(self, element):
        self._element = element

    @property
    def element_info(self):
        return self._element.element_info

    def children(self):
        return self._element.children()

    def rectangle(self):
        return self._element.rectangle()

    def descendants(self, control_type=None):
        found = []

        def walk(element):
            found.append(element)
            for child in element.children():
                walk(child)

        walk(self._element)
        if control_type is None:
            return found
        return [
            item
            for item in found
            if item.element_info.control_type == control_type
        ]


def _install(monkeypatch, *, element, placement=(0, 9), rect=(100, 200, 700, 600), metrics=None):
    """Install the controlled Windows facts the adapter reads."""
    pywinauto = types.ModuleType('pywinauto')

    class Desktop:
        def __init__(self, backend=None):
            self.backend = backend

        def window(self, handle):
            return FakeUiaWindow(element)

    pywinauto.Desktop = Desktop
    pywinauto_keyboard = types.ModuleType('pywinauto.keyboard')
    pywinauto_keyboard.send_keys = lambda *args, **kwargs: None
    pywinauto.keyboard = pywinauto_keyboard

    win32gui = types.ModuleType('win32gui')
    win32gui.GetWindowRect = lambda hwnd: rect
    win32gui.IsWindow = lambda hwnd: True
    win32gui.GetWindowPlacement = lambda hwnd: placement
    win32gui.ShowWindow = lambda hwnd, cmd: None

    win32con = types.ModuleType('win32con')
    win32con.SW_SHOWMINIMIZED = 9
    win32con.SW_RESTORE = 8
    win32con.GW_OWNER = 4

    win32api = types.ModuleType('win32api')
    win32api.SM_XVIRTUALSCREEN = 76
    win32api.SM_YVIRTUALSCREEN = 77
    win32api.SM_CXVIRTUALSCREEN = 78
    win32api.SM_CYVIRTUALSCREEN = 79
    values = metrics or {
        win32api.SM_XVIRTUALSCREEN: 0,
        win32api.SM_YVIRTUALSCREEN: 0,
        win32api.SM_CXVIRTUALSCREEN: 3840,
        win32api.SM_CYVIRTUALSCREEN: 2160,
    }
    win32api.GetSystemMetrics = lambda index: values.get(index, 0)

    win32process = types.ModuleType('win32process')
    win32process.GetWindowThreadProcessId = lambda hwnd: (7, 42)

    monkeypatch.setitem(sys.modules, 'pywinauto', pywinauto)
    monkeypatch.setitem(sys.modules, 'pywinauto.keyboard', pywinauto_keyboard)
    monkeypatch.setitem(sys.modules, 'win32gui', win32gui)
    monkeypatch.setitem(sys.modules, 'win32con', win32con)
    monkeypatch.setitem(sys.modules, 'win32api', win32api)
    monkeypatch.setitem(sys.modules, 'win32process', win32process)
    return win32gui


def test_the_ui_tree_names_the_elements_and_their_rectangles(monkeypatch):
    element = FakeElement(
        'Untitled - Notepad',
        control_type='Window',
        children=[
            FakeElement('Save', control_type='Button', automation_id='1'),
            FakeElement('File name:', control_type='Edit', automation_id='1148'),
        ],
    )
    _install(monkeypatch, element=element)
    adapter = windows.WindowsAdapter()

    tree = adapter.get_ui_tree(100)
    assert tree['name'] == 'Untitled - Notepad'
    assert tree['control_type'] == 'Window'
    assert tree['rect']['width'] == 300
    names = [child['name'] for child in tree['children']]
    assert 'Save' in names
    assert 'File name:' in names


def test_an_element_is_found_by_name_type_or_automation_id(monkeypatch):
    element = FakeElement(
        'Untitled - Notepad',
        control_type='Window',
        children=[FakeElement('Save', control_type='Button', automation_id='1')],
    )
    _install(monkeypatch, element=element)
    adapter = windows.WindowsAdapter()

    assert adapter.find_element(100, name='save')['automation_id'] == '1'
    assert adapter.find_element(100, control_type='Button') is not None
    assert adapter.find_element(100, automation_id='1') is not None
    assert adapter.find_element(100, name='Close') is None


def test_an_element_search_without_a_query_is_refused(monkeypatch):
    element = FakeElement('Untitled - Notepad', control_type='Window')
    _install(monkeypatch, element=element)
    adapter = windows.WindowsAdapter()
    with pytest.raises(Refused) as exc:
        adapter.find_element(100)
    assert exc.value.code == 'element_query_empty'


def test_a_minimised_window_is_restored_and_a_normal_one_is_not(monkeypatch):
    element = FakeElement('Untitled - Notepad', control_type='Window')
    _install(monkeypatch, element=element, placement=(0, 9))
    adapter = windows.WindowsAdapter()
    assert adapter.restore_window(100) is True

    _install(monkeypatch, element=element, placement=(0, 5))
    assert adapter.restore_window(100) is False


def test_the_virtual_desktop_is_the_union_of_the_monitors(monkeypatch):
    element = FakeElement('Untitled - Notepad', control_type='Window')
    _install(monkeypatch, element=element)
    adapter = windows.WindowsAdapter()
    assert adapter.virtual_screen() == (0, 0, 3840, 2160)


def test_a_point_inside_a_window_maps_to_the_absolute_screen(monkeypatch):
    element = FakeElement('Untitled - Notepad', control_type='Window')
    _install(monkeypatch, element=element, rect=(100, 200, 700, 600))
    adapter = windows.WindowsAdapter()
    assert adapter.map_point(100, 10, 20) == (110, 220)


def test_a_capture_without_the_imaging_stack_refuses_instead_of_pretending(monkeypatch):
    element = FakeElement('Untitled - Notepad', control_type='Window')
    _install(monkeypatch, element=element)
    monkeypatch.setitem(sys.modules, 'win32ui', None)
    adapter = windows.WindowsAdapter()
    with pytest.raises(Refused) as exc:
        adapter.capture_window(100)
    assert exc.value.code == 'capture_not_supported'
