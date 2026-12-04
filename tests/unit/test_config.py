"""Configuration and profile selection."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.app import App
from jarvis.config import DEFAULT_CONFIG_PATH, PROFILE_MODES, Config
from jarvis.core.errors import Refused


def test_default_config_file_is_loaded():
    config = Config.load()
    assert Path(config.source) == DEFAULT_CONFIG_PATH
    assert config.host == '127.0.0.1'
    assert config.port == 8765
    assert config.provider == 'mock'
    assert config.profile_mode == 'auto'


def test_every_feature_flag_is_disabled_by_default():
    config = Config.load()
    assert config.features, 'the config must name the features it withholds'
    assert all(value is False for value in config.features.values())
    config.assert_features_disabled()


def test_enabling_an_unimplemented_feature_refuses_to_start(tmp_path: Path):
    config = Config.load()
    hostile = type(config)(**{**config.__dict__, 'features': {**config.features, 'voice': True}})
    with pytest.raises(Refused) as excinfo:
        hostile.assert_features_disabled()
    assert 'voice' in str(excinfo.value)

    with pytest.raises(Refused):
        App.open(tmp_path / 'data', config=hostile)


def test_limits_come_from_config():
    config = Config.load()
    limits = config.build_limits()
    assert limits.max_actions == 8
    assert limits.max_tool_calls == 16
    assert limits.max_cost == 0.0
    assert limits.max_output_bytes == 1_048_576


def test_missing_config_file_falls_back_to_built_in_defaults(tmp_path: Path):
    config = Config.load(tmp_path / 'nope.toml')
    assert config.source == 'built-in defaults'
    assert config.host == '127.0.0.1'
    config.assert_features_disabled()


def test_invalid_profile_mode_is_refused():
    config = Config.load()
    broken = type(config)(**{**config.__dict__, 'profile_mode': 'turbo'})
    with pytest.raises(Refused):
        broken.validate()


def test_invalid_port_is_refused():
    config = Config.load()
    broken = type(config)(**{**config.__dict__, 'port': 0})
    with pytest.raises(Refused):
        broken.validate()


def test_auto_profile_resolves_from_real_hardware(app):
    assert app.profile in ('lite', 'hybrid', 'ultra')
    assert app.orchestrator.profile == app.profile


def test_manual_profile_override_is_recorded(tmp_path: Path):
    with App.open(tmp_path / 'data', profile='lite') as app:
        assert app.profile == 'lite'
        assert app.orchestrator.status()['profile'] == 'lite'


def test_unknown_profile_is_refused(tmp_path: Path):
    with pytest.raises(Refused):
        App.open(tmp_path / 'data', profile='turbo')


def test_profile_modes_match_the_blueprint():
    assert PROFILE_MODES == ('auto', 'lite', 'hybrid', 'ultra')


def test_status_and_capabilities_expose_the_profile(app):
    assert app.orchestrator.status()['profile'] == app.profile
    assert app.orchestrator.capabilities()['profile'] == app.profile
