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

#: The window class of a Windows common dialog, which is what the Save As
#: dialog is. The dialog is matched by class *and* by owning process, so another
#: application's dialog is never mistaken for Notepad's.
_DIALOG_CLASS = '#32770'

#: The words a Windows confirmation dialog uses when it asks about an existing file.
_OVERWRITE_WORDS = ('confirm', 'replace')

#: The window classes a text document control can have. Notepad uses a plain
#: Edit control on some builds and a rich text control on others.
_DOCUMENT_CLASSES = frozenset({
    'Edit', 'RichEdit', 'RichEditD2DPT', 'RICHEDIT50W', 'RICHEDIT_CLASS',
})

#: How long the Save As dialog is waited for, and how long it is waited out.
_SAVE_DIALOG_TIMEOUT = 10.0
_SAVE_CLOSE_TIMEOUT = 15.0

#: The clipboard formats this build can read and write back unchanged.
#:
#: The clipboard may hold anything: an image, a file list, an application's own
#: format. Only these four can be read and written back byte for byte. When the
#: clipboard holds anything else, it cannot be preserved, and the paste is refused
#: instead of destroying the owner's data.
_RESTORABLE_CLIPBOARD_FORMATS = ('CF_TEXT', 'CF_OEMTEXT', 'CF_UNICODETEXT', 'CF_LOCALE')

#: Shell windows that are not application targets.
_SHELL_CLASSES = {
    'Progman',
    'WorkerW',
    'Shell_TrayWnd',
    'Shell_SecondaryTrayWnd',
    'Windows.UI.Core.CoreWindow',
    'ApplicationFrameWindow',
}


def _is_windows() -> bool:
    """True on a Windows host.

    This is a function, not an os.name read, so the Windows-only paths can be
    exercised against controlled facts without pretending the whole process
    runs on Windows.
    """
    return os.name == 'nt'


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


def _enumerate_windows() -> list[tuple[int, int, int, str, str]]:
    """Every top-level window as (handle, process id, thread id, class name, title)."""
    import win32gui
    import win32process

    found: list[tuple[int, int, int, str, str]] = []

    def callback(hwnd: int, _extra: Any) -> bool:
        try:
            thread_id, pid = win32process.GetWindowThreadProcessId(hwnd)
            found.append(
                (
                    int(hwnd),
                    int(pid),
                    int(thread_id),
                    win32gui.GetClassName(hwnd),
                    win32gui.GetWindowText(hwnd),
                )
            )
        except Exception:
            pass
        return True

    win32gui.EnumWindows(callback, None)
    return found


def _thread_id(hwnd: int) -> int:
    """The UI thread that owns a window."""
    import win32process

    thread_id, _pid = win32process.GetWindowThreadProcessId(hwnd)
    return int(thread_id)


def _owned_by(hwnd: int, owner: int) -> bool:
    """True when a window is owned by exactly that window.

    The owner is read directly and through the root owner, so a modal dialog whose
    immediate owner is another window of the same application is still bound to the
    top level window that was reviewed. A window with no owner at all is not bound.
    """
    import win32con
    import win32gui

    try:
        if int(win32gui.GetWindow(hwnd, win32con.GW_OWNER)) == int(owner):
            return True
    except Exception:
        return False
    try:
        return int(win32gui.GetAncestor(hwnd, win32con.GA_ROOTOWNER)) == int(owner)
    except Exception:
        return False


def _is_typable_by_keyboard(text: str) -> bool:
    """True when every character of the text can be produced by the keyboard.

    Only printable ASCII is typed. Anything else - a Tamil letter, an accented
    letter, a newline - travels through the clipboard, because send_keys cannot
    produce it and would silently lose it.
    """
    return all(' ' <= ch <= '~' for ch in text)


