"""A deterministic simulated desktop.

CI and the automated test suite run against this, never against the owner's real mouse
and keyboard. It models the properties the control engine depends on: window identity,
foreground focus, geometry, DPI, an observation that goes stale after any change, an
exclusive input lease, and owner interference.

It can also inject the failure modes the blueprint demands be tested: a locked or
elevated desktop, a stale screen, a focus mismatch, a sudden owner interaction, and a
malicious on-screen instruction.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...control.exercises import EVIDENCE_SIMULATED
from ...control.inventory import AppInfo, CapabilityStatus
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


@dataclass
class SimWindow:
    target_id: str
    app_id: str
    title: str
    process_name: str
    pid: int
    hwnd: int
    geometry: Geometry
    dpi_scale: float = 1.0
    foreground: bool = False
    minimized: bool = False
    locked: bool = False
    elevated: bool = False
    focused_control: str = 'Edit'
    text: str = ''
    on_screen_text: str = ''
    #: The simulated accessibility tree of the window, when a test needs more
    #: than the document control. Each entry is a node with a name, a control
    #: type, an automation id, a rectangle and children.
    controls: list[dict[str, Any]] = field(default_factory=list)



def _one_pixel_png() -> bytes:
    """A real, minimal PNG. A simulated capture writes a real file, not a placeholder."""
    import struct
    import zlib

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack('>I', len(payload))
            + kind
            + payload
            + struct.pack('>I', zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    header = struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)
    pixels = zlib.compress(bytes(3))
    return (
        bytes((137, 80, 78, 71, 13, 10, 26, 10))
        + chunk(b'IHDR', header)
        + chunk(b'IDAT', pixels)
        + chunk(b'IEND', b'')
    )



@dataclass
class SimulatorAdapter:
    """In-process fake desktop used by tests and CI."""

    #: A simulated exercise proves the plumbing, never the application it imitates.
    evidence_kind = EVIDENCE_SIMULATED

    #: The version of this implementation, recorded with every exercise.
    adapter_version = '1.0.0'

    adapter_id: str = 'simulator'
    windows: list[SimWindow] = field(default_factory=list)
    clipboard: str = ''
    generation: int = 1
    owner_interference: bool = False
    released_all: bool = False
    typed_text: list[str] = field(default_factory=list)
    pressed: list[str] = field(default_factory=list)
    clipboard_copies: list[str] = field(default_factory=list)
    #: When set, a file with these bytes appears at the destination after the
    #: file name would have been entered, and before the save is committed.
    appear_after_filename_entry: bytes | None = None
    #: When set, the control does not read back what was written into it.
    corrupt_readback: bool = False

    # ------------------------------------------------------------------ setup
    def add_window(
        self,
        *,
        app_id: str = 'notepad',
        title: str = 'Untitled - Notepad',
        process_name: str = 'notepad.exe',
        pid: int = 4242,
        hwnd: int = 0x10001,
        geometry: Geometry | None = None,
        dpi_scale: float = 1.0,
        foreground: bool = True,
        locked: bool = False,
        elevated: bool = False,
        on_screen_text: str = '',
        controls: list[dict[str, Any]] | None = None,
    ) -> SimWindow:
        window = SimWindow(
            target_id=new_id('tgt'),
            app_id=app_id,
            title=title,
            process_name=process_name,
            pid=pid,
            hwnd=hwnd,
            geometry=geometry or Geometry(left=100, top=100, width=800, height=600),
            dpi_scale=dpi_scale,
            foreground=foreground,
            locked=locked,
            elevated=elevated,
            on_screen_text=on_screen_text,
            controls=list(controls or []),
        )
        self.windows.append(window)
        return window

    # ------------------------------------------------------------- capabilities
    def capability_status(self) -> CapabilityStatus:
        return CapabilityStatus(
            adapter_id=self.adapter_id,
            available=True,
            detail='deterministic simulated desktop',
            features={
                'pointer': True,
                'keyboard': True,
                'text': True,
                'clipboard': True,
                'window': True,
                'browser_dom': False,
                'screen_capture': False,
                'uia': False,
            },
        )

    def list_apps(self) -> list[AppInfo]:
        return [
            AppInfo(
                app_id=window.app_id,
                name=(
                    window.title
                    if window.title.startswith('[Simulated]')
                    else f'[Simulated] {window.title}'
                ),
                installed=True,
                capability_status='not_tested',
                adapter_available=True,
                note='simulated target; it proves the control path, not the real application',
                source='simulator',
            )
            for window in self.windows
        ]

    def list_targets(self) -> list[ControlTarget]:
        return [
            ControlTarget(
                target_id=window.target_id,
                app_id=window.app_id,
                kind='window',
                pid=window.pid,
                hwnd=window.hwnd,
                window_title=window.title,
                process_name=window.process_name,
                geometry=window.geometry,
                dpi_scale=window.dpi_scale,
                foreground=window.foreground,
            )
            for window in self.windows
        ]

    # ------------------------------------------------------------- observation
    def observe(self, target: ControlTarget) -> Observation:
        window = self._window_for(target)
        if window.locked:
            return Observation(
                observation_id=new_id('obs'),
                target=target,
                observed_at=time.time(),
                generation=self.generation,
                dpi_scale=window.dpi_scale,
                focused_control=None,
                note='desktop is locked; input is not available',
            )
        return Observation(
            observation_id=new_id('obs'),
            target=target.model_copy(update={'foreground': window.foreground}),
            observed_at=time.time(),
            generation=self.generation,
            dpi_scale=window.dpi_scale,
            focused_control=window.focused_control,
            tree_digest=f'{window.app_id}:{len(window.text)}',
            screen_digest=f'{window.on_screen_text}:{self.generation}',
            note=None,
        )

    def perform(self, action: ControlAction, observation: Observation) -> ActionOutcome:
        window = self._window_for(action.target)
        if window.locked:
            return ActionOutcome(
                ok=False, error_code='desktop_locked', detail='the desktop is locked; input is refused'
            )
        if window.elevated:
            return ActionOutcome(
                ok=False, error_code='elevated_window', detail='elevated windows are never driven'
            )
        if not window.foreground:
            return ActionOutcome(
                ok=False, error_code='target_not_foreground', detail='the target window is not in the foreground'
            )
        if self.owner_interference:
            return ActionOutcome(
                ok=False,
                error_code='owner_intervened',
                detail='the owner took over; the action was abandoned',
                released=True,
            )

        kind = action.kind.value
        if kind in ('type_text', 'browser_type'):
            window.text += action.text or ''
            self.typed_text.append(action.text or '')
        elif kind in ('key_press', 'key_release'):
            self.pressed.append(kind)
        elif kind == 'hotkey':
            self.pressed.extend(action.keys)
        elif kind == 'clipboard_copy':
            self.clipboard = window.text
            self.clipboard_copies.append(window.text)
        elif kind == 'clipboard_paste':
            window.text += self.clipboard
        elif kind == 'window_switch':
            for other in self.windows:
                other.foreground = other.target_id == action.target.target_id
        elif kind == 'window_close':
            window.foreground = False
        elif kind == 'browser_read':
            pass
        else:
            self.generation += 1

        self.generation += 1
        return ActionOutcome(
            ok=True,
            detail=f'{kind} applied to {window.app_id}',
            observation_id=observation.observation_id,
            evidence={'app_id': window.app_id, 'text_length': len(window.text)},
        )

    # ------------------------------------------------------------------- saving
    def save_notepad_document(
        self,
        target: ControlTarget,
        destination: Path,
        *,
        check_dispatch: Callable[[], None],
        check_active: Callable[[], None],
        check_destination: Callable[[], None],
    ) -> dict[str, object]:
        """Simulate the save: the window's text becomes the fresh file.

        The file is created exclusively, exactly as a real save must be, so the
        simulated run cannot prove an overwrite that the product forbids. The focus
        is re-checked before the write, and the destination is asked about only
        before the commit - after the write the file is supposed to exist.
        """
        window = self._window_for(target)
        check_active()
        check_dispatch()
        if not window.foreground:
            raise Refused(
                'the target window is not in the foreground',
                code='target_not_foreground',
            )
        # The file name would be entered here. A file that appears at this point
        # must be caught by the commit-time revalidation, never overwritten.
        if self.appear_after_filename_entry is not None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(self.appear_after_filename_entry)
        # Pre-commit phase: the destination must still be free.
        check_destination()
        payload = window.text.encode('utf-8')
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with destination.open('xb') as handle:  # exclusive create: never overwrite
                handle.write(payload)
        except FileExistsError as exc:
            raise Refused(
                'The destination already exists; overwrite is never performed',
                code='destination_exists',
            ) from exc
        return {'bytes': len(payload), 'simulated': True, 'committed': True}

    # ------------------------------------------------------------------ typing
    def enter_text_in_target(
        self,
        target: ControlTarget,
        text: str,
        *,
        check_dispatch: Callable[[], None],
        check_active: Callable[[], None],
    ) -> dict[str, object]:
        """Simulate writing text into the bound document control.

        The document must be empty, exactly as on the real desktop, and the result
        is read back and compared, so a simulated run cannot prove an input that
        the real adapter would refuse.
        """
        window = self._window_for(target)
        if window.locked:
            raise Refused('the desktop is locked; input is refused', code='desktop_locked')
        if window.elevated:
            raise Refused('elevated windows are never driven', code='elevated_window')
        if not window.foreground:
            raise Refused(
                'the target window is not in the foreground',
                code='target_not_foreground',
            )
        if self.owner_interference:
            raise Refused('the owner took over; the action was abandoned', code='owner_intervened')
        check_active()
        check_dispatch()
        if window.text:
            raise Refused(
                'the Notepad document already holds text, and this flow never replaces '
                'what the owner can see',
                code='notepad_document_not_empty',
            )
        window.text = text
        self.typed_text.append(text)
        if self.corrupt_readback:
            # The control does not hold exactly what was asked for.
            window.text = text + '!'
        if window.text != text:
            raise UncertainEffect('the text that was written does not read back exactly')
        return {
            'method': 'bound_control_text',
            'characters': len(text),
            'clipboard_touched': False,
        }

    # ------------------------------------------------- observation and targeting
    def get_ui_tree(self, hwnd: int, *, max_depth: int = 6, max_nodes: int = 400) -> dict[str, Any]:
        """The accessibility tree of one simulated window.

        The simulated window exposes one edit control, so an element search and a
        document read are exercised without a desktop.
        """
        window = self._window_for_hwnd(hwnd)
        budget = [max(1, int(max_nodes))]
        node: dict[str, Any] = {
            'name': window.title,
            'control_type': 'Window',
            'automation_id': window.app_id,
            'enabled': True,
            'rect': {
                'left': window.geometry.left,
                'top': window.geometry.top,
                'width': window.geometry.width,
                'height': window.geometry.height,
            },
            'children': [],
        }
        if budget[0] > 0 and max_depth > 0:
            budget[0] -= 1
            node['children'].append(
                {
                    'name': 'Document',
                    'control_type': 'Edit',
                    'automation_id': 'document',
                    'enabled': True,
                    'rect': {
                        'left': window.geometry.left,
                        'top': window.geometry.top,
                        'width': window.geometry.width,
                        'height': window.geometry.height,
                    },
                    'children': [],
                }
            )
        for control in window.controls:
            node['children'].append(self._sim_node(control, budget=budget, depth=1, max_depth=max_depth))
        node['truncated'] = budget[0] <= 0
        return node

    def _sim_node(
        self,
        control: dict[str, Any],
        *,
        budget: list[int],
        depth: int,
        max_depth: int,
    ) -> dict[str, Any]:
        """One simulated control, and the controls inside it."""
        if budget[0] <= 0:
            return {
                'name': str(control.get('name') or ''),
                'control_type': str(control.get('control_type') or ''),
                'automation_id': str(control.get('automation_id') or ''),
                'enabled': bool(control.get('enabled', True)),
                'rect': control.get('rect'),
                'children': [],
            }
        budget[0] -= 1
        node: dict[str, Any] = {
            'name': str(control.get('name') or ''),
            'control_type': str(control.get('control_type') or ''),
            'automation_id': str(control.get('automation_id') or ''),
            'enabled': bool(control.get('enabled', True)),
            'rect': control.get('rect'),
            'children': [],
        }
        if depth >= max_depth:
            return node
        for child in control.get('children') or []:
            node['children'].append(
                self._sim_node(child, budget=budget, depth=depth + 1, max_depth=max_depth)
            )
        return node

    def find_element(
        self,
        hwnd: int,
        *,
        name: str | None = None,
        control_type: str | None = None,
        automation_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Find one element in a simulated window."""
        if name is None and control_type is None and automation_id is None:
            raise Refused(
                'An element search needs a name, a control type or an automation id',
                code='element_query_empty',
            )

        def walk(node: dict[str, Any]) -> list[dict[str, Any]]:
            found = [node]
            for child in node.get('children', []) or []:
                found.extend(walk(child))
            return found

        for node in walk(self.get_ui_tree(hwnd)):
            if name is not None and node['name'].casefold() != name.casefold():
                continue
            if control_type is not None and node['control_type'].casefold() != control_type.casefold():
                continue
            if automation_id is not None and node['automation_id'] != automation_id:
                continue
            return node
        return None

    def read_document_text(self, hwnd: int) -> str | None:
        """The text of a simulated document control."""
        window = self._window_for_hwnd(hwnd)
        return window.text

    # ------------------------------------------------------- windows and screens
    def restore_window(self, hwnd: int) -> bool:
        """Restore a simulated minimised window."""
        window = self._window_for_hwnd(hwnd)
        if not window.minimized:
            return False
        window.minimized = False
        return True

    def virtual_screen(self) -> tuple[int, int, int, int]:
        """The simulated virtual desktop."""
        return (0, 0, 1920, 1080)

    def map_point(self, hwnd: int, x: int, y: int) -> tuple[int, int]:
        """Map a point inside a simulated window to the absolute screen point."""
        window = self._window_for_hwnd(hwnd)
        return window.geometry.left + int(x), window.geometry.top + int(y)

    def capture_window(self, hwnd: int, *, label: str = 'window') -> dict[str, Any]:
        """Capture a simulated window into a real, tiny PNG on this machine."""
        self._window_for_hwnd(hwnd)
        from ...core.hashing import digest_bytes
        from ...core.ids import new_id

        storage = self._capture_storage()
        storage.mkdir(parents=True, exist_ok=True)
        path = storage / f'{label}-{new_id("cap")}.png'
        payload = _one_pixel_png()
        path.write_bytes(payload)
        return {
            'path': str(path),
            'sha256': digest_bytes(payload),
            'width': 1,
            'height': 1,
            'method': 'simulator',
            'occluded_supported': False,
            'note': 'A simulated capture. It proves the plumbing, never the screen.',
        }

    def _capture_storage(self) -> Path:
        """Where a simulated capture is stored."""
        import tempfile

        return Path(tempfile.gettempdir()) / 'jarvis-mcore-2-simulated-captures'

    def _window_for_hwnd(self, hwnd: int) -> SimWindow:
        """The simulated window with that handle."""
        for window in self.windows:
            if window.hwnd == hwnd:
                return window
        raise UnsupportedTarget(f'no simulated window with handle {hwnd}')

    # ------------------------------------------------------------------ safety
    def release_all(self) -> None:
        self.pressed.clear()
        self.released_all = True

    def owner_intervened_now(self) -> bool:
        return self.owner_interference

    def owner_intervened(self) -> bool:
        return self.owner_interference

    # ---------------------------------------------------------------- helpers
    def _window_for(self, target: ControlTarget) -> SimWindow:
        for window in self.windows:
            if window.target_id == target.target_id:
                return window
        raise UnsupportedTarget(f'no simulated window for {target.target_id}')
