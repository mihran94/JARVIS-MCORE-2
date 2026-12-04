"""YouTube Studio (YT-01, roadmap F5-05 and F5-06).

One durable state machine carries a bundle through ten stages: research, script,
storyboard, voiceover, video, editing, thumbnail, SEO, quality verification and owner
approval. Every stage records its artifact, the checksum of that artifact and its
provenance.

The official YouTube API is an interface, not an implementation: uploads are private
only, analytics are read-only, and the integration stays disabled until the owner
authorises it. Publication requires a separate, explicit, single-use owner approval
token and never happens automatically.
"""

from __future__ import annotations

from .approval import DEFAULT_TTL_SECONDS, ApprovalService
from .capability import capability_report
from .models import (
    PUBLISH_SCOPE,
    STAGE_ORDER,
    VISIBILITY_PRIVATE,
    ApprovalRecord,
    Bundle,
    BundleStatus,
    PublishResult,
    QualityCheck,
    QualityReport,
    SeoMetadata,
    Stage,
    StageArtifact,
    StageState,
    StageStatus,
    parse_model,
    stage_index,
)
from .quality import EXPECTED_KINDS, QualityVerifier
from .studio import YouTubeStudio, build_youtube_studio
from .transports import YouTubeDataApiTransport, default_transport
from .workflow import YouTubeWorkflow
from .youtube_api import (
    ApiCapability,
    DisabledTransport,
    UploadResult,
    UploadTransport,
    YouTubeApiClient,
)

__all__ = [
    'ApiCapability',
    'ApprovalRecord',
    'ApprovalService',
    'Bundle',
    'BundleStatus',
    'DEFAULT_TTL_SECONDS',
    'DisabledTransport',
    'EXPECTED_KINDS',
    'PUBLISH_SCOPE',
    'PublishResult',
    'QualityCheck',
    'QualityReport',
    'QualityVerifier',
    'SeoMetadata',
    'STAGE_ORDER',
    'Stage',
    'StageArtifact',
    'StageState',
    'StageStatus',
    'UploadResult',
    'UploadTransport',
    'VISIBILITY_PRIVATE',
    'YouTubeApiClient',
    'YouTubeDataApiTransport',
    'YouTubeStudio',
    'YouTubeWorkflow',
    'build_youtube_studio',
    'capability_report',
    'default_transport',
    'parse_model',
    'stage_index',
]
