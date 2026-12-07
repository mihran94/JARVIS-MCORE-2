"""Explicit local hardware acceptance. No provider, storage or audio upload path."""

from collections.abc import Callable

from ..core.errors import Refused
from .devices import AudioDeviceManager


def check_microphone(devices: AudioDeviceManager, device_id: str, *, stopped: Callable[[], bool]) -> dict:
    """Read and discard two frames, verifying mute closes and unmute replaces capture.

    This is a hardware check, not a live conversation. Capture is always closed on exit.
    No audio samples are returned, recorded, logged, saved or sent to a provider.
    """
    if stopped():
        raise Refused('Microphone check is blocked by Emergency Stop')
    device = devices.select(device_id)
    gate = devices.open_capture(device_id)
    try:
        if stopped():
            raise Refused('Microphone check stopped')
        first = gate.capture
        frame = gate.read_frame()
        if frame is None:
            raise Refused('Microphone delivered no frame')
        del frame
        gate.set_muted(True)
        if not getattr(first, 'closed', False):
            raise Refused('Microphone closure could not be verified')
        delivered = gate.delivered_frames
        for _ in range(5):
            if gate.read_frame() is not None:
                raise Refused('Muted capture delivered audio')
        if gate.delivered_frames != delivered or stopped():
            raise Refused('Microphone check stopped')
        gate.set_muted(False)
        fresh = gate.capture
        if fresh is first:
            raise Refused('Unmute did not create a fresh capture')
        frame = gate.read_frame()
        if frame is None or stopped():
            raise Refused('Microphone check interrupted or no fresh frame received')
        del frame
        gate.set_muted(True)
        if not getattr(fresh, 'closed', False):
            raise Refused('Fresh microphone closure could not be verified')
        return {
            'device': device.name, 'device_id': device_id, 'passed': True,
            'mute_closes_capture': True, 'muted_reads_suppressed': 5,
            'unmute_opens_fresh_capture': True, 'ended_closed': True,
            'audio_saved': False, 'audio_uploaded': False, 'provider_calls': 0,
        }
    finally:
        gate.close()
