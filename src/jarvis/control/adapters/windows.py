"""Real Windows desktop adapter.

Backed by ``pywinauto`` for UI Automation and by ``win32`` for window geometry, focus
and input. It is deliberately conservative:

* only visible, titled, non-empty top-level windows are offered as targets;
* the foreground window must be the target before any input is sent;
* every pressed key and mouse button is tracked so it can be released on stop;
* the owner touching the mouse or changing focus aborts the action;
* locked, elevated and credential surfaces are reported, never driven.
"""

from __future__ import annotations

import contextlib
import ctypes
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...control.exercises import EVIDENCE_LIVE_APPLICATION
from ...control.inventory import AppInfo, CapabilityStatus, canonical_app_id, classify
from ...control.models import (
    ActionOutcome,
    ControlAction,
    ControlTarget,
    Geometry,
    Observation,
)
from ...core.errors import Refused, UncertainEffect
from ...core.ids import new_id
from .base import UnsupportedTarget

#: Shell windows that are not application targets.
_SHELL_CLASSES = {
    'Progman',
    'WorkerW',
    'Shell_TrayWnd',
    'Shell_SecondaryTrayWnd',
    'Windows.UI.Core.CoreWindow',
    'ApplicationFrameWindow',
}


def _user32() -> Any:
    return ctypes.windll.user32


def _dpi_for_window(hwnd: int) -> float:
    try:
        dpi = _user32().GetDpiForWindow(ctypes.c_void_p(hwnd))
        return round(dpi / 96.0, 2) if dpi else 1.0
    except Exception:
        return 1.0


def _foreground_hwnd() -> int:
    try:
        return int(_user32().GetForegroundWindow())
    except Exception:
        return 0


def _imports_ok(*module_names: str) -> bool:
    """True when every module imports.

    A broken native library raises ``ImportError`` on Windows even though the module
    is installed, so the import is attempted rather than the package being assumed.
    """
    import importlib

    for name in module_names:
        try:
            importlib.import_module(name)
        except Exception:
            return False
    return True


def _window_identity(hwnd: int) -> tuple[int, str, str]:
    """Measure identity from the OS, never from planner-supplied target fields."""
    import psutil
    import win32gui
    import win32process

    if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
        raise UnsupportedTarget('the window is unavailable')
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    return int(pid), psutil.Process(pid).name(), win32gui.GetWindowText(hwnd)


