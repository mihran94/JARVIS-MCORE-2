"""Audio device enumeration, selection, recovery and the capture gate.

Manager-owned capture gates close their device on mute and reopen a fresh stream on
unmute. Reads and state transitions are serialized so mute waits for an in-flight read. The
device list comes from an injected backend, never from the operating system, so a test
never touches the desktop.

A lost device is never silently continued on. Recovery is bounded; when it fails the
device is reported `unavailable` and every later use of it is refused.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from enum import StrEnum
from threading import RLock
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from ..core.clock import now
from ..core.errors import NotFound, Refused
from .models import (
    AudioDevice,
    AudioDeviceKind,
    AudioFrame,
    DeviceRecoveryOutcome,
    RecoveryStatus,
)


class DeviceBackendState(StrEnum):
    """The honest state of the device backend behind the manager."""

    AVAILABLE = 'available'
    UNAVAILABLE = 'unavailable'


class DeviceBackendStatus(BaseModel):
    """What the device backend can do right now. Never names a device it cannot see."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    backend: str
    state: DeviceBackendState
    detail: str
    device_count: int = 0


@runtime_checkable
class AudioCapture(Protocol):
    """A live capture from one device."""

    device_id: str

    def read_frame(self) -> AudioFrame | None:
        """Read one frame, or `None` when the device has nothing more to give."""
        ...

    def close(self) -> None:
        """Release the device. Safe to call twice."""
        ...


@runtime_checkable
class AudioDeviceBackend(Protocol):
    """Where the device list comes from."""

    def list_devices(self) -> tuple[AudioDevice, ...]:
        """Every device the backend can see."""
        ...

    def open_capture(self, device_id: str) -> AudioCapture:
        """Open a capture on one device."""
        ...


@runtime_checkable
class AudioPlayback(Protocol):
    """Playback to one device."""

    device_id: str

    def write(self, payload: bytes) -> None:
        """Play one block of audio."""
        ...

    def close(self) -> None:
        """Release the device. Safe to call twice."""
        ...


class CountingCapture:
    """A fake capture that counts every frame read from the device.

    The counter is what proves the mute gate stops capture: while the gate is muted the
    counter does not move.
    """

    def __init__(self, device_id: str, frames: Iterable[AudioFrame] = ()):
        self.device_id = device_id
        self.read_count = 0
        self.closed = False
        self._frames = list(frames)

    def read_frame(self) -> AudioFrame | None:
        """Hand out the next frame, counting the read."""
        self.read_count += 1
        if not self._frames:
            return None
        return self._frames.pop(0)

    def close(self) -> None:
        """Close the capture. Safe to call twice."""
        self.closed = True


class FixtureAudioBackend:
    """A device backend backed by a fixed list of devices and frames."""

    def __init__(self, devices: Sequence[AudioDevice] = (), *, frames: Iterable[AudioFrame] = ()):
        self._devices = {device.device_id: device for device in devices}
        self._frames = list(frames)
        self.open_calls: list[str] = []

    def list_devices(self) -> tuple[AudioDevice, ...]:
        """Every device this backend knows about."""
        return tuple(self._devices.values())

    def set_available(self, device_id: str, available: bool) -> None:
        """Mark a device as available or lost, as a real driver would."""
        device = self._devices.get(device_id)
        if device is None:
            raise NotFound(f'Unknown audio device {device_id!r}')
        self._devices[device_id] = device.model_copy(update={'available': available})

    def open_capture(self, device_id: str) -> CountingCapture:
        """Open a capture. Refuses an unknown or unavailable device."""
        device = self._devices.get(device_id)
        if device is None:
            raise NotFound(f'Unknown audio device {device_id!r}')
        if not device.available:
            raise Refused(f'Audio device {device_id!r} is unavailable')
        self.open_calls.append(device_id)
        return CountingCapture(device_id, self._frames)


