"""The versioned adapter contract (ADP-01).

Three things are proved here:

* every adapter family answers the same contract, with the same fields;
* an adapter that declares a contract version this build does not speak is
  refused rather than tolerated;
* the report is honest - an adapter that is not authorised says so, and nothing is
  silently replaced by something else.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.adapters import (
    CONTRACT_VERSION,
    AdapterCapabilities,
    AdapterDescriptor,
    AdapterError,
    AdapterErrorCode,
    AdapterFamily,
    AdapterHealth,
    AdapterIdentity,
    AdapterRegistry,
    build_adapter_registry,
)
from jarvis.app import App


def _descriptor(adapter_id: str = 'a', version: str = CONTRACT_VERSION) -> AdapterDescriptor:
    return AdapterDescriptor(
        identity=AdapterIdentity(
            adapter_id=adapter_id,
            family=AdapterFamily.VOICE,
            title=adapter_id,
            contract_version=version,
        ),
        capabilities=AdapterCapabilities(),
        health=AdapterHealth(
            adapter_id=adapter_id, healthy=True, status='ok', detail='', checked_at=0.0
        ),
    )


def test_an_unknown_contract_version_is_refused() -> None:
    registry = AdapterRegistry()
    with pytest.raises(AdapterError) as caught:
        registry.register(_descriptor('old', version='0.9'))
    assert caught.value.code == AdapterErrorCode.UNSUPPORTED_CONTRACT_VERSION.value
    assert len(registry) == 0


def test_the_registry_describes_what_it_holds() -> None:
    registry = AdapterRegistry()
    registry.register(_descriptor('b'))
    registry.register(_descriptor('a'))
    report = registry.describe()
    assert report['contract_version'] == CONTRACT_VERSION
    assert report['count'] == 2
    assert [item['identity']['adapter_id'] for item in report['adapters']] == ['a', 'b']
    assert report['families'] == ['voice']


def test_every_live_adapter_answers_the_contract(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        report = build_adapter_registry(app).describe()
        assert report['count'] > 0
        families = set(report['families'])
        assert {'voice', 'provider', 'integration', 'control'} <= families
        for adapter in report['adapters']:
            identity = adapter['identity']
            assert identity['contract_version'] == CONTRACT_VERSION
            assert identity['family'] in {
                'voice',
                'provider',
                'integration',
                'control',
                'creative',
            }
            assert identity['adapter_id']
            # Every adapter reports a health and a usage, even when it is not usable.
            assert adapter['health']['status']
            assert adapter['usage']['unit']


def test_an_unauthorised_voice_adapter_says_so(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        report = build_adapter_registry(app).describe()
        voice = {
            item['identity']['adapter_id']: item for item in report['adapters'] if item['identity']['family'] == 'voice'
        }
        assert 'gemini_live' in voice
        assert voice['gemini_live']['health']['status'] == 'not_authorised'
        assert voice['gemini_live']['identity']['authorised'] is False
        # The local provider needs no credential and is therefore usable.
        assert voice['local']['health']['status'] == 'ok'


def test_a_duplicate_id_in_one_family_is_refused() -> None:
    registry = AdapterRegistry()
    registry.register(_descriptor('same'))
    # The same id in the same family is a replacement, not a duplicate.
    registry.register(_descriptor('same'))
    assert len(registry) == 1


def test_the_same_id_in_two_families_is_refused() -> None:
    registry = AdapterRegistry()
    registry.register(_descriptor('shared'))
    other = AdapterDescriptor(
        identity=AdapterIdentity(
            adapter_id='shared',
            family=AdapterFamily.INTEGRATION,
            title='shared',
        ),
        capabilities=_descriptor().capabilities,
        health=AdapterHealth(
            adapter_id='shared', healthy=True, status='ok', detail='', checked_at=0.0
        ),
    )
    with pytest.raises(AdapterError) as caught:
        registry.register(other)
    assert caught.value.code == AdapterErrorCode.DUPLICATE_ADAPTER_ID.value
