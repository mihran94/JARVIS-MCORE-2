"""Safe defaults and explicit feature flags.

The config file exists so an operator can see every knob in one place. It cannot enable a
capability: :meth:`Config.assert_features_disabled` refuses to start when any feature flag
is true, because none of those capabilities is implemented or accepted in Phase 1. Editing
the file therefore cannot turn on voice, a live provider or a browser.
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

#: Capabilities that are named in the blueprint but not implemented in Phase 1.
KNOWN_FEATURES = (
    'voice',
    'live_provider',
    'browser',
    'windows_uia',
    'memory',
    'mcp',
    'scheduler',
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

    def assert_features_disabled(self) -> None:
        """Refuse to start if any unimplemented capability is flagged on."""
        enabled = sorted(name for name, value in self.features.items() if value)
        if enabled:
            raise Refused(
                'These features are flagged on in config but are not implemented or accepted in '
                f'Phase 1: {", ".join(enabled)}. Set them to false.'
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
