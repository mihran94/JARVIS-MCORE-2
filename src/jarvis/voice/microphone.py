"""Real microphone capture and playback.

The backend is sounddevice, a library this project does not pin. It is imported
lazily, so this package still imports and the tests still run without it.

With the library absent the backend reports unavailable with the reason and it never
invents a device: the device list is empty and a capture is refused with the reason
the library is missing.

Every capture is opened through :class:'jarvis.voice.devices.AudioDeviceManager', so
the capture is always wrapped in the mute gate: while the microphone is muted the
backend is never read from at all.

What could not be verified
--------------------------
* The library is not installed in this build and no hardware was touched, so the
  capture and the playback paths are unexercised. The backend reports what it can
  prove and nothing more.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..core.clock import now
from ..core.errors import NotFound, Refused
from ..core.ids import new_id
from .devices import (
    AudioDevice,
    AudioDeviceKind,
    AudioFrame,
    DeviceBackendState,
    DeviceBackendStatus,
)
from .runtime import runtime_module

#: The library this backend needs. It is not pinned by the project.
SOUNDDEVICE_MODULE = 'sounddevice'


def pcm16_samples(data: bytes) -> tuple[int, ...]:
    """Turn signed 16 bit little endian PCM into samples.

    The byte order is explicit, because the vendor wire formats are little endian.
    """
    return tuple(int.from_bytes(data[index : index + 2], 'little', signed=True) for index in range(0, len(data) - 1, 2))


class SoundDeviceBackend:
    """A device backend backed by the optional sounddevice library.

    The module is resolved when the backend is used, not when it is imported. A test
    injects its own module, so the whole path can be exercised without hardware.
    """

    name = SOUNDDEVICE_MODULE

    def __init__(
        self,
        *,
        module: Any | None = None,
        sample_rate: int = 16000,
        block_size: int = 1600,
        frames_per_read: int = 1600,
    ):
        self._module = module
        self.sample_rate = sample_rate
        self.block_size = block_size
        self.frames_per_read = frames_per_read
        self._reason = ''

    # ------------------------------------------------------------------ backend
    def resolve(self) -> Any | None:
        """The sounddevice module, or None when it is not installed."""
        if self._module is not None:
            return self._module
        try:
            return runtime_module(SOUNDDEVICE_MODULE, purpose='real microphone capture and playback')
        except Refused as exc:
            self._reason = str(exc)
            return None

    def list_devices(self) -> tuple[AudioDevice, ...]:
        """Every device the backend can see. Empty when the library is missing."""
        module = self.resolve()
        if module is None:
            return ()
        return self._devices(module)

    def status(self) -> DeviceBackendStatus:
        """The honest status of this backend."""
        module = self.resolve()
        if module is None:
            return DeviceBackendStatus(
                backend=self.name,
                state=DeviceBackendState.UNAVAILABLE,
                detail=self._reason or f'the {SOUNDDEVICE_MODULE!r} package is not installed',
                device_count=0,
            )
        devices = self._devices(module)
        if not devices:
            return DeviceBackendStatus(
                backend=self.name,
                state=DeviceBackendState.UNAVAILABLE,
                detail=self._reason or 'the backend found no input or output device',
                device_count=0,
            )
        return DeviceBackendStatus(
            backend=self.name,
            state=DeviceBackendState.AVAILABLE,
            detail=f'the backend enumerated {len(devices)} device(s)',
            device_count=len(devices),
        )

    def open_capture(self, device_id: str) -> SoundDeviceCapture:
        """Open a capture on one device."""
        module = self.resolve()
        if module is None:
            raise Refused(self._reason or f'the {SOUNDDEVICE_MODULE!r} package is not installed')
        device = self._find(device_id)
        if device is None:
            raise NotFound(f'Unknown audio device {device_id!r}')
        if device.kind != AudioDeviceKind.INPUT or not device.available:
            raise Refused(f'Audio device {device_id!r} is not an available input')
        stream = None
        try:
            stream = module.RawInputStream(
                device=int(device.device_id.rsplit(':', 1)[1]),
                samplerate=device.sample_rate,
                blocksize=self.block_size,
                channels=device.channels,
                dtype='int16',
            )
            stream.start()
        except Exception as exc:
            if stream is not None:
                stream.close()
            raise Refused(f'The microphone {device_id!r} could not be opened: {exc}') from exc
        return SoundDeviceCapture(
            device_id,
            stream,
            sample_rate=device.sample_rate,
            channels=device.channels,
            frames_per_read=self.frames_per_read,
        )

    def open_playback(self, device_id: str) -> SoundDevicePlayback:
        """Open playback on one device."""
        module = self.resolve()
        if module is None:
            raise Refused(self._reason or f'the {SOUNDDEVICE_MODULE!r} package is not installed')
        device = self._find(device_id)
        if device is None:
            raise NotFound(f'Unknown audio device {device_id!r}')
        if device.kind != AudioDeviceKind.OUTPUT or not device.available:
            raise Refused(f'Audio device {device_id!r} is not an available output')
        try:
            stream = module.RawOutputStream(
                device=int(device.device_id.rsplit(':', 1)[1]),
                samplerate=device.sample_rate,
                blocksize=self.block_size,
                channels=device.channels,
                dtype='int16',
            )
            stream.start()
        except Exception as exc:
            raise Refused(f'The speaker {device_id!r} could not be opened: {exc}') from exc
        return SoundDevicePlayback(device_id, stream)

    # ------------------------------------------------------------------ internals
    def _devices(self, module: Any) -> tuple[AudioDevice, ...]:
        try:
            raw_devices = module.query_devices()
        except Exception as exc:
            self._reason = f'the backend could not enumerate the devices: {exc}'
            return ()
        devices: list[AudioDevice] = []
        for position, raw in enumerate(raw_devices or ()):
            if not isinstance(raw, dict):
                continue
            inputs = int(raw.get('max_input_channels') or 0)
            outputs = int(raw.get('max_output_channels') or 0)
            if inputs == 0 and outputs == 0:
                continue
            # A skipped PortAudio entry still occupies its original position.
            index = int(raw.get('index', position))
            kind = AudioDeviceKind.INPUT if inputs > 0 else AudioDeviceKind.OUTPUT
            channels = max(1, min(8, inputs if kind is AudioDeviceKind.INPUT else outputs))
            rate = int(raw.get('default_samplerate') or self.sample_rate)
            rate = max(8000, min(48000, rate))
            devices.append(
                AudioDevice(
                    device_id=f'{self.name}:{index}',
                    name=str(raw.get('name') or f'device {index}'),
                    kind=kind,
                    channels=channels,
                    sample_rate=rate,
                    available=bool(raw.get('available', True)),
                    backend=self.name,
                )
            )
        return tuple(devices)

    def _find(self, device_id: str) -> AudioDevice | None:
        for device in self.list_devices():
            if device.device_id == device_id:
                return device
        return None


class SoundDeviceCapture:
    """A live capture from one real microphone."""

    def __init__(
        self,
        device_id: str,
        stream: Any,
        *,
        sample_rate: int,
        channels: int,
        frames_per_read: int,
        clock: Callable[[], float] = now,
        id_factory: Callable[[], str] | None = None,
    ):
        self.device_id = device_id
        self._stream = stream
        self._sample_rate = sample_rate
        self._channels = channels
        self._frames = frames_per_read
        self._clock = clock
        self._id_factory = id_factory or (lambda: new_id('frm'))
        self._index = 0
        self._closed = False

    @property
    def closed(self) -> bool:
        """True only when both the capture and the underlying hardware stream closed."""
        return self._closed and bool(self._stream.closed)

    def read_frame(self) -> AudioFrame | None:
        """Read one frame from the device."""
        return self._read_frame(reject_overflow=False)

    def _read_frame(self, *, reject_overflow: bool) -> AudioFrame | None:
        if self._closed:
            return None
        data = self._stream.read(self._frames)
        if isinstance(data, tuple):
            if reject_overflow and len(data) > 1 and data[1]:
                raise Refused('Microphone audio was interrupted; the local wake attempt was discarded.')
            data = data[0]
        if not data:
            return None
        frame = AudioFrame(
            frame_id=self._id_factory(),
            index=self._index,
            timestamp=self._clock(),
            samples=pcm16_samples(bytes(data)),
            sample_rate=self._sample_rate,
            channels=self._channels,
        )
        self._index += 1
        return frame

    def read_available_frame(self) -> AudioFrame | None:
        """Read a full buffered block or return immediately."""
        if self._closed or not self._stream.active:
            raise Refused('The selected microphone stopped delivering audio.')
        if self._stream.read_available < self._frames:
            return None
        return self._read_frame(reject_overflow=True)

    def close(self) -> None:
        """Close the capture. Safe to call twice."""
        if self._closed:
            return
        try:
            self._stream.stop()
        finally:
            self._stream.close()
            self._closed = True


class SoundDevicePlayback:
    """Playback to one real speaker."""

    def __init__(self, device_id: str, stream: Any):
        self.device_id = device_id
        self._stream = stream
        self._closed = False

    def write(self, payload: bytes) -> None:
        """Play one block of audio."""
        if self._closed:
            raise Refused('The audio playback is closed')
        self._stream.write(payload)

    def close(self) -> None:
        """Close the playback. Safe to call twice."""
        if self._closed:
            return
        self._closed = True
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            self._closed = True


def sounddevice_backend(**kwargs: Any) -> SoundDeviceBackend:
    """Build the real microphone backend.

    The returned backend reports unavailable with the reason when the library is not
    installed. It never invents a device.
    """
    return SoundDeviceBackend(**kwargs)


__all__ = [
    'SOUNDDEVICE_MODULE',
    'SoundDeviceBackend',
    'SoundDeviceCapture',
    'SoundDevicePlayback',
    'pcm16_samples',
    'sounddevice_backend',
]
