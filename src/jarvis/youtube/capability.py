"""The honest capability report of the YouTube Studio.

The report distinguishes the workflow, which is implemented and exercised, from the
upload, which is disabled until the owner authorises it and wires a transport.
"""

from __future__ import annotations

from typing import Any

from .models import PUBLISH_SCOPE, STAGE_ORDER, VISIBILITY_PRIVATE
from .youtube_api import YouTubeApiClient


def capability_report(*, api: YouTubeApiClient | None = None) -> dict[str, Any]:
    """Report the per-capability status of the YouTube Studio.

    The report is safe to return over the API: it contains no token, no credential and
    no claim that was not exercised.
    """
    client = api or YouTubeApiClient()
    upload = client.capability_status()

    capabilities: dict[str, Any] = {
        'workflow': {
            'status': 'ready',
            'detail': 'the ten-stage state machine is implemented, durable and exercised',
            'stages': [str(stage) for stage in STAGE_ORDER],
            'durable': True,
            'skips_allowed': False,
        },
        'research': {'status': 'ready', 'detail': 'the research record is written and checksummed'},
        'script': {'status': 'ready', 'detail': 'the script record is written and checksummed'},
        'storyboard': {'status': 'ready', 'detail': 'the storyboard record is written and checksummed'},
        'voiceover': {'status': 'ready', 'detail': 'the voiceover record is written and checksummed'},
        'video': {'status': 'ready', 'detail': 'the video record is written and checksummed'},
        'editing': {'status': 'ready', 'detail': 'the edit and the subtitles are written and checksummed'},
        'thumbnail': {'status': 'ready', 'detail': 'the thumbnail record is written and checksummed'},
        'seo': {'status': 'ready', 'detail': 'the metadata record is written, validated and checksummed'},
        'quality_verification': {
            'status': 'ready',
            'detail': 'every check is recorded; a failure sends the bundle back to the stage that must be redone',
            'can_fail_a_bundle': True,
            'sends_back': True,
        },
        'owner_approval': {
            'status': 'ready',
            'detail': 'the owner approval stage needs an identity and a recorded decision',
            'required_for_publication': True,
            'scope': PUBLISH_SCOPE,
        },
        'upload': {
            'status': upload.status,
            'detail': upload.detail,
            'visibility': VISIBILITY_PRIVATE,
            'visibility_options': [VISIBILITY_PRIVATE],
            'transport': upload.transport,
        },
        'analytics': {
            'status': upload.status,
            'detail': 'analytics are read-only; the client has no write path for them',
            'mode': 'read_only',
            'transport': upload.transport,
        },
        'publishing': {
            'status': 'blocked_without_owner_approval',
            'detail': (
                'publication requires a separate, explicit, single-use owner approval token; '
                'nothing is published automatically'
            ),
            'automatic': False,
        },
    }

    return {
        'package': 'youtube',
        'requirement': 'YT-01',
        'roadmap_items': ['F5-05', 'F5-06'],
        'status': 'ready',
        'capabilities': capabilities,
        'notes': [
            'Every stage records its artifact, its checksum and its provenance.',
            'The upload path is private only and stays disabled until it is authorised.',
            'No publication happens without an owner approval token.',
        ],
    }