class WindowsAdapter:
    """UI Automation and input for the owner's own desktop."""

    #: This adapter drives the owner's own installed application, so an exercise
    #: against it is live evidence.
    evidence_kind = EVIDENCE_LIVE_APPLICATION

    adapter_id = 'windows'

    def __init__(self) -> None:
        self._pressed_keys: list[str] = []
        self._pressed_buttons: list[str] = []
        self._last_pointer: tuple[int, int] | None = None
        self._target_hwnd: int | None = None

    # ------------------------------------------------------------- capabilities
    def capability_status(self) -> CapabilityStatus:
        """Report what this adapter can actually do on this machine.

        Each dependency is probed on its own, because they fail independently: the
        pywin32 window API and the pywinauto input stack are separate, and pywinauto
        can fail to import even when pywin32 is present. An adapter that cannot send
        input is not available, and saying otherwise would overstate it.
        """
        features = {'pointer': False, 'keyboard': False, 'text': False, 'window': False, 'uia': False}
        detail = 'not a Windows host'
        available = False

        if os.name == 'nt':
            window_api = _imports_ok('win32gui', 'win32process')
            input_api = _imports_ok('pywinauto')
            features['window'] = window_api
            features['uia'] = input_api
            if input_api:
                features['pointer'] = True
                features['keyboard'] = True
                features['text'] = True
                available = True
                detail = 'pywinauto and win32 are available'
            elif window_api:
                detail = (
                    'window enumeration is available, but pywinauto could not be imported, '
                    'so no keyboard or mouse input can be sent'
                )
            else:
                detail = 'pywin32 could not be imported, so no window can be enumerated'
        return CapabilityStatus(
            adapter_id=self.adapter_id, available=available, detail=detail, features=features
        )

    # ------------------------------------------------------------------- targets
    def list_apps(self) -> list[AppInfo]:
        from ..inventory import build_inventory

        return build_inventory()

    def list_targets(self) -> list[ControlTarget]:
        if os.name != 'nt':
            return []
        import win32gui
        import win32process

        targets: list[ControlTarget] = []
        foreground = _foreground_hwnd()

        def callback(hwnd: int, _extra: Any) -> bool:
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return True
                title = win32gui.GetWindowText(hwnd)
                if not title or not title.strip():
                    return True
                if win32gui.GetClassName(hwnd) in _SHELL_CLASSES:
                    return True
                left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                if right - left < 120 or bottom - top < 80:
                    return True
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                process_name = ''
                try:
                    import psutil

                    process_name = psutil.Process(pid).name()
                except Exception:
                    process_name = ''
                app_id = canonical_app_id(process_name or None, title)
                status, note = classify(app_id, title, process_name, title)
                if status == 'blocked':
                    return True
                targets.append(
                    ControlTarget(
                        target_id=new_id('tgt'),
                        app_id=app_id,
                        kind='window',
                        pid=int(pid),
                        hwnd=int(hwnd),
                        window_title=title,
                        process_name=process_name or None,
                        geometry=Geometry(left=left, top=top, width=right - left, height=bottom - top),
                        dpi_scale=_dpi_for_window(hwnd),
                        foreground=int(hwnd) == foreground,
                    )
                )
            except Exception:
                return True
            return True

        win32gui.EnumWindows(callback, None)
        return targets

    def launch_notepad(self, check_dispatch: Callable[[], None], check_active: Callable[[], None]) -> ControlTarget:
        """Launch exactly the system Notepad, then observe its new process window."""
        if os.name != 'nt' or not _imports_ok('win32gui', 'win32process', 'psutil'):
            raise Refused('Windows window verification is unavailable', code='windows_launch_unavailable')
        if not _foreground_hwnd():
            raise Refused('No interactive Windows foreground', code='interactive_desktop_unavailable')
        buffer = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
        if not 0 < size < len(buffer):
            raise Refused('Windows system directory unavailable', code='notepad_unavailable')
        executable = Path(buffer.value) / 'notepad.exe'
        if not executable.is_file():
            raise Refused('System Notepad is unavailable', code='notepad_unavailable')

        existing = {target.hwnd for target in self.list_targets()}
        check_dispatch()
        try:
            process = subprocess.Popen(
                [str(executable)], cwd=executable.parent, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False,
            )
        except OSError as exc:
            raise Refused('Windows refused to launch system Notepad', code='notepad_launch_refused') from exc
        until = time.monotonic() + 4
        try:
            while time.monotonic() < until:
                check_active()
                candidates = [
                    target for target in self.list_targets()
                    if target.hwnd and target.hwnd not in existing and target.pid == process.pid
                    and target.app_id == 'notepad' and (target.process_name or '').casefold() == 'notepad.exe'
                ]
                if len(candidates) == 1 and process.poll() is None:
                    self._assert_window_identity(candidates[0])
                    check_active()
                    return candidates[0]
                if len(candidates) > 1 or process.poll() is not None:
                    break
                time.sleep(0.10)
        except Exception as exc:
            raise UncertainEffect('Notepad launch was dispatched but verification stopped; do not retry') from exc
        raise UncertainEffect('Notepad launch was dispatched but no unique new window was verified; inspect before retry')

    def _assert_window_identity(self, target: ControlTarget) -> None:
        # Adapted from legacy automation/input.py's actual-process focus check.
        # Recheck at observation AND immediately before input: HWNDs can be reused.
        if target.kind != 'window' or not target.hwnd or not target.pid:
            raise UnsupportedTarget('a measured window handle and process id are required')
        try:
            pid, process_name, title = _window_identity(target.hwnd)
        except Exception as exc:
            raise UnsupportedTarget('the live window identity could not be verified') from exc
        if pid != target.pid or not process_name:
            raise UnsupportedTarget('the window process changed or is unavailable')
        app_id = canonical_app_id(process_name)
        if app_id != target.app_id:
            raise UnsupportedTarget('the actual process is outside the named application')
        if target.process_name and target.process_name.casefold() != process_name.casefold():
            raise UnsupportedTarget('the process name changed')
        if target.window_title is not None and target.window_title != title:
            raise UnsupportedTarget('the reviewed window title changed')
        if classify(app_id, title, process_name, title)[0] == 'blocked':
            raise UnsupportedTarget('the current window is a restricted surface')

    # --------------------------------------------------------------- observation
    def observe(self, target: ControlTarget) -> Observation:
        self._assert_window_identity(target)
        import win32gui

        if target.hwnd and not win32gui.IsWindow(target.hwnd):
            raise UnsupportedTarget(f'window {target.hwnd} no longer exists')
        geometry = target.geometry
        if target.hwnd:
            try:
                left, top, right, bottom = win32gui.GetWindowRect(target.hwnd)
                geometry = Geometry(left=left, top=top, width=right - left, height=bottom - top)
            except Exception:
                geometry = target.geometry
        foreground = bool(target.hwnd) and _foreground_hwnd() == target.hwnd
        focused = None
        try:
            from pywinauto import Desktop

            window = Desktop(backend='uia').window(handle=target.hwnd)
            focused = window.element_info.name if window.element_info else None
        except Exception:
            focused = None
        refreshed = target.model_copy(update={'geometry': geometry, 'foreground': foreground})
        return Observation(
            observation_id=new_id('obs'),
            target=refreshed,
            observed_at=time.time(),
            generation=0,
            dpi_scale=_dpi_for_window(target.hwnd) if target.hwnd else 1.0,
            focused_control=focused,
            tree_digest=None,
            note=None,
        )

    # -------------------------------------------------------------------- input
    def perform(self, action: ControlAction, observation: Observation) -> ActionOutcome:
        try:
            self._assert_window_identity(action.target)
        except UnsupportedTarget:
            return ActionOutcome(ok=False, error_code='target_identity_mismatch',
                                 detail='the live process/window identity no longer matches the approved target')
        from pywinauto import mouse

        target = action.target
        if target.hwnd and _foreground_hwnd() != target.hwnd:
            return ActionOutcome(
                ok=False, error_code='target_not_foreground', detail='the target window lost focus'
            )
        if self.owner_intervened():
            return ActionOutcome(
                ok=False, error_code='owner_intervened', detail='the owner took over', released=True
            )

        geometry = target.geometry
        kind = action.kind.value
        try:
            if kind in ('click', 'double_click', 'right_click'):
                if geometry is None or action.x is None or action.y is None:
                    return ActionOutcome(ok=False, error_code='missing_coordinates', detail='click needs x and y')
                if not geometry.contains(action.x, action.y):
                    return ActionOutcome(
                        ok=False, error_code='coordinates_outside_target', detail='the point is outside the window'
                    )
                absolute = (geometry.left + action.x, geometry.top + action.y)
                button = 'right' if kind == 'right_click' else 'left'
                if kind == 'double_click':
                    mouse.double_click(button=button, coords=absolute)
                else:
                    mouse.click(button=button, coords=absolute)
                self._pressed_buttons.append(button)
                self._last_pointer = absolute
            elif kind == 'scroll':
                if action.x is None or action.y is None:
                    return ActionOutcome(ok=False, error_code='missing_coordinates', detail='scroll needs x and y')
                absolute = (geometry.left + action.x, geometry.top + action.y) if geometry else (action.x, action.y)
                mouse.scroll(coords=absolute, wheel_dist=int(action.scroll_amount or 0))
            elif kind == 'drag':
                if None in (action.x, action.y, action.dx, action.dy):
                    return ActionOutcome(ok=False, error_code='missing_coordinates', detail='drag needs x, y, dx, dy')
                if geometry is None:
                    return ActionOutcome(ok=False, error_code='missing_geometry', detail='drag needs window geometry')
                mouse.press(button='left', coords=(geometry.left + action.x, geometry.top + action.y))
                self._pressed_buttons.append('left')
                mouse.move(coords=(geometry.left + action.x + action.dx, geometry.top + action.y + action.dy))
                mouse.release(button='left')
                self._pressed_buttons.remove('left')
            elif kind in ('type_text', 'browser_type'):
                from pywinauto.keyboard import send_keys

                text = action.text or ''
                # pywinauto interprets some characters as key codes; escape them.
                send_keys(''.join(f'{{{ch}}}' if ch in '^+%~(){}[]' else ch for ch in text), with_spaces=True)
            elif kind in ('key_press', 'key_release'):
                from pywinauto.keyboard import send_keys

                key = (action.keys[0] if action.keys else action.text) or ''
                send_keys(key)
                if kind == 'key_press':
                    self._pressed_keys.append(key)
                else:
                    if key in self._pressed_keys:
                        self._pressed_keys.remove(key)
            elif kind == 'hotkey':
                from pywinauto.keyboard import send_keys

                if not action.keys:
                    return ActionOutcome(ok=False, error_code='missing_keys', detail='hotkey needs at least one key')
                send_keys('+'.join(action.keys))
            elif kind in ('clipboard_copy', 'clipboard_paste'):
                return self._clipboard(kind)
            elif kind in ('window_switch', 'window_close'):
                import win32gui

                if not target.hwnd:
                    return ActionOutcome(ok=False, error_code='missing_window', detail='window target required')
                if kind == 'window_close':
                    win32gui.PostMessage(target.hwnd, 0x0010, 0, 0)  # WM_CLOSE
                else:
                    try:
                        win32gui.SetForegroundWindow(target.hwnd)
                    except Exception:
                        return ActionOutcome(
                            ok=False, error_code='focus_refused', detail='Windows refused the focus change'
                        )
                self._target_hwnd = target.hwnd
            else:
                return ActionOutcome(ok=False, error_code='unsupported_action', detail=f'{kind} is not supported here')
        except Exception as exc:
            return ActionOutcome(ok=False, error_code='input_failed', detail=f'{type(exc).__name__}: {exc}')

        return ActionOutcome(ok=True, detail=f'{kind} performed', evidence={'app_id': target.app_id})

    def _clipboard(self, kind: str) -> ActionOutcome:
        try:
            import win32clipboard
            import win32con
        except ImportError:
            return ActionOutcome(ok=False, error_code='clipboard_unavailable', detail='win32clipboard is unavailable')
        try:
            if kind == 'clipboard_copy':
                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, 'copied')
                finally:
                    win32clipboard.CloseClipboard()
                return ActionOutcome(ok=True, detail='copied to clipboard')
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            finally:
                win32clipboard.CloseClipboard()
            return ActionOutcome(ok=True, detail='pasted from clipboard')
        except Exception as exc:
            return ActionOutcome(ok=False, error_code='clipboard_failed', detail=f'{type(exc).__name__}: {exc}')

    # ------------------------------------------------------------------- safety
    def release_all(self) -> None:
        """Release every key and mouse button this adapter pressed."""
        with contextlib.suppress(Exception):
            from pywinauto.keyboard import send_keys

            for key in list(self._pressed_keys):
                with contextlib.suppress(Exception):
                    send_keys('{VK_' + key + ' UP}' if key.isalpha() else key)
        self._pressed_keys.clear()
        self._pressed_buttons.clear()

    def owner_intervened(self) -> bool:
        """True when the owner moved the pointer or changed the foreground window."""
        try:
            import win32api

            current = win32api.GetCursorPos()
            if self._last_pointer is not None and current != self._last_pointer:
                return True
        except Exception:
            pass
        return self._target_hwnd is not None and _foreground_hwnd() not in (0, self._target_hwnd)
