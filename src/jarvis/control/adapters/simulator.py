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
from dataclasses import dataclass, field

from ...control.exercises import EVIDENCE_SIMULATED
from ...control.inventory import AppInfo, CapabilityStatus
from ...control.models import (
    ActionOutcome,
    ControlAction,
    ControlTarget,
    Geometry,
    Observation,
)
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
    locked: bool = False
    elevated: bool = False
    focused_control: str = 'Edit'
    text: str = ''
    on_screen_text: str = ''


@dataclass
class SimulatorAdapter:
    """In-process fake desktop used by tests and CI."""

    #: A simulated exercise proves the plumbing, never the application it imitates.
    evidence_kind = EVIDENCE_SIMULATED

    adapter_id: str = 'simulator'
    windows: list[SimWindow] = field(default_factory=list)
    clipboard: str = ''
    generation: int = 1
    owner_interference: bool = False
    released_all: bool = False
    typed_text: list[str] = field(default_factory=list)
    pressed: list[str] = field(default_factory=list)
    clipboard_copies: list[str] = field(default_factory=list)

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
