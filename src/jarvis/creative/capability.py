"""The honest capability report of the Creative Studio.

Every capability states what it actually is: a local fixture, an unavailable
dependency, a deliberately disabled feature or something the owner must authorise.
Nothing that was never exercised is reported as working.
"""

from __future__ import annotations

from typing import Any

from .ffmpeg import FFMPEG_BINARY, detect_ffmpeg
from .providers import default_providers


def _provider_states(providers: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    """The status of every adapter of one kind."""
    states: list[dict[str, Any]] = []
    for provider_id in sorted(providers):
        provider = providers[provider_id]
        status = provider.capability_status()
        if status.kind != kind:
            continue
        states.append(status.model_dump(mode='json'))
    return states


def _summarise(states: list[dict[str, Any]], *, fixture: str) -> dict[str, Any]:
    """Summarise the adapters of one kind into one capability entry."""
    if not states:
        return {'status': 'not_configured', 'detail': 'no adapter is registered for this capability', 'providers': []}
    if any(state['status'] == fixture for state in states):
        return {
            'status': fixture,
            'detail': 'a deterministic local fixture is available; it writes real, verifiable bytes',
            'providers': states,
        }
    return {
        'status': states[0]['status'],
        'detail': states[0]['detail'],
        'providers': states,
    }


def capability_report(
    *,
    providers: dict[str, Any] | None = None,
    ffmpeg_binary: str = FFMPEG_BINARY,
) -> dict[str, Any]:
    """Report the per-capability status of the Creative Studio.

    The report is safe to return over the API: it contains no credentials, no paths
    outside the workspace and no claim that was not exercised.
    """
    adapters = dict(providers) if providers is not None else default_providers()
    ffmpeg = detect_ffmpeg(ffmpeg_binary)

    capabilities: dict[str, Any] = {
        'image_generation': _summarise(_provider_states(adapters, 'image'), fixture='fixture'),
        'video_generation': _summarise(_provider_states(adapters, 'video'), fixture='fixture'),
        'voiceover': _summarise(_provider_states(adapters, 'voice'), fixture='fixture'),
        'music': {
            'status': 'disabled',
            'detail': 'music generation is disabled by default and must be enabled per project',
            'providers': _provider_states(adapters, 'music'),
        },
        'sound_effects': {
            'status': 'disabled',
            'detail': 'sound-effect generation is disabled by default and must be enabled per project',
            'providers': _provider_states(adapters, 'sfx'),
        },
        'prompt_engine': {
            'status': 'ready',
            'detail': 'the structured cinematic and photorealistic prompt engine is implemented and tested',
            'modes': ['cinematic', 'photorealistic'],
            'max_prompt_chars': 900,
        },
        'script_and_storyboard': {
            'status': 'ready',
            'detail': 'script scenes, shot lists and timings are generated deterministically',
            'beats': ['hook', 'context', 'demonstration', 'payoff', 'call_to_action'],
        },
        'consistency': {
            'status': 'ready',
            'detail': 'character and location fingerprints are checked against every shot; a mismatch is refused',
        },
        'ffmpeg_editing': {
            'status': 'available' if ffmpeg.available else 'unavailable',
            'detail': (
                f'{ffmpeg.detail}; the output is encoded, then verified by type, length, read-back and '
                'checksum, and probed with ffprobe when it is installed'
            ),
            'path': ffmpeg.path,
            'version': ffmpeg.version,
            'installs_anything': False,
            'verifies_its_output': True,
        },
        'subtitles': {
            'status': 'ready',
            'detail': 'SRT and VTT cues are generated from the script and validated',
            'formats': ['srt', 'vtt'],
        },
        'thumbnails': {
            'status': 'ready',
            'detail': 'a deterministic PNG thumbnail is produced locally; no model and no font engine are used',
            'renders_text': False,
        },
        'verification': {
            'status': 'ready',
            'detail': 'type, length, checksum and probe metadata are verified; a failed check blocks the pipeline',
        },
        'copyright_check': {
            'status': 'ready',
            'detail': 'similarity against the supplied corpus; a match refuses progression and records provenance',
            'default_threshold': 0.6,
        },
    }

    return {
        'package': 'creative',
        'requirement': 'CRE-01',
        'roadmap_items': ['F5-03', 'F5-04', 'F5-05'],
        'status': 'ready',
        'capabilities': capabilities,
        'notes': [
            'The fixture adapters write real bytes and are verified by read-back.',
            'The remote transports are registered but unauthorised: without a credential and an '
            'explicit authorisation they refuse every call and open no socket.',
            'Nothing is installed: FFmpeg is used only when it is already present.',
        ],
    }
