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
from ..pricing import Pricing
from ..providers import ImageRequest, MusicRequest, SfxRequest, VideoRequest, VoiceRequest
from .base import RemoteTransport


class ImageTransport(RemoteTransport):
    """A transport that generates images.

    The price is the one Google publishes for Imagen 4, in the unit Google
    publishes it in: one generated image. It was the same number before, but it
    was not the vendor's number - now it is, and the page it came from is
    recorded beside it.
    """

    provider_id = 'transport-image'
    kind = 'image'
    model_name = 'imagen-4'
    containers = ('png', 'jpeg', 'webp', 'gif')
    pricing = Pricing(
        vendor='Google (Vertex AI)',
        model='Imagen 4',
        price=0.04,
        unit='per 1 count (one generated image)',
        source_url='https://cloud.google.com/vertex-ai/generative-ai/pricing',
        as_of='2026-12-07',
        free_tier='no free tier for this model',
    )
    unit_cost = pricing.price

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
    """A transport that generates video.

    Google prices Veo 3.1 per generated video, not per second, so the unit
    changed with the number: a ten second video and a sixty second video cost
    the same at Google's rate.
    """

    provider_id = 'transport-video'
    kind = 'video'
    model_name = 'veo-3.1'
    containers = ('mp4', 'webm', 'matroska')
    pricing = Pricing(
        vendor='Google (Vertex AI)',
        model='Veo 3.1',
        price=0.20,
        unit='per 1 count (one generated video)',
        source_url='https://cloud.google.com/vertex-ai/generative-ai/pricing',
        as_of='2026-12-07',
        free_tier='no free tier for this model',
        note='the unit is one generated video, not one second of video',
    )
    unit_cost = pricing.price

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
    """A transport that generates a voiceover.

    ElevenLabs publishes this price per thousand characters, so a long voiceover
    costs more than a short one and the charge follows the text.
    """

    provider_id = 'transport-voice'
    kind = 'voice'
    model_name = 'elevenlabs-v4'
    containers = ('wav', 'mp3', 'ogg', 'flac')
    pricing = Pricing(
        vendor='ElevenLabs',
        model='ElevenLabs v4',
        price=0.08,
        unit='per 1K characters',
        source_url='https://elevenlabs.io/pricing/api',
        as_of='2026-12-07',
        free_tier='a free API tier exists',
    )
    unit_cost = pricing.price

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
            # The published price is per thousand characters, so the charge follows
            # the text the owner asked to be spoken.
            units=max(len(request.text or ''), 1) / 1000.0,
        )


class MusicTransport(RemoteTransport):
    """A transport that generates a music bed.

    ElevenLabs publishes this price per minute of music, so the charge follows
    the duration the owner asked for.
    """

    provider_id = 'transport-music'
    kind = 'music'
    model_name = 'elevenlabs-music'
    containers = ('wav', 'mp3', 'ogg', 'flac')
    pricing = Pricing(
        vendor='ElevenLabs',
        model='ElevenLabs Music',
        price=0.15,
        unit='per minute',
        source_url='https://elevenlabs.io/pricing/api',
        as_of='2026-12-07',
        free_tier='a free API tier exists',
    )
    unit_cost = pricing.price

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
            # The published price is per minute of music.
            units=max(request.duration_seconds, 0) / 60.0,
        )


class SfxTransport(RemoteTransport):
    """A transport that generates a sound effect.

    ElevenLabs publishes this price per minute. Its own pages disagree - the
    pricing page says per minute, the capability page says forty credits per
    second - so the note records that, and the cheaper of the two readings is
    not the one the studio charges.
    """

    provider_id = 'transport-sfx'
    kind = 'sfx'
    model_name = 'elevenlabs-sound-effects'
    containers = ('wav', 'mp3', 'ogg', 'flac')
    pricing = Pricing(
        vendor='ElevenLabs',
        model='ElevenLabs Sound Effects',
        price=0.12,
        unit='per minute',
        source_url='https://elevenlabs.io/pricing/api',
        as_of='2026-12-07',
        free_tier='a free API tier exists',
        note=(
            'the vendor pages disagree: the pricing page says per minute, the capability '
            'page says forty credits per second. Confirm against an invoice before a real '
            'purchase.'
        ),
    )
    unit_cost = pricing.price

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
            # The published price is per minute of the effect.
            units=max(request.duration_seconds, 0) / 60.0,
        )
