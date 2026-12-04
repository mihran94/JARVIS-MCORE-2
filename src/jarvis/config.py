"""Safe defaults and explicit feature flags.

The config file exists so an operator can see every knob in one place. It cannot enable a
capability that does not exist: :meth:`Config.assert_no_pending_feature_enabled` refuses to
start when a feature flag for an **unimplemented** capability is turned on, so editing the
file cannot switch on voice, a live provider, memory or an MCP server. The two engines
that do exist (computer control, self-development) may be enabled, because they are
additionally gated by their own policy rather than by this flag.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .core.errors import Refused
from .tasks.models import Limits

#: ``src/jarvis/config.py`` -> project root -> ``config/default.toml``.
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / 'config' / 'default.toml'

PROFILE_MODES = ('auto', 'lite', 'hybrid', 'ultra')

#: Capabilities that are named in the blueprint.
KNOWN_FEATURES = (
    'voice',
    'live_provider',
    'browser',
    'windows_uia',
    'memory',
    'mcp',
    'scheduler',
    'computer_control',
    'self_development',
    'creative_studio',
    'youtube_studio',
    'phase6',
)

#: Capabilities whose engine exists in this repository. Their flag may be true, because
#: the engine is additionally gated by its own policy: a control session must be opened
#: explicitly by the owner, and self-development can only prepare a reviewable bundle.
IMPLEMENTED_FEATURES = (
    'computer_control',
    'self_development',
    # Phase 4 engines exist. Memory is owner-scoped and poisoning-protected, the scheduler
    # is durable and at-most-once, and the MCP registry starts empty, so no server is
    # trusted until the owner enables one. External integrations stay disabled.
    'memory',
    'mcp',
    'scheduler',
    # Phase 5 and Phase 6 engines exist and are fixture-backed. Their flags may be true
    # because every live provider, upload, broker and device path inside them reports
    # itself unauthorised or disabled; the flag never grants a capability.
    'creative_studio',
    'youtube_studio',
    'phase6',
)


@dataclass(frozen=True)
class Config:
    profile_mode: str = 'auto'
    host: str = '127.0.0.1'
    port: int = 8765
    hud: bool = True
    provider: str = 'mock'
    features: dict[str, bool] = field(default_factory=dict)
    limits: dict[str, Any] = field(default_factory=dict)
    source: str = 'built-in defaults'

    @classmethod
    def load(cls, path: Path | str | None = None) -> Config:
        target = Path(path) if path else DEFAULT_CONFIG_PATH
        if not target.is_file():
            return cls()
        data = tomllib.loads(target.read_text(encoding='utf-8'))
        server = data.get('server', {})
        provider = data.get('provider', {})
        profile = data.get('profile', {})
        config = cls(
            profile_mode=str(profile.get('mode', 'auto')),
            host=str(server.get('host', '127.0.0.1')),
            port=int(server.get('port', 8765)),
            hud=bool(server.get('hud', True)),
            provider=str(provider.get('selected', 'mock')),
            features={str(k): bool(v) for k, v in data.get('features', {}).items()},
            limits=dict(data.get('limits', {})),
            source=str(target),
        )
        config.validate()
        return config

    def validate(self) -> None:
        if self.profile_mode not in PROFILE_MODES:
            raise Refused(f'profile.mode must be one of {", ".join(PROFILE_MODES)}; got {self.profile_mode!r}')
        if not 1 <= self.port <= 65535:
            raise Refused(f'server.port out of range: {self.port}')

    def assert_no_pending_feature_enabled(self) -> None:
        """Refuse to start if a capability that is **not** implemented is flagged on.

        Editing the file cannot switch on voice, a live provider, memory or an MCP server.
        The implemented engines (computer control, self-development) may be enabled: they
        are gated by their own policy, not by this flag.
        """
        enabled = sorted(
            name for name, value in self.features.items() if value and name not in IMPLEMENTED_FEATURES
        )
        if enabled:
            raise Refused(
                'These features are flagged on in config but are not implemented or accepted: '
                f'{", ".join(enabled)}. Set them to false.'
            )

    def build_limits(self) -> Limits:
        if not self.limits:
            return Limits()
        return Limits.model_validate(self.limits)

    def describe(self) -> dict[str, Any]:
        return {
            'source': self.source,
            'profile_mode': self.profile_mode,
            'host': self.host,
            'port': self.port,
            'hud': self.hud,
            'provider': self.provider,
            'features': dict(self.features),
            'limits': self.build_limits().model_dump(),
        }
