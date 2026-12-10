"""Single-use owner-scoped HUD handoff to the local one-shot wake cue."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock
from time import monotonic
from uuid import uuid4

from ..core.errors import Refused
from ..voice.devices import AudioDeviceManager
from .local_wake import wake_once


@dataclass
class _Arm:
    token: str
    owner: str
    device: str
    expires: float
    stop_marker: int
    cancelled: Event = field(default_factory=Event)
    phase: str = 'armed'
    peaks: deque[float] = field(default_factory=lambda: deque(maxlen=18))


class WakeSession:
    """An arm token reserves one click. It cannot open audio twice or be shared."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._arm: _Arm | None = None

    def arm(self, owner: str, device: str, marker: int) -> str:
        with self._lock:
            current = self._arm
            if current is not None and (current.phase != 'armed' or monotonic() < current.expires):
                raise Refused('A local wake attempt is already active.', code='offline_wake_busy')
            self._arm = _Arm(uuid4().hex, owner, device, monotonic() + 8, marker)
            return self._arm.token

    def _find(self, owner: str, token: str) -> _Arm | None:
        arm = self._arm
        return arm if arm is not None and arm.owner == owner and arm.token == token else None

    def phase(self, owner: str, token: str) -> str:
        with self._lock:
            arm = self._find(owner, token)
            return arm.phase if arm is not None and not arm.cancelled.is_set() else 'inactive'

    def meter(self, owner: str, token: str, revoked: Callable[[int], bool]) -> dict[str, object]:
        with self._lock:
            arm = self._find(owner, token)
            if (arm is None or arm.phase != 'listening' or arm.cancelled.is_set()
                    or revoked(arm.stop_marker)):
                return {'listening': False, 'peaks': []}
            return {'listening': True, 'peaks': list(arm.peaks)}

    def cancel(self, owner: str | None = None, token: str | None = None) -> None:
        with self._lock:
            arm = self._arm
            if arm is None or (owner is not None and self._find(owner, token or '') is None):
                return
            arm.cancelled.set()
            if arm.phase == 'armed':
                self._arm = None

    def run(self, owner: str, token: str, devices: AudioDeviceManager, *, model_dir: Path,
            revoked: Callable[[int], bool], recognize=None, with_meter: bool = False) -> dict[str, object]:
        with self._lock:
            arm = self._find(owner, token)
            if arm is None or arm.phase != 'armed' or monotonic() >= arm.expires:
                raise Refused('The local wake permission has expired. Arm it again.', code='offline_wake_expired')
            arm.phase = 'starting'

        def mark_listening() -> None:
            with self._lock:
                if not arm.cancelled.is_set():
                    arm.phase = 'listening'

        def stopped() -> bool:
            return arm.cancelled.is_set() or revoked(arm.stop_marker)

        def record_peak(level: float) -> None:
            with self._lock:
                if arm.phase == 'listening' and not arm.cancelled.is_set():
                    arm.peaks.append(level)

        try:
            meter_args = {'meter': record_peak} if with_meter else {}
            recognizer = wake_once if recognize is None else recognize
            return recognizer(devices, arm.device, model_dir=model_dir, stopped=stopped,
                             listening=mark_listening, capture_closed=lambda: self._mark_processing(arm),
                             **meter_args)
        finally:
            with self._lock:
                if self._arm is arm:
                    self._arm = None

    def _mark_processing(self, arm: _Arm) -> None:
        with self._lock:
            if not arm.cancelled.is_set():
                arm.phase = 'processing'
                arm.peaks.clear()
