"""The five remote creative transports (CRE-01 / F5-04).

One transport per kind of media: image, video, voiceover, music and sound effect.
Each one speaks the same small JSON protocol and each one obeys the same rules:
a credential and an explicit authorisation are required, the cost is bounded, and
the artifact is verified before it is handed to the studio.
"""

from __future__ import annotations

from pathlib import Path

from ...core.clock import now
from ..models import MediaArtifact, MediaKind
from ..providers import ImageRequest, MusicRequest, SfxRequest, VideoRequest, VoiceRequest
from .base import RemoteTransport


class ImageTransport(RemoteTransport):
    """A transport that generates images."""

    provider_id = 'transport-image'
    kind = 'image'
    model_name = 'image-model-1'
    containers = ('png', 'jpeg', 'webp', 'gif')
    unit_cost = 0.04

    def generate_image(self, request: ImageRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        """Generate one image and return it verified."""
        payload = {
            'kind': 'image',
            'model': self.model_name,
            'prompt': request.prompt.text,
            'tokens': list(request.prompt.tokens),
            'width': request.width,
            'height': request.height,
            'seed': request.seed,
        }
        return self._generate(
            payload=payload,
            out_dir=out_dir,
            kind=MediaKind.IMAGE,
            filename=request.filename,
            clock=clock,
        )


class VideoTransport(RemoteTransport):
    """A transport that generates video."""

    provider_id = 'transport-video'
    kind = 'video'
    model_name = 'video-model-1'
    containers = ('mp4', 'webm', 'matroska')
    unit_cost = 0.2

    def generate_video(self, request: VideoRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        """Generate one video and return it verified."""
        payload = {
            'kind': 'video',
            'model': self.model_name,
            'prompt': request.prompt.text,
            'tokens': list(request.prompt.tokens),
            'width': request.width,
            'height': request.height,
            'fps': request.fps,
            'duration_seconds': request.duration_seconds,
            'seed': request.seed,
        }
        return self._generate(
            payload=payload,
            out_dir=out_dir,
            kind=MediaKind.VIDEO,
            filename=request.filename,
            clock=clock,
        )


class VoiceTransport(RemoteTransport):
    """A transport that generates a voiceover."""

    provider_id = 'transport-voice'
    kind = 'voice'
    model_name = 'voice-model-1'
    containers = ('wav', 'mp3', 'ogg', 'flac')
    unit_cost = 0.01

    def generate_voice(self, request: VoiceRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        """Generate one voiceover and return it verified."""
        payload = {
            'kind': 'voice',
            'model': self.model_name,
            'text': request.text,
            'voice_id': request.voice_id,
            'sample_rate': request.sample_rate,
            'max_seconds': request.max_seconds,
        }
        return self._generate(
            payload=payload,
            out_dir=out_dir,
            kind=MediaKind.AUDIO,
            filename=request.filename,
            clock=clock,
        )


class MusicTransport(RemoteTransport):
    """A transport that generates a music bed."""

    provider_id = 'transport-music'
    kind = 'music'
    model_name = 'music-model-1'
    containers = ('wav', 'mp3', 'ogg', 'flac')
    unit_cost = 0.05

    def generate_music(self, request: MusicRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        """Generate one music bed and return it verified."""
        payload = {
            'kind': 'music',
            'model': self.model_name,
            'mood': request.mood,
            'duration_seconds': request.duration_seconds,
            'seed': request.seed,
        }
        return self._generate(
            payload=payload,
            out_dir=out_dir,
            kind=MediaKind.AUDIO,
            filename=request.filename,
            clock=clock,
        )


class SfxTransport(RemoteTransport):
    """A transport that generates a sound effect."""

    provider_id = 'transport-sfx'
    kind = 'sfx'
    model_name = 'sfx-model-1'
    containers = ('wav', 'mp3', 'ogg', 'flac')
    unit_cost = 0.02

    def generate_sfx(self, request: SfxRequest, *, out_dir: Path, clock=now) -> MediaArtifact:
        """Generate one sound effect and return it verified."""
        payload = {
            'kind': 'sfx',
            'model': self.model_name,
            'effect': request.effect,
            'duration_seconds': request.duration_seconds,
            'seed': request.seed,
        }
        return self._generate(
            payload=payload,
            out_dir=out_dir,
            kind=MediaKind.AUDIO,
            filename=request.filename,
            clock=clock,
        )