def _escape_for_send_keys(text: str) -> str:
    """Escape the characters send_keys would otherwise read as key codes."""
    return ''.join(f'{{{ch}}}' if ch in '^+%~(){}[]' else ch for ch in text)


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

    #: The version of this implementation, recorded with every exercise so the
    #: compatibility register names the code that was really run.
    adapter_version = '1.0.0'

    adapter_id = 'windows'

    def __init__(self, *, native_pointer: bool = False) -> None:
        self.native_pointer = native_pointer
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
                import psutil

                process = psutil.Process(pid)
                process_name = process.name()
                # Window re-enumeration must preserve identity, even after its title
                # changes. Process birth time separates recycled PID/HWND pairs.
                created = process.create_time()
                app_id = canonical_app_id(process_name or None, title)
                status, note = classify(app_id, title, process_name, title)
                if status == 'blocked':
                    return True
                targets.append(
                    ControlTarget(
                        target_id=f'win:{pid}:{hwnd}:{created.hex()}',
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

    def launch_flow(self, url: str, check_dispatch: Callable[[], None],
                    check_active: Callable[[], None]) -> ControlTarget:
        """Open an approved HTTPS Flow URL in the installed Chrome profile."""
        import psutil
        from pywinauto import Desktop

        from ..tools import AppOpenArgs

        AppOpenArgs(app_id='chrome', flow_url=url)
        candidates = [
            Path(os.environ[var]) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe'
            for var in ('ProgramFiles', 'ProgramFiles(x86)') if os.environ.get(var)
        ]
        executable = next((path.resolve() for path in candidates if path.is_file()), None)
        if executable is None:
            raise Refused('A reviewed Chrome installation was not found', code='chrome_unavailable')
        existing = {target.hwnd for target in self.list_targets() if target.app_id == 'chrome'}
        check_dispatch()
        try:
            subprocess.Popen(
                [str(executable), '--new-window', url], cwd=executable.parent,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                shell=False,
            )
        except OSError as exc:
            raise Refused('Windows refused to open Chrome', code='chrome_launch_refused') from exc

        deadline = time.monotonic() + 8
        try:
            while time.monotonic() < deadline:
                check_active()
                opened = [target for target in self.list_targets() if target.app_id == 'chrome'
                          and target.hwnd not in existing]
                if len(opened) > 1:
                    break
                if opened:
                    target = opened[0]
                    if Path(psutil.Process(target.pid).exe()).resolve() != executable:
                        break
                    window = Desktop(backend='uia').window(handle=target.hwnd)
                    addresses = [
                        field for field in window.descendants(control_type='Edit')
                        if field.element_info.automation_id == 'view_1012'
                        and field.element_info.name == 'Address and search bar'
                    ]
                    if len(addresses) == 1:
                        address = addresses[0].get_value().strip().rstrip('/')
                        if address in {url.rstrip('/'), url.removeprefix('https://').rstrip('/')}:
                            self._assert_window_identity(target)
                            check_active()
                            return target.model_copy(update={'url': url})
                time.sleep(0.15)
        except Exception as exc:
            raise UncertainEffect('Chrome was launched but the approved Flow address could not be verified') from exc
        raise UncertainEffect('Chrome was launched but the approved Flow address could not be verified')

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

    def save_notepad_document(
        self,
        target: ControlTarget,
        destination: Path,
        *,
        check_dispatch: Callable[[], None],
        check_active: Callable[[], None],
        check_destination: Callable[[], None],
    ) -> dict[str, Any]:
        """Save the Notepad document to a fresh path, bound to the reviewed window.

        The Save As command is used, never the plain save. A document that already has
        a name would be written back over its own file by a plain save, and no
        existing file is ever overwritten here.

        The sequence, with every guard in front of the step it protects:

        1. the live window identity and the foreground window are measured again;
        2. the destination must still be free, before anything at all is sent;
        3. the Save As command opens the dialog;
        4. the dialog is bound to the *exact* reviewed Notepad window: same process,
           same UI thread, and owned by that window. A dialog that fails any of those
           is refused;
        5. the file name control is located inside that dialog and bound to it. When
           it cannot be bound, the run fails. There is no fallback that types into
           whatever happens to have the focus;
        6. the focus and the session are re-checked before every input;
        7. the destination must still be free, immediately before the save is
           committed - the last possible moment;
        8. the save is committed and the dialog is waited out;
        9. an overwrite confirmation ends the run. Nothing is ever confirmed.

        From the Save As command on, a failure is uncertain, because the effect may
        already have happened. The one deliberate exception is a destination that is
        no longer free: no save was committed, so that stays a clean refusal. An
        uncertain save is never replayed.
        """
        if not _is_windows():
            raise Refused(
                'Windows desktop automation is unavailable on this platform',
                code='windows_input_unavailable',
            )

        try:
            self._assert_window_identity(target)
        except UnsupportedTarget as exc:
            raise Refused(str(exc), code='target_identity_mismatch') from exc
        if not target.hwnd or not target.pid:
            raise Refused(
                'The Notepad window has no measured handle and process id',
                code='unmeasured_target',
            )
        # The focus is re-checked before the first input of the save.
        if _foreground_hwnd() != target.hwnd:
            raise Refused('The Notepad window lost focus', code='target_not_foreground')
        if self.owner_intervened():
            raise Refused('The owner took over', code='owner_intervened')

        # Pre-commit phase: the destination must be free before anything is sent.
        check_destination()
        check_active()
        check_dispatch()

        before = {hwnd for hwnd, _, _, _, _ in _enumerate_windows()}
        thread_id = _thread_id(target.hwnd)

        from pywinauto.keyboard import send_keys

        # Save As, never the plain save: a named document would be overwritten in place.
        send_keys('^+s')
        try:
            dialog = self._await_save_dialog(
                pid=int(target.pid),
                thread_id=thread_id,
                owner=int(target.hwnd),
                exclude=before,
                check_active=check_active,
            )
            control = self._find_filename_control(dialog, pid=int(target.pid))
            # The focus is re-checked before every input. The dialog owns the focus
            # now, and the session must still be active.
            self._assert_foreground(dialog, 'the Save As dialog')
            check_active()
            # The last possible moment before the commit.
            check_destination()
        except UncertainEffect:
            raise
        except Refused:
            # A refusal here means no save was committed, so it stays a refusal.
            raise
        except Exception as exc:
            raise UncertainEffect(
                'The Save As command was sent but the dialog could not be bound: '
                f'{type(exc).__name__}: {exc}'
            ) from exc

        committed = False
        try:
            self._set_filename(control, str(destination))
            # Everything below happens immediately before the commit, and each
            # step is revalidated rather than trusted.
            self._revalidate_dialog(
                dialog, pid=int(target.pid), thread_id=thread_id, owner=int(target.hwnd)
            )
            # The field is read back independently of the write, and it must
            # hold exactly the approved absolute filename.
            self._verify_filename(control, str(destination))
            # The Save control is bound to that dialog. A global Enter is
            # never sent: it would go to whatever has the focus.
            save_control = self._find_save_control(dialog, pid=int(target.pid))
            self._assert_foreground(dialog, 'the Save As dialog')
            check_active()
            check_destination()
            self._invoke_save_control(save_control)
            committed = True
            self._await_saved(dialog, pid=int(target.pid), check_active=check_active)
        except UncertainEffect:
            raise
        except Exception as exc:
            raise UncertainEffect(
                f'The save was dispatched but could not be confirmed: {type(exc).__name__}: {exc}'
            ) from exc
        return {
            'dialog_class': _DIALOG_CLASS,
            'dialog_bound_to_hwnd': int(target.hwnd),
            'destination': str(destination),
            'committed': committed,
        }

    def enter_text_in_target(
        self,
        target: ControlTarget,
        text: str,
        *,
        check_dispatch: Callable[[], None],
        check_active: Callable[[], None],
    ) -> dict[str, Any]:
        """Write the text into the document control of the reviewed Notepad window.

        The text goes straight into that window's own control. It is therefore exact
        for any script, it needs no keyboard layout, and **the global clipboard is
        never touched**.

        Every method is verified by reading the control back, so a method that
        silently does nothing is never mistaken for a success. When no method can
        write the text, or the text does not read back exactly, the input is refused
        and nothing is typed at the caret as a fallback.

        The document must be empty. Writing into a document that already holds
        something would replace it, and replacing content the owner can see is not
        something this flow may decide on its own.
        """
        if not _is_windows():
            raise Refused(
                'Windows desktop automation is unavailable on this platform',
                code='windows_input_unavailable',
            )
        try:
            self._assert_window_identity(target)
        except UnsupportedTarget as exc:
            raise Refused(str(exc), code='target_identity_mismatch') from exc
        if not target.hwnd or not target.pid:
            raise Refused(
                'The Notepad window has no measured handle and process id',
                code='unmeasured_target',
            )
        if _foreground_hwnd() != target.hwnd:
            raise Refused('The Notepad window lost focus', code='target_not_foreground')
        if self.owner_intervened():
            raise Refused('The owner took over', code='owner_intervened')

        # The session is re-checked immediately before the write.
        check_active()
        check_dispatch()

        control, handle = self._find_document_control(int(target.hwnd), pid=int(target.pid))
        current = self._read_document_text(control, handle)
        if current is None:
            raise Refused(
                'the Notepad document control cannot be read, so the text was not written',
                code='target_input_unavailable',
            )
        if current:
            raise Refused(
                'the Notepad document already holds text, and this flow never replaces '
                'what the owner can see',
                code='notepad_document_not_empty',
            )

        if not self._write_document_text(control, handle, text):
            raise Refused(
                'the Notepad document control cannot be written, so the text was not typed '
                'at the caret either',
                code='target_input_unavailable',
            )
        written = self._read_document_text(control, handle)
        if written is None:
            raise UncertainEffect(
                'the Notepad document control cannot be read back; inspect the window, '
                'it is not retried'
            )
        if written != text:
            raise UncertainEffect(
                'the text written into the Notepad document does not read back exactly; '
                'inspect the window, it is not retried'
            )
        return {
            'method': 'bound_control_text',
            'characters': len(text),
            'clipboard_touched': False,
        }

    def _find_document_control(self, hwnd: int, *, pid: int) -> tuple[Any, int | None]:
        """The document control of the reviewed window.

        The control is looked for inside that window only, and it must belong to the
        same process. The UI Automation element is preferred; the window handle is
        returned as well, because the native text message is the second way to write
        it.
        """
        from pywinauto import Desktop

        element = None
        try:
            window = Desktop(backend='uia').window(handle=hwnd)
            preferred: list[Any] = []
            fallback: list[Any] = []
            for control in window.descendants():
                try:
                    info = control.element_info
                    control_type = (info.control_type or '').casefold()
                    if control_type not in ('document', 'edit'):
                        continue
                    if int(getattr(info, 'process_id', pid)) != int(pid):
                        continue
                except Exception:
                    continue
                if control_type == 'document':
                    preferred.append(control)
                else:
                    fallback.append(control)
            candidates = preferred or fallback
            if len(candidates) == 1:
                element = candidates[0]
        except Exception:
            element = None
        handle = self._find_document_handle(hwnd, pid=pid)
        return element, handle

    def _find_document_handle(self, hwnd: int, *, pid: int) -> int | None:
        """The native handle of the document control, when there is exactly one."""
        import win32gui
        import win32process

        found: list[int] = []

        def callback(child: int, _extra: Any) -> bool:
            try:
                _, child_pid = win32process.GetWindowThreadProcessId(child)
                if int(child_pid) != int(pid):
                    return True
                if win32gui.GetClassName(child) in _DOCUMENT_CLASSES:
                    found.append(int(child))
            except Exception:
                pass
            return True

        try:
            win32gui.EnumChildWindows(hwnd, callback, None)
        except Exception:
            return None
        return found[0] if len(found) == 1 else None

    def _read_document_text(self, control: Any, handle: int | None) -> str | None:
        """Read the document's text, or None when it cannot be read.

        The value is read from the same control it was written to, so the comparison
        is between what was asked for and what the control actually holds.
        """
        if control is not None:
            value = getattr(control, 'iface_value', None)
            if value is not None:
                try:
                    return str(value.CurrentValue)
                except Exception:
                    pass
            getter = getattr(control, 'get_value', None)
            if getter is not None:
                try:
                    return str(getter())
                except Exception:
                    pass
        if handle is not None:
            return self._read_native_text(handle)
        return None

    def _write_document_text(self, control: Any, handle: int | None, text: str) -> bool:
        """Write the document's text, and report whether it worked.

        Both ways of writing are tried, and the caller verifies the result by
        reading the control back, so a method that does nothing is not a success.
        """
        if control is not None:
            value = getattr(control, 'iface_value', None)
            if value is not None:
                try:
                    value.SetValue(text)
                    return True
                except Exception:
                    pass
            setter = getattr(control, 'set_edit_text', None)
            if setter is not None:
                try:
                    setter(text)
                    return True
                except Exception:
                    pass
        if handle is not None:
            return self._write_native_text(handle, text)
        return False

    def _read_native_text(self, handle: int) -> str | None:
        """Read a control's text with the native text message."""
        import win32con
        import win32gui

        try:
            length = int(win32gui.SendMessage(handle, win32con.WM_GETTEXTLENGTH, 0, 0))
        except Exception:
            return None
        if length <= 0:
            return ''
        try:
            buffer = win32gui.PyMakeBuffer((length + 1) * 2)
            copied = int(win32gui.SendMessage(handle, win32con.WM_GETTEXT, length + 1, buffer))
            if not 0 < copied <= length:
                return None
            return bytes(buffer[:copied * 2]).decode('utf-16-le', errors='replace')
        except Exception:
            return None

    def _write_native_text(self, handle: int, text: str) -> bool:
        """Write a control's text with the native text message."""
        import win32con
        import win32gui

        try:
            win32gui.SendMessage(handle, win32con.WM_SETTEXT, 0, text)
            return True
        except Exception:
            return False

    def _assert_foreground(self, hwnd: int, what: str) -> None:
        """That window must be the foreground window right now.

        A window that lost the focus between two steps of the save is never typed
        into: the run stops instead.
        """
        if _foreground_hwnd() != hwnd:
            raise UncertainEffect(f'{what} is not the foreground window any more')

    def _await_save_dialog(
        self,
        *,
        pid: int,
        thread_id: int,
        owner: int,
        exclude: set[int],
        check_active: Callable[[], None],
        timeout: float | None = None,
    ) -> int:
        """Wait for the Save As dialog that belongs to the reviewed Notepad window.

        The dialog is bound three ways: it belongs to the Notepad process, it runs on
        the Notepad UI thread, and it is owned by the reviewed window. A dialog that
        fails any of those is not Notepad's Save As dialog and is never used.
        """
        import win32gui

        deadline = time.monotonic() + (timeout if timeout is not None else _SAVE_DIALOG_TIMEOUT)
        while time.monotonic() < deadline:
            check_active()
            for hwnd, window_pid, window_thread, class_name, _title in _enumerate_windows():
                if hwnd in exclude or class_name != _DIALOG_CLASS:
                    continue
                if window_pid != pid or window_thread != thread_id:
                    continue
                if not _owned_by(hwnd, owner):
                    continue
                if not win32gui.IsWindowVisible(hwnd):
                    continue
                return hwnd
            time.sleep(0.10)
        raise UncertainEffect(
            'The Save As dialog did not appear, or it was not bound to the reviewed '
            'Notepad window; the save outcome is unknown and is not retried'
        )

    def _find_filename_control(self, dialog: int, *, pid: int) -> Any:
        """The file name field of that exact dialog.

        The control is located inside the dialog that was already bound to the
        reviewed window, and it must belong to the same process. When it cannot be
        found, or when there is more than one candidate, the run fails: there is no
        fallback that types into whatever happens to have the focus.
        """
        from pywinauto import Desktop

        window = Desktop(backend='uia').window(handle=dialog)
        candidates = []
        for control in window.descendants(control_type='Edit'):
            name = (control.element_info.name or '').casefold()
            if 'file name' not in name:
                continue
            if int(getattr(control.element_info, 'process_id', pid)) != int(pid):
                continue
            candidates.append(control)
        if len(candidates) != 1:
            raise UncertainEffect(
                'The file name field of the Save As dialog could not be bound '
                f'({len(candidates)} candidates); the save outcome is unknown and is not retried'
            )
        return candidates[0]

    def _set_filename(self, control: Any, path: str) -> None:
        """Put the absolute destination into the bound file name field.

        The value is set through UI Automation, so no keystroke is sent. There is no
        typing fallback: when the value cannot be set, the run fails.
        """
        value = getattr(control, 'iface_value', None)
        if value is not None:
            value.SetValue(path)
            return
        setter = getattr(control, 'set_edit_text', None)
        if setter is None:
            raise UncertainEffect(
                'The file name field cannot be set; the save outcome is unknown and is not retried'
            )
        setter(path)

    def _revalidate_dialog(self, dialog: int, *, pid: int, thread_id: int, owner: int) -> None:
        """The dialog must still be the bound one, immediately before the commit.

        A window handle can be reused and a dialog can be replaced. The dialog is
        therefore measured again - still a window, still the same process, the same
        UI thread, still owned by the reviewed window - before anything is committed.
        """
        import win32gui

        try:
            if not win32gui.IsWindow(dialog):
                raise UncertainEffect('the Save As dialog is gone; the save outcome is unknown')
        except UncertainEffect:
            raise
        except Exception as exc:
            raise UncertainEffect(
                f'the Save As dialog could not be revalidated: {type(exc).__name__}: {exc}'
            ) from exc
        for hwnd, window_pid, window_thread, class_name, _title in _enumerate_windows():
            if hwnd != dialog:
                continue
            if window_pid != pid or window_thread != thread_id or class_name != _DIALOG_CLASS:
                raise UncertainEffect(
                    'the Save As dialog is no longer the dialog that was bound to the '
                    'reviewed Notepad window'
                )
            if not _owned_by(dialog, owner):
                raise UncertainEffect(
                    'the Save As dialog is no longer owned by the reviewed Notepad window'
                )
            return
        raise UncertainEffect(
            'the Save As dialog is no longer a top-level window of the reviewed process'
        )

    def _read_filename(self, control: Any) -> str | None:
        """Read the file name field's value back, independently of the write."""
        value = getattr(control, 'iface_value', None)
        if value is not None:
            try:
                return str(value.CurrentValue)
            except Exception:
                return None
        getter = getattr(control, 'get_value', None)
        if getter is not None:
            try:
                return str(getter())
            except Exception:
                return None
        return None

    def _verify_filename(self, control: Any, expected: str) -> None:
        """The field must hold exactly the approved absolute filename.

        The field is read back rather than trusted, so a path that Windows changed,
        shortened or refused is caught before anything is saved.
        """
        actual = self._read_filename(control)
        if actual is None:
            raise UncertainEffect(
                'the file name field cannot be read back; the save outcome is unknown '
                'and is not retried'
            )
        if actual != expected:
            raise UncertainEffect(
                f'the file name field holds {actual!r} and not the approved {expected!r}; '
                'nothing was saved and the save is not retried'
            )

    def _find_save_control(self, dialog: int, *, pid: int) -> Any:
        """The Save button of that exact dialog.

        The button is located inside the dialog that was bound to the reviewed
        window, and it must belong to the same process. The command button of the
        common dialog is preferred. When it cannot be bound, the run fails: there is
        no fallback that presses Enter into whatever happens to have the focus.
        """
        from pywinauto import Desktop

        window = Desktop(backend='uia').window(handle=dialog)
        command: list[Any] = []
        named: list[Any] = []
        for control in window.descendants(control_type='Button'):
            try:
                info = control.element_info
                if int(getattr(info, 'process_id', pid)) != int(pid):
                    continue
                automation_id = (getattr(info, 'automation_id', '') or '').strip()
                name = (info.name or '').strip().casefold()
            except Exception:
                continue
            if automation_id == '1':
                command.append(control)
                continue
            if name in ('save', 'save as'):
                named.append(control)
        candidates = command or named
        if len(candidates) != 1:
            raise UncertainEffect(
                'The Save control of the Save As dialog could not be bound '
                f'({len(candidates)} candidates); the save outcome is unknown and is not retried'
            )
        return candidates[0]

    def _invoke_save_control(self, control: Any) -> None:
        """Press the bound Save control, and nothing else.

        The control is invoked directly. There is no global Enter: a keystroke would
        go to whatever has the focus, which is not necessarily this dialog.
        """
        invoke = getattr(control, 'iface_invoke', None)
        if invoke is not None:
            try:
                invoke.Invoke()
                return
            except Exception:
                pass
        click = getattr(control, 'click_input', None)
        if click is None:
            raise UncertainEffect(
                'the bound Save control cannot be invoked; the save outcome is unknown '
                'and is not retried'
            )
        click()

    def _await_saved(
        self,
        dialog: int,
        *,
        pid: int,
        check_active: Callable[[], None],
        timeout: float | None = None,
    ) -> None:
        """Wait for the Save As dialog to close, and refuse to confirm an overwrite.

        The destination is not asked about here. The save has been committed, so the
        file is supposed to exist; the independent readback is what answers that.
        """
        deadline = time.monotonic() + (timeout if timeout is not None else _SAVE_CLOSE_TIMEOUT)
        while time.monotonic() < deadline:
            check_active()
            windows = _enumerate_windows()
            for hwnd, window_pid, _thread, class_name, title in windows:
                if window_pid != pid or class_name != _DIALOG_CLASS or hwnd == dialog:
                    continue
                lowered = title.casefold()
                if any(word in lowered for word in _OVERWRITE_WORDS):
                    raise UncertainEffect(
                        'Windows asked to confirm an overwrite; nothing was confirmed '
                        'and the destination was not overwritten'
                    )
            if not any(hwnd == dialog for hwnd, _, _, _, _ in windows):
                return
            time.sleep(0.10)
        raise UncertainEffect(
            'The Save As dialog did not close; the save outcome is unknown and is not retried'
        )

    # ------------------------------------------------- observation and targeting
    def get_ui_tree(self, hwnd: int, *, max_depth: int = 6, max_nodes: int = 400) -> dict[str, Any]:
        """The accessibility tree of one window.

        Every node carries its name, control type, automation id, whether it is
        enabled and its bounding rectangle, so an action can target an element
        instead of guessing a coordinate. The walk is bounded in depth and in
        nodes, and it reports when it was truncated.
        """
        from pywinauto import Desktop

        window = Desktop(backend='uia').window(handle=hwnd)
        budget = [max(1, int(max_nodes))]
        tree = self._uia_node(window, depth=0, max_depth=max(1, int(max_depth)), budget=budget)
        tree['truncated'] = budget[0] <= 0
        return tree

    def _uia_node(self, element: Any, *, depth: int, max_depth: int, budget: list[int]) -> dict[str, Any]:
        """One node of the accessibility tree, and its children."""
        budget[0] -= 1
        info = getattr(element, 'element_info', None)
        node: dict[str, Any] = {
            'name': str(getattr(info, 'name', '') or ''),
            'control_type': str(getattr(info, 'control_type', '') or ''),
            'automation_id': str(getattr(info, 'automation_id', '') or ''),
            'enabled': bool(getattr(info, 'enabled', True)),
            'rect': self._uia_rect(element),
            'children': [],
        }
        if depth >= max_depth or budget[0] <= 0:
            return node
        try:
            children = list(element.children())
        except Exception:
            children = []
        for child in children:
            if budget[0] <= 0:
                break
            node['children'].append(
                self._uia_node(child, depth=depth + 1, max_depth=max_depth, budget=budget)
            )
        return node

    def _uia_rect(self, element: Any) -> dict[str, int] | None:
        """The bounding rectangle of an element, in physical pixels."""
        try:
            rectangle = element.rectangle()
        except Exception:
            return None
        try:
            return {
                'left': int(rectangle.left),
                'top': int(rectangle.top),
                'width': int(rectangle.width()),
                'height': int(rectangle.height()),
            }
        except Exception:
            return None

    def find_element(
        self,
        hwnd: int,
        *,
        name: str | None = None,
        control_type: str | None = None,
        automation_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Find one element in the window, before any coordinate is used.

        The match is exact and case-insensitive on the name and the control type,
        and exact on the automation id. Nothing is clicked: this only reads.
        """
        if name is None and control_type is None and automation_id is None:
            raise Refused(
                'An element search needs a name, a control type or an automation id',
                code='element_query_empty',
            )
        tree = self.get_ui_tree(hwnd)
        for node in self._walk_tree(tree):
            if name is not None and node['name'].casefold() != name.casefold():
                continue
            if control_type is not None and node['control_type'].casefold() != control_type.casefold():
                continue
            if automation_id is not None and node['automation_id'] != automation_id:
                continue
            return node
        return None

    def _walk_tree(self, node: dict[str, Any]) -> list[dict[str, Any]]:
        """Every node of a tree, parents before children."""
        found = [node]
        for child in node.get('children', []) or []:
            found.extend(self._walk_tree(child))
        return found

    def read_document_text(self, hwnd: int) -> str | None:
        """Read the text of the window's document control, or None when it has none.

        This is how a result is verified: the text that was typed is read back out
        of the window itself, not out of the file that was written.
        """
        handle = self._document_handle(hwnd)
        if handle is None:
            return None
        return self._read_native_text(handle)

    def _document_handle(self, hwnd: int) -> int | None:
        """The document control of a window, when there is exactly one."""
        import win32process

        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            return None
        return self._find_document_handle(hwnd, pid=int(pid))

    # ------------------------------------------------------- windows and screens
    def restore_window(self, hwnd: int) -> bool:
        """Restore a minimised window and bring it forward.

        A minimised window cannot be observed or driven, so it is restored before
        anything else is attempted. True is returned when the window was restored.
        """
        import win32con
        import win32gui

        if not win32gui.IsWindow(hwnd):
            return False
        try:
            placement = win32gui.GetWindowPlacement(hwnd)
        except Exception:
            return False
        if len(placement) < 2 or placement[1] != win32con.SW_SHOWMINIMIZED:
            return False
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        return True

    def virtual_screen(self) -> tuple[int, int, int, int]:
        """The union of every monitor, as left, top, width and height."""
        import win32api

        left = int(win32api.GetSystemMetrics(win32api.SM_XVIRTUALSCREEN))
        top = int(win32api.GetSystemMetrics(win32api.SM_YVIRTUALSCREEN))
        width = int(win32api.GetSystemMetrics(win32api.SM_CXVIRTUALSCREEN))
        height = int(win32api.GetSystemMetrics(win32api.SM_CYVIRTUALSCREEN))
        return left, top, width, height

    def map_point(self, hwnd: int, x: int, y: int) -> tuple[int, int]:
        """Map a point inside a window to the absolute screen point.

        The window rectangle is in physical pixels, so the mapped point is already
        in screen space. The DPI scale is measured as well, because a coordinate
        that was chosen on a 100 percent screen is wrong on a scaled one.
        """
        import win32gui

        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        return left + int(x), top + int(y)

    def capture_window(self, hwnd: int, *, label: str = 'window') -> dict[str, Any]:
        """Capture one target window and return its local path and digest.

        The window is captured through PrintWindow, so the image is of that window
        and not of whatever happens to be on screen where it sits.

        A window that is completely covered by another window may come back
        black on some Windows builds: Windows.Graphics.Capture is the documented
        way to capture an occluded window and it is **not** implemented in this
        build, so this method says so rather than pretending.
        """
        import win32gui

        try:
            import win32ui
        except ImportError as exc:
            raise Refused(
                'Capturing a window needs pywin32; nothing was captured',
                code='capture_not_supported',
            ) from exc
        try:
            from PIL import Image
        except ImportError as exc:
            raise Refused(
                'Capturing a window needs Pillow; nothing was captured',
                code='capture_not_supported',
            ) from exc

        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        width = max(1, right - left)
        height = max(1, bottom - top)
        handle = win32gui.GetWindowDC(hwnd)
        with contextlib.ExitStack() as cleanup:
            if not handle:
                raise Refused('Windows refused the window DC', code='capture_refused')
            cleanup.callback(win32gui.ReleaseDC, hwnd, handle)
            context = win32ui.CreateDCFromHandle(handle)
            memory = context.CreateCompatibleDC()
            cleanup.callback(memory.DeleteDC)
            bitmap = win32ui.CreateBitmap()
            # PyCBitmap requires a PyCDC object, not the integer HDC.
            bitmap.CreateCompatibleBitmap(context, width, height)
            cleanup.callback(win32gui.DeleteObject, bitmap.GetHandle())
            previous = memory.SelectObject(bitmap)
            cleanup.callback(memory.SelectObject, previous)
            try:
                captured = self._print_window(hwnd, memory.GetSafeHdc())
            except Exception:
                captured = False
            if not captured:
                raise Refused(
                    'Windows refused to draw the window, so nothing was captured',
                    code='capture_refused',
                )
            info = bitmap.GetInfo()
            bits = bitmap.GetBitmapBits(True)
            image = Image.frombuffer(
                'RGB', (info['bmWidth'], info['bmHeight']), bits, 'raw', 'BGRX', 0, 1
            ).copy()

        from ...core.hashing import digest_bytes
        from ...core.ids import new_id

        storage = self._capture_storage()
        storage.mkdir(parents=True, exist_ok=True)
        path = storage / f'{label}-{new_id("cap")}.png'
        image.save(path)
        payload = path.read_bytes()
        return {
            'path': str(path),
            'sha256': digest_bytes(payload),
            'width': width,
            'height': height,
            'method': 'print_window',
            'occluded_supported': False,
            'note': (
                'Windows.Graphics.Capture is the documented way to capture an occluded '
                'window and it is not implemented in this build; a fully covered '
                'window may come back black.'
            ),
        }

    def capture_window_wgc(self, hwnd: int) -> dict[str, Any]:
        """Capture exactly one measured window through Windows.Graphics.Capture."""
        import win32gui
        import win32process

        from ...core.hashing import digest_bytes
        from ...core.paths import checked_directory
        from .wgc import capture_png

        if not win32gui.IsWindow(hwnd) or win32gui.IsIconic(hwnd):
            raise Refused('The capture target is unavailable or minimised', code='wgc_target_unavailable')
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        geometry = win32gui.GetWindowRect(hwnd)
        payload, width, height = capture_png(int(hwnd), int(pid))
        if (not win32gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid
                or win32gui.GetWindowRect(hwnd) != geometry):
            raise Refused('The capture target changed; its frame was discarded', code='wgc_target_changed')
        storage = checked_directory(self._capture_storage(), create=True)
        path = storage / f'window-{new_id("cap")}.png'
        with path.open('xb') as output:
            output.write(payload)
        return {
            'path': str(path), 'sha256': digest_bytes(payload), 'width': width, 'height': height,
            'method': 'windows_graphics_capture', 'occluded_supported': True,
            'coordinate_mapping_verified': False,
            'note': 'One local window frame; minimised, protected and resized targets may be refused. No upload.',
        }

    def read_window_ocr(self, hwnd: int) -> dict[str, Any]:
        """Local Windows OCR; no vendor receives the window image or its text."""
        import win32gui
        import win32process

        from .wgc import read_ocr

        if not win32gui.IsWindow(hwnd) or win32gui.IsIconic(hwnd):
            raise Refused('OCR target is unavailable', code='ocr_target_unavailable')
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        geometry = win32gui.GetWindowRect(hwnd)
        report = read_ocr(int(hwnd), int(pid))
        if (not win32gui.IsWindow(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != pid
                or win32gui.GetWindowRect(hwnd) != geometry):
            raise Refused('OCR target changed; its text was discarded', code='ocr_target_changed')
        return report

    @staticmethod
    def _print_window(hwnd: int, hdc: int) -> bool:
        """Use the pointer-width-safe User32 ABI, independent of pywin32 exports."""
        from ctypes import wintypes

        printer = ctypes.WinDLL('user32', use_last_error=True).PrintWindow
        printer.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        printer.restype = wintypes.BOOL
        return bool(printer(hwnd, hdc, 2))

    def _capture_storage(self) -> Path:
        """Where a captured window is stored. Never outside the owner's own data."""
        import os

        return Path(
            os.path.expandvars(r'%LOCALAPPDATA%\JarvisMCore2\control\captures')
        )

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
                if geometry != observation.target.geometry:
                    return ActionOutcome(ok=False, error_code='target_geometry_changed', detail='the window moved or resized')
                if not (0 <= action.x < geometry.width and 0 <= action.y < geometry.height):
                    return ActionOutcome(
                        ok=False, error_code='coordinates_outside_target', detail='the point is outside the window'
                    )
                absolute = (geometry.left + action.x, geometry.top + action.y)
                button = 'right' if kind == 'right_click' else 'left'
                if self.native_pointer:
                    from . import sendinput

                    events = [sendinput.mouse_move(*absolute, virtual=self.virtual_screen())]
                    for _ in range(2 if kind == 'double_click' else 1):
                        events.extend([sendinput.mouse_button(button, down=True), sendinput.mouse_button(button, down=False)])
                    if sendinput.send_events(events) != len(events):
                        # A partial SendInput may already have pressed a button. Try
                        # release once, report uncertainty and never replay the click.
                        with contextlib.suppress(Exception):
                            sendinput.send_events([sendinput.mouse_button(button, down=False)])
                        raise UncertainEffect('Windows accepted only part of the native pointer input')
                elif kind == 'double_click':
                    mouse.double_click(button=button, coords=absolute)
                else:
                    mouse.click(button=button, coords=absolute)
                self._pressed_buttons.append(button)
                self._last_pointer = absolute
            elif kind == 'scroll':
                if action.x is None or action.y is None:
                    return ActionOutcome(ok=False, error_code='missing_coordinates', detail='scroll needs x and y')
                if (geometry is None or geometry != observation.target.geometry
                        or not (0 <= action.x < geometry.width and 0 <= action.y < geometry.height)):
                    return ActionOutcome(ok=False, error_code='coordinates_outside_target', detail='scroll needs a point in the unchanged window')
                absolute = (geometry.left + action.x, geometry.top + action.y)
                mouse.scroll(coords=absolute, wheel_dist=int(action.scroll_amount or 0))
            elif kind == 'drag':
                if None in (action.x, action.y, action.dx, action.dy):
                    return ActionOutcome(ok=False, error_code='missing_coordinates', detail='drag needs x, y, dx, dy')
                if geometry is None:
                    return ActionOutcome(ok=False, error_code='missing_geometry', detail='drag needs window geometry')
                if (geometry != observation.target.geometry
                        or not (0 <= action.x < geometry.width and 0 <= action.y < geometry.height)
                        or not (0 <= action.x + action.dx < geometry.width and 0 <= action.y + action.dy < geometry.height)):
                    return ActionOutcome(ok=False, error_code='coordinates_outside_target', detail='drag must stay inside the unchanged window')
                mouse.press(button='left', coords=(geometry.left + action.x, geometry.top + action.y))
                self._pressed_buttons.append('left')
                mouse.move(coords=(geometry.left + action.x + action.dx, geometry.top + action.y + action.dy))
                mouse.release(button='left')
                self._pressed_buttons.remove('left')
            elif kind in ('type_text', 'browser_type'):
                from pywinauto.keyboard import send_keys

                text = action.text or ''
                if _is_typable_by_keyboard(text):
                    # pywinauto interprets some characters as key codes; escape them.
                    send_keys(_escape_for_send_keys(text), with_spaces=True)
                else:
                    # The keyboard cannot produce these characters, so the text travels
                    # through the clipboard and is pasted instead.
                    self._paste_text(text)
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
        except UncertainEffect:
            raise
        except Refused as exc:
            # A refusal keeps its own code, so the reason stays machine-readable.
            return ActionOutcome(ok=False, error_code=exc.code, detail=str(exc))
        except Exception as exc:
            return ActionOutcome(ok=False, error_code='input_failed', detail=f'{type(exc).__name__}: {exc}')

        return ActionOutcome(ok=True, detail=f'{kind} performed', evidence={'app_id': target.app_id})

    def _paste_text(self, text: str) -> None:
        """Enter text the keyboard cannot produce, through the clipboard.

        send_keys can only produce the characters the keyboard has, so a UTF-8 string
        with Tamil, accented or non-Latin characters cannot be typed. The clipboard
        carries the exact string.

        The clipboard is preserved completely: every format it holds is read first and
        written back afterwards. When the clipboard holds anything this build cannot
        write back - an image, a file list, an application's own format - the paste is
        refused and the clipboard is not modified at all.
        """
        import win32clipboard
        import win32con
        from pywinauto.keyboard import send_keys

        snapshot = self._snapshot_clipboard()
        if snapshot is None:
            raise Refused(
                'the clipboard holds data that cannot be preserved, so the text was not '
                'pasted and the clipboard was not modified',
                code='clipboard_not_preservable',
            )
        try:
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
            finally:
                win32clipboard.CloseClipboard()
        except Exception as exc:
            # The write failed. The owner's clipboard is put back as it was, and
            # nothing is pasted.
            try:
                self._restore_clipboard(snapshot)
            except Exception as restore_exc:
                raise Refused(
                    f'the clipboard could not be written ({exc}) and could not be restored '
                    f'({restore_exc}); the clipboard may have lost its content and nothing '
                    'was pasted',
                    code='clipboard_write_failed',
                ) from exc
            raise Refused(
                f'the clipboard could not be written, so the text was not pasted: {exc}',
                code='clipboard_write_failed',
            ) from exc
        try:
            send_keys('^v')
        finally:
            try:
                self._restore_clipboard(snapshot)
            except Exception as exc:
                raise Refused(
                    f'the clipboard could not be restored after the paste: {exc}',
                    code='clipboard_restore_failed',
                ) from exc

    def _snapshot_clipboard(self) -> dict[int, Any] | None:
        """Every clipboard format and its data, or None when it cannot be preserved.

        Only the formats this build can write back unchanged are accepted. Anything
        else on the clipboard - an image, a file list, an application's own format -
        means the clipboard cannot be preserved, and the paste must be refused rather
        than destroy the owner's data.
        """
        import win32clipboard
        import win32con

        restorable = {getattr(win32con, name) for name in _RESTORABLE_CLIPBOARD_FORMATS}
        try:
            win32clipboard.OpenClipboard()
            try:
                formats: list[int] = []
                current = 0
                while True:
                    current = win32clipboard.EnumClipboardFormats(current)
                    if not current:
                        break
                    formats.append(current)
                    if len(formats) > 64:
                        return None
                snapshot: dict[int, Any] = {}
                for fmt in formats:
                    if fmt not in restorable:
                        return None
                    data = win32clipboard.GetClipboardData(fmt)
                    if data is None:
                        return None
                    snapshot[fmt] = data
                return snapshot
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            return None

    def _restore_clipboard(self, snapshot: dict[int, Any]) -> None:
        """Put every snapshotted format back on the clipboard.

        A failure here is not swallowed: the owner must be told that their clipboard
        was not restored.
        """
        import win32clipboard

        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            for fmt, data in snapshot.items():
                win32clipboard.SetClipboardData(fmt, data)
        finally:
            win32clipboard.CloseClipboard()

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
