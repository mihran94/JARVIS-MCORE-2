"""Generation adapters for images, video and audio (CRE-01 / F5-04).

Every adapter implements the same small contract: report a capability status, then
produce a file whose bytes can be verified. Two kinds of adapter exist:

* **Fixture adapters** are deterministic and local. They write real bytes (a real PNG,
  a real RIFF/WAVE stream, a documented fixture container for video) and the checksum
  of what they wrote is read back from disk before the artifact is returned.
* **Remote adapters** are registered so the studio can report them honestly. This
  module contains no network code at all: a remote adapter reports 'not_authorised' and
  refuses every call. There is no credential to leak and no socket to open.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import BudgetExceeded, Refused, VerificationFailed
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from ..core.paths import MAX_FILE_BYTES, checked_directory, safe_new_file
from .models import (
    LicenseKind,
    MediaArtifact,
    MediaKind,
    MediaProbe,
    ProvenanceRecord,
    RenderedPrompt,
)
from .png import encode_png
from .wav import FIXTURE_SAMPLE_RATE, derive_seed, deterministic_samples, encode_wav, estimate_duration_seconds

#: The fixture container used for video bytes. It is not a codec stream and is never
#: described as one.
VIDEO_CONTAINER = 'jarvis_fixture'
VIDEO_MAGIC = b'JARVISVID1'


class ProviderCapability(BaseModel):
    """The honest status of one adapter."""

    model_config = ConfigDict(extra='forbid')

    provider_id: str
    kind: str
    configured: bool = False
    available: bool = False
    status: str = 'not_configured'
    detail: str = ''
    model: str | None = None
    transport: str = 'none'


class ImageRequest(BaseModel):
    """What an image adapter is asked to produce."""

    model_config = ConfigDict(extra='forbid')

    prompt: RenderedPrompt
    filename: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    width: int = Field(default=768, ge=16, le=4096)
    height: int = Field(default=432, ge=16, le=4096)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class VideoRequest(BaseModel):
    """What a video adapter is asked to produce."""

    model_config = ConfigDict(extra='forbid')

    prompt: RenderedPrompt
    filename: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    duration_seconds: float = Field(default=4.0, gt=0.0, le=600.0)
    width: int = Field(default=1280, ge=16, le=4096)
    height: int = Field(default=720, ge=16, le=4096)
    fps: float = Field(default=30.0, gt=0.0, le=120.0)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class VoiceRequest(BaseModel):
    """What a voice adapter is asked to produce."""

    model_config = ConfigDict(extra='forbid')

    text: str = Field(min_length=1, max_length=20_000)
    filename: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    voice_id: str = Field(default='fixture-neutral', min_length=1, max_length=64)
    sample_rate: int = Field(default=FIXTURE_SAMPLE_RATE, ge=8000, le=48000)
    max_seconds: float = Field(default=30.0, gt=0.0, le=120.0)


class MusicRequest(BaseModel):
    """What a music adapter is asked to produce."""

    model_config = ConfigDict(extra='forbid')

    mood: str = Field(min_length=1, max_length=80)
    filename: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    duration_seconds: float = Field(default=8.0, gt=0.0, le=120.0)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class SfxRequest(BaseModel):
    """What a sound-effect adapter is asked to produce."""

    model_config = ConfigDict(extra='forbid')

    effect: str = Field(min_length=1, max_length=80)
    filename: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
    duration_seconds: float = Field(default=1.0, gt=0.0, le=30.0)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class ImageProvider(Protocol):
    """An adapter that can produce one image."""

    provider_id: str

    def capability_status(self) -> ProviderCapability: ...

    def generate_image(self, request: ImageRequest, *, out_dir: Path, clock=now) -> MediaArtifact: ...


class VideoProvider(Protocol):
    """An adapter that can produce one video."""

    provider_id: str

    def capability_status(self) -> ProviderCapability: ...

    def generate_video(self, request: VideoRequest, *, out_dir: Path, clock=now) -> MediaArtifact: ...


class VoiceProvider(Protocol):
    """An adapter that can produce a voiceover."""

    provider_id: str

    def capability_status(self) -> ProviderCapability: ...

    def generate_voice(self, request: VoiceRequest, *, out_dir: Path, clock=now) -> MediaArtifact: ...


class AudioProvider(Protocol):
    """An adapter that can produce music or sound effects."""

    provider_id: str

    def capability_status(self) -> ProviderCapability: ...

    def generate_music(self, request: MusicRequest, *, out_dir: Path, clock=now) -> MediaArtifact: ...

    def generate_sfx(self, request: SfxRequest, *, out_dir: Path, clock=now) -> MediaArtifact: ...


def write_artifact(
    *,
    out_dir: Path,
    filename: str,
    suffix: str,
    data: bytes,
    kind: MediaKind,
    probe: MediaProbe,
    provenance: ProvenanceRecord,
    clock=now,
) -> MediaArtifact:
    """Write bytes to a new file and return a verified artifact record.

    The file is created with jarvis.core.paths.safe_new_file, so an existing file is
    never overwritten. The bytes are read back and compared before the artifact is
    handed over; a mismatch raises VerificationFailed instead of returning an
    artifact whose checksum does not describe the file on disk.
    """
    if len(data) > MAX_FILE_BYTES:
        raise BudgetExceeded(f'the artifact would be {len(data)} bytes, above the {MAX_FILE_BYTES} byte ceiling')
    root = checked_directory(Path(out_dir), create=True)
    target = safe_new_file(root, filename, suffix)
    target.write_bytes(data)
    read_back = target.read_bytes()
    if read_back != data:
        raise VerificationFailed(f'the artifact at {target} does not read back byte-identical')
    return MediaArtifact(
        artifact_id=new_id('art'),
        kind=kind,
        path=str(target),
        byte_length=len(read_back),
        checksum=digest_bytes(read_back),
        probe=probe,
        provenance=provenance,
        created_at=clock(),
    )


def _palette(seed: bytes, count: int) -> list[tuple[int, int, int]]:
    """A deterministic list of RGB colours derived from a seed."""
    colours: list[tuple[int, int, int]] = []
    for index in range(count):
        block = hashlib.sha256(seed + index.to_bytes(2, 'big')).digest()
        colours.append((block[0], block[1], block[2]))
    return colours


def _render(width: int, height: int, colours: list[tuple[int, int, int]]) -> bytes:
    """Render a deterministic gradient with two accent blocks."""
    top = colours[0]
    bottom = colours[1]
    accent = colours[2]
    accent_two = colours[3]
    pixels = bytearray(width * height * 3)
    block_w = max(2, width // 5)
    block_h = max(2, height // 5)

    for row in range(height):
        ratio = row / max(1, height - 1)
        base = (
            round(top[0] + (bottom[0] - top[0]) * ratio),
            round(top[1] + (bottom[1] - top[1]) * ratio),
            round(top[2] + (bottom[2] - top[2]) * ratio),
        )
        for column in range(width):
            colour = base
            if column < block_w and row < block_h:
                colour = accent
            elif column >= width - block_w and row >= height - block_h:
                colour = accent_two
            offset = (row * width + column) * 3
            pixels[offset : offset + 3] = bytes(colour)
    return bytes(pixels)


class FixtureImageProvider:
    """A deterministic image adapter that writes a real PNG.

    The bytes depend only on the prompt, the seed and the requested size, so the same
    request always produces the same file and the same checksum.
    """

    provider_id = 'fixture-image'
    kind = 'image'

    def capability_status(self) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            kind=self.kind,
            configured=True,
            available=True,
            status='fixture',
            detail='deterministic local fixture; writes a real PNG and never contacts a service',
            model='fixture-png-1',
            transport='local',
        )

    def generate_image(self, request: ImageRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        seed = derive_seed(request.prompt.text, str(request.seed), f'{request.width}x{request.height}')
        colours = _palette(seed, 4)
        data = encode_png(request.width, request.height, _render(request.width, request.height, colours))
        return write_artifact(
            out_dir=out_dir,
            filename=request.filename,
            suffix='.png',
            data=data,
            kind=MediaKind.IMAGE,
            probe=MediaProbe(
                container='png',
                mime_type='image/png',
                width=request.width,
                height=request.height,
                codec='png',
                real_media=True,
            ),
            provenance=ProvenanceRecord(
                provider_id=self.provider_id,
                source='deterministic fixture adapter',
                license=LicenseKind.ORIGINAL,
                model='fixture-png-1',
                notes='generated locally from the prompt digest; no external model was called',
            ),
            clock=clock,
        )


class FixtureVideoProvider:
    """A deterministic video adapter that writes a documented fixture container.

    The bytes are not a codec stream: they are a real file with a magic header, a JSON
    header describing the intended frame geometry and a deterministic payload. The
    probe records 'real_media: false' so nothing downstream can claim a real video was
    produced by a video model.
    """

    provider_id = 'fixture-video'
    kind = 'video'

    def capability_status(self) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            kind=self.kind,
            configured=True,
            available=True,
            status='fixture',
            detail=(
                'deterministic local fixture; writes a fixture container, not a codec stream, '
                'and never contacts a service'
            ),
            model='fixture-video-1',
            transport='local',
        )

    def generate_video(self, request: VideoRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        seed = derive_seed(request.prompt.text, str(request.seed), str(request.duration_seconds))
        header = {
            'width': request.width,
            'height': request.height,
            'fps': request.fps,
            'duration_seconds': request.duration_seconds,
            'container': VIDEO_CONTAINER,
        }
        payload = b''
        counter = 0
        while len(payload) < 65536:
            payload += hashlib.sha256(seed + counter.to_bytes(4, 'big')).digest()
            counter += 1
        data = VIDEO_MAGIC + b'\n' + json.dumps(header, sort_keys=True).encode('utf-8') + b'\n' + payload[:65536]
        return write_artifact(
            out_dir=out_dir,
            filename=request.filename,
            suffix='.jvid',
            data=data,
            kind=MediaKind.VIDEO,
            probe=MediaProbe(
                container=VIDEO_CONTAINER,
                mime_type='application/vnd.jarvis.fixture-video',
                width=request.width,
                height=request.height,
                fps=request.fps,
                duration_seconds=request.duration_seconds,
                codec='fixture-payload',
                real_media=False,
            ),
            provenance=ProvenanceRecord(
                provider_id=self.provider_id,
                source='deterministic fixture adapter',
                license=LicenseKind.ORIGINAL,
                model='fixture-video-1',
                notes='fixture container, not an encoded video stream',
            ),
            clock=clock,
        )


class FixtureVoiceProvider:
    """A deterministic voice adapter that writes a real RIFF/WAVE file."""

    provider_id = 'fixture-voice'
    kind = 'voice'

    def capability_status(self) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            kind=self.kind,
            configured=True,
            available=True,
            status='fixture',
            detail='deterministic local fixture; writes a real WAV file and never contacts a service',
            model='fixture-voice-1',
            transport='local',
        )

    def generate_voice(self, request: VoiceRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        estimated = estimate_duration_seconds(request.text)
        duration = min(estimated, request.max_seconds)
        frames = int(duration * request.sample_rate)
        seed = derive_seed(request.text, request.voice_id)
        samples = deterministic_samples(seed, frames=frames, sample_rate=request.sample_rate)
        data = encode_wav(samples, sample_rate=request.sample_rate)
        return write_artifact(
            out_dir=out_dir,
            filename=request.filename,
            suffix='.wav',
            data=data,
            kind=MediaKind.AUDIO,
            probe=MediaProbe(
                container='wav',
                mime_type='audio/wav',
                sample_rate=request.sample_rate,
                channels=1,
                duration_seconds=round(frames / request.sample_rate, 3),
                codec='pcm_s16le',
                real_media=True,
            ),
            provenance=ProvenanceRecord(
                provider_id=self.provider_id,
                source='deterministic fixture adapter',
                license=LicenseKind.ORIGINAL,
                model='fixture-voice-1',
                notes='synthetic tone standing in for narration; no speech model was called',
            ),
            clock=clock,
        )


class FixtureMusicProvider:
    """A deterministic music adapter that writes a real RIFF/WAVE file."""

    provider_id = 'fixture-music'
    kind = 'music'

    def capability_status(self) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            kind=self.kind,
            configured=True,
            available=True,
            status='fixture',
            detail='deterministic local fixture; disabled by default at the workflow level',
            model='fixture-music-1',
            transport='local',
        )

    def generate_music(self, request: MusicRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        frames = int(request.duration_seconds * FIXTURE_SAMPLE_RATE)
        seed = derive_seed(request.mood, str(request.seed))
        samples = deterministic_samples(seed, frames=frames, sample_rate=FIXTURE_SAMPLE_RATE, frequency=330.0)
        data = encode_wav(samples, sample_rate=FIXTURE_SAMPLE_RATE)
        return write_artifact(
            out_dir=out_dir,
            filename=request.filename,
            suffix='.wav',
            data=data,
            kind=MediaKind.AUDIO,
            probe=MediaProbe(
                container='wav',
                mime_type='audio/wav',
                sample_rate=FIXTURE_SAMPLE_RATE,
                channels=1,
                duration_seconds=request.duration_seconds,
                codec='pcm_s16le',
                real_media=True,
            ),
            provenance=ProvenanceRecord(
                provider_id=self.provider_id,
                source='deterministic fixture adapter',
                license=LicenseKind.ORIGINAL,
                model='fixture-music-1',
                notes='synthetic tone standing in for a music bed',
            ),
            clock=clock,
        )


class FixtureSfxProvider:
    """A deterministic sound-effect adapter that writes a real RIFF/WAVE file."""

    provider_id = 'fixture-sfx'
    kind = 'sfx'

    def capability_status(self) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            kind=self.kind,
            configured=True,
            available=True,
            status='fixture',
            detail='deterministic local fixture; disabled by default at the workflow level',
            model='fixture-sfx-1',
            transport='local',
        )

    def generate_sfx(self, request: SfxRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        frames = int(request.duration_seconds * FIXTURE_SAMPLE_RATE)
        seed = derive_seed(request.effect, str(request.seed))
        samples = deterministic_samples(seed, frames=frames, sample_rate=FIXTURE_SAMPLE_RATE, frequency=110.0)
        data = encode_wav(samples, sample_rate=FIXTURE_SAMPLE_RATE)
        return write_artifact(
            out_dir=out_dir,
            filename=request.filename,
            suffix='.wav',
            data=data,
            kind=MediaKind.AUDIO,
            probe=MediaProbe(
                container='wav',
                mime_type='audio/wav',
                sample_rate=FIXTURE_SAMPLE_RATE,
                channels=1,
                duration_seconds=request.duration_seconds,
                codec='pcm_s16le',
                real_media=True,
            ),
            provenance=ProvenanceRecord(
                provider_id=self.provider_id,
                source='deterministic fixture adapter',
                license=LicenseKind.ORIGINAL,
                model='fixture-sfx-1',
                notes='synthetic tone standing in for a sound effect',
            ),
            clock=clock,
        )


def default_providers() -> dict[str, Any]:
    """The adapters the studio ships with.

    The local fixtures are available. The remote adapters are registered so that the
    capability report can name them as unauthorised instead of pretending they do not
    exist. The transports are registered too: they hold no credential and no
    authorisation, so they report 'not_authorised' and refuse every call.
    """
    from .transports import default_transports

    providers: dict[str, Any] = {
        'fixture-image': FixtureImageProvider(),
        'fixture-video': FixtureVideoProvider(),
        'fixture-voice': FixtureVoiceProvider(),
        'fixture-music': FixtureMusicProvider(),
        'fixture-sfx': FixtureSfxProvider(),
        'remote-image': RemoteCreativeProvider('remote-image', kind='image'),
        'remote-video': RemoteCreativeProvider('remote-video', kind='video'),
        'remote-voice': RemoteCreativeProvider('remote-voice', kind='voice'),
    }
    providers.update(default_transports())
    return providers


class RemoteCreativeProvider:
    """A remote adapter this build never contacts.

    The adapter exists so the studio can report the capability honestly. It reports
    'not_authorised' and refuses every generation call. There is no network code in
    this module: there is no client, no credential lookup and no socket to open, so a
    stray call cannot leak anything.
    """

    def __init__(self, provider_id: str, *, kind: str, model: str | None = None) -> None:
        self.provider_id = provider_id
        self.kind = kind
        self.model = model

    def capability_status(self) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            kind=self.kind,
            configured=False,
            available=False,
            status='not_authorised',
            detail=(
                f'the owner has not authorised {self.provider_id}; no request was made and no '
                'credential was read'
            ),
            model=self.model,
            transport='none',
        )

    def generate_image(self, request: ImageRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        raise Refused(f'{self.provider_id} is not authorised; nothing was generated')

    def generate_video(self, request: VideoRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        raise Refused(f'{self.provider_id} is not authorised; nothing was generated')

    def generate_voice(self, request: VoiceRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        raise Refused(f'{self.provider_id} is not authorised; nothing was generated')

    def generate_music(self, request: MusicRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        raise Refused(f'{self.provider_id} is not authorised; nothing was generated')

    def generate_sfx(self, request: SfxRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        raise Refused(f'{self.provider_id} is not authorised; nothing was generated')