class CaptureGate:
    """Wraps a capture with a mute switch.

    Manager-owned gates close the device on mute and open a fresh capture on unmute.
    Direct fixture gates without a reopen callback only suppress reads.
    """

    def __init__(self, capture: AudioCapture, *, reopen: Callable[[], AudioCapture] | None = None):
        self._capture = capture
        self._reopen = reopen
        self._closed = False
        self._mute_failed = False
        self._lock = RLock()
        self._muted = False
        self._delivered = 0
        self._suppressed = 0

    @property
    def device_id(self) -> str:
        """The device this gate reads from."""
        return self._capture.device_id

    @property
    def capture(self) -> AudioCapture:
        """The wrapped capture. Exposed so a caller can prove what was read."""
        return self._capture

    @property
    def muted(self) -> bool:
        """True while capture is muted."""
        return self._muted

    @property
    def delivered_frames(self) -> int:
        """How many frames were handed to the caller."""
        return self._delivered

    @property
    def suppressed_frames(self) -> int:
        """How many reads were refused because the gate was muted."""
        return self._suppressed

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute the capture."""
        with self._lock:
            if self._closed:
                return
            if self._mute_failed and not muted:
                raise Refused('Microphone close failed; close this capture before reopening')
            if self._muted == bool(muted) and not self._mute_failed:
                return
            if muted:
                self._muted = True
                if self._reopen is not None:
                    self._mute_failed = True
                    self._capture.close()
                    self._mute_failed = False
            else:
                if self._reopen is not None:
                    self._capture = self._reopen()
                self._muted = False

    def read_frame(self) -> AudioFrame | None:
        """Read one frame, unless the gate is muted."""
        with self._lock:
            if self._closed:
                return None
            if self._muted:
                self._suppressed += 1
                return None
            frame = self._capture.read_frame()
            if frame is not None:
                self._delivered += 1
            return frame

    def read_available_frame(self) -> AudioFrame | None:
        """Read only a buffered frame, with no power to wait on an idle device."""
        with self._lock:
            if self._closed or self._muted:
                return None
            reader = getattr(self._capture, 'read_available_frame', None)
            if not callable(reader):
                raise Refused('This microphone does not support bounded local capture.')
            frame = reader()
            if frame is not None:
                self._delivered += 1
            return frame

    def close(self) -> None:
        """Close permanently. Unmute cannot reopen a closed gate."""
        with self._lock:
            self._closed = True
            self._muted = True
            self._capture.close()


class AudioDeviceManager:
    """Enumerates, selects and recovers audio devices.

    The manager keeps the set of devices it believes are lost. A lost device is
    refused, never silently replaced.
    """

    def __init__(
        self,
        backend: AudioDeviceBackend,
        *,
        preferred_input: str | None = None,
        preferred_output: str | None = None,
        max_recovery_attempts: int = 2,
        clock: Callable[[], float] = now,
    ):
        if max_recovery_attempts < 1:
            raise Refused('A device manager needs at least one recovery attempt')
        self._backend = backend
        self._preferred = {
            AudioDeviceKind.INPUT: preferred_input,
            AudioDeviceKind.OUTPUT: preferred_output,
        }
        self._max_attempts = max_recovery_attempts
        self._clock = clock
        self._lost: set[str] = set()

    # ------------------------------------------------------------------ devices
    def devices(self, kind: AudioDeviceKind | None = None) -> tuple[AudioDevice, ...]:
        """Every device, optionally filtered by kind."""
        found = self._backend.list_devices()
        if kind is None:
            return tuple(found)
        return tuple(device for device in found if device.kind == kind)

    def preferred(self, kind: AudioDeviceKind) -> AudioDevice | None:
        """The preferred device of one kind, when it exists and is usable."""
        device_id = self._preferred.get(kind)
        if device_id is None:
            return None
        for device in self.devices(kind):
            if device.device_id == device_id and device.available and device.device_id not in self._lost:
                return device
        return None

    def select(self, device_id: str) -> AudioDevice:
        """Select one device.

        Raises :class:`jarvis.core.errors.NotFound` when the device is unknown and
        :class:`jarvis.core.errors.Refused` when it is unavailable or was lost.
        """
        if device_id in self._lost:
            raise Refused(f'Audio device {device_id!r} was lost and could not be recovered')
        for device in self.devices():
            if device.device_id == device_id:
                if not device.available:
                    raise Refused(f'Audio device {device_id!r} is unavailable')
                return device
        raise NotFound(f'Unknown audio device {device_id!r}')

    def open_capture(self, device_id: str) -> CaptureGate:
        """Open a muted-able capture on one device."""
        self.select(device_id)
        def reopen() -> AudioCapture:
            self.select(device_id)
            return self._backend.open_capture(device_id)

        return CaptureGate(reopen(), reopen=reopen)

    def open_playback(self, device_id: str) -> AudioPlayback:
        """Open playback on one device.

        Refuses when the backend cannot play back: a capture only backend is not a
        speaker.
        """
        self.select(device_id)
        opener = getattr(self._backend, 'open_playback', None)
        if not callable(opener):
            raise Refused('The audio device backend cannot play back')
        return opener(device_id)

    def backend_status(self) -> DeviceBackendStatus:
        """The honest status of the device backend behind this manager."""
        status = getattr(self._backend, 'status', None)
        if callable(status):
            return status()
        return DeviceBackendStatus(
            backend=type(self._backend).__name__,
            state=DeviceBackendState.AVAILABLE,
            detail='the injected backend enumerates the devices',
            device_count=len(self.devices()),
        )

    # ----------------------------------------------------------------- recovery
    def detect_loss(self, device_id: str) -> bool:
        """True when the backend no longer offers the device as available."""
        for device in self.devices():
            if device.device_id == device_id:
                return not device.available
        return True

    def recover(self, device_id: str, *, reason: str) -> DeviceRecoveryOutcome:
        """Try to recover a lost device, within a bounded number of attempts.

        The same device is tried first, then the preferred device of the same kind.
        When neither works the device is marked lost and the outcome is
        `unavailable`: the manager never keeps pretending the device is there.
        """
        attempts = 0
        detail = 'no recovery attempt was made'
        candidates: list[str] = [device_id]
        device = self._find(device_id)
        if device is not None:
            preferred = self._preferred.get(device.kind)
            if preferred and preferred != device_id:
                candidates.append(preferred)

        for candidate in candidates:
            for _ in range(self._max_attempts):
                attempts += 1
                try:
                    found = self.select(candidate)
                except (NotFound, Refused):
                    detail = f'device {candidate!r} could not be opened'
                    continue
                self._lost.discard(found.device_id)
                return DeviceRecoveryOutcome(
                    device_id=device_id,
                    status=RecoveryStatus.RECOVERED,
                    attempts=attempts,
                    detail=f'recovered on {found.device_id!r} after {attempts} attempt(s)',
                    recovered_device_id=found.device_id,
                )

        self._lost.add(device_id)
        return DeviceRecoveryOutcome(
            device_id=device_id,
            status=RecoveryStatus.UNAVAILABLE,
            attempts=attempts,
            detail=detail + f'; {device_id!r} is marked lost and will be refused',
        )

    def lost_devices(self) -> tuple[str, ...]:
        """Every device the manager believes is lost."""
        return tuple(sorted(self._lost))

    # ------------------------------------------------------------------ internals
    def _find(self, device_id: str) -> AudioDevice | None:
        for device in self.devices():
            if device.device_id == device_id:
                return device
        return None
