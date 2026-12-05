"""Voiceover, music and sound-effect workflows (CRE-01 / F5-04).

The voiceover workflow is always available with a local fixture adapter. Music and
sound effects are **disabled by default**: a caller has to enable them explicitly for
a project, so a stray call can never add an audio bed nobody asked for.

No adapter in this module contacts a service. A remote adapter reports
'not_authorised' and the workflow refuses before anything is written.
"""

from __future__ import annotations

from pathlib import Path

from ..core.clock import now
from ..core.errors import Refused
from .models import MediaArtifact
from .providers import (
    AudioProvider,
    MusicRequest,
    SfxRequest,
    VoiceProvider,
    VoiceRequest,
)

#: The message used when music or sound effects are requested without being enabled.
DISABLED_MESSAGE = (
    '{kind} generation is disabled by default. Enable it explicitly for this project '
    'before generating {kind}.'
)


def generate_voiceover(
    request: VoiceRequest,
    provider: VoiceProvider,
    *,
    out_dir: Path,
    clock=now,
) -> MediaArtifact:
    """Generate a voiceover with the given adapter.

    Refuses when the adapter does not report itself as available, so an unauthorised
    adapter never reaches the point of writing a file.
    """
    status = provider.capability_status()
    if not status.available:
        raise Refused(f'voice adapter {provider.provider_id} is not available: {status.detail}')
    return provider.generate_voice(request, out_dir=out_dir, clock=clock)


def generate_music(
    request: MusicRequest,
    provider: AudioProvider,
    *,
    out_dir: Path,
    enabled: bool = False,
    clock=now,
) -> MediaArtifact:
    """Generate a music bed.

    Refused unless 'enabled' is true, and refused when the adapter is unavailable.
    """
    if not enabled:
        raise Refused(DISABLED_MESSAGE.format(kind='music'))
    status = provider.capability_status()
    if not status.available:
        raise Refused(f'music adapter {provider.provider_id} is not available: {status.detail}')
    return provider.generate_music(request, out_dir=out_dir, clock=clock)


def generate_sound_effect(
    request: SfxRequest,
    provider: AudioProvider,
    *,
    out_dir: Path,
    enabled: bool = False,
    clock=now,
) -> MediaArtifact:
    """Generate a sound effect.

    Refused unless 'enabled' is true, and refused when the adapter is unavailable.
    """
    if not enabled:
        raise Refused(DISABLED_MESSAGE.format(kind='sound effect'))
    status = provider.capability_status()
    if not status.available:
        raise Refused(f'sound-effect adapter {provider.provider_id} is not available: {status.detail}')
    return provider.generate_sfx(request, out_dir=out_dir, clock=clock)
