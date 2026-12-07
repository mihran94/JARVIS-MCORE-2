"""Owner opt-in for local microphone enumeration; never opens capture on startup."""

from pathlib import Path

from ..voice.devices import AudioDeviceManager
from ..voice.microphone import SoundDeviceBackend
from .json_file import read_json_object


def audio_devices(path: Path) -> AudioDeviceManager | None:
    settings = read_json_object(path)
    if settings.get('enabled') is not True:
        return None
    preferred = settings.get('input_device')
    return AudioDeviceManager(
        SoundDeviceBackend(),
        preferred_input=preferred if isinstance(preferred, str) else None,
    )
