"""The fallback plan reads the owner's own configuration, and nothing else.

The fallback is only useful if it shows the owner what this installation can actually
use. These tests state the rule: the plan is built from the owner's local settings, a
credential is only ever seen as present, an unseen quota stays unknown, and a provider
that is not configured cannot be approved.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jarvis.core.errors import Refused
from jarvis.dot.fallback import approve_alternative, build_plan
from jarvis.dot.models import QuotaState
from jarvis.dot.status import CHARGEABLE_PROVIDERS, VOICE_PROVIDERS, local_status, voice_endpoint


def _write_settings(root: Path, provider_id: str, *, authorised: bool, cap: float) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / 'providers.json').write_text(
        json.dumps({provider_id: {'authorised': authorised, 'cap': cap}}),
        encoding='utf-8',
    )


def _write_credential(root: Path, provider_id: str, value: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / 'credentials.json').write_text(
        json.dumps({f'voice:{provider_id}': {'credential': value}}),
        encoding='utf-8',
    )


def test_the_plan_follows_the_owners_own_settings(tmp_path: Path) -> None:
    _write_settings(tmp_path, 'gemini_live', authorised=True, cap=5.0)
    _write_credential(tmp_path, 'gemini_live', 'secret-value')

    status = local_status(tmp_path)('gemini_live')

    assert status['configured'] is True
    assert status['available'] == bool(voice_endpoint('gemini_live'))
    assert status['healthy'] is True
    assert 'secret-value' not in json.dumps(dict(status))


def test_a_provider_the_owner_did_not_enable_is_not_configured(tmp_path: Path) -> None:
    _write_settings(tmp_path, 'gemini_live', authorised=False, cap=5.0)
    _write_credential(tmp_path, 'gemini_live', 'secret-value')

    status = local_status(tmp_path)('gemini_live')

    assert status['configured'] is False
    assert status['healthy'] is False
    assert 'the owner has not enabled this provider' in str(status['detail'])


def test_a_provider_without_a_credential_is_not_configured(tmp_path: Path) -> None:
    _write_settings(tmp_path, 'gemini_live', authorised=True, cap=5.0)

    status = local_status(tmp_path)('gemini_live')

    assert status['configured'] is False
    assert 'no credential is stored' in str(status['detail'])


def test_a_zero_spending_cap_is_reported_and_blocks_the_local_readiness(tmp_path: Path) -> None:
    _write_settings(tmp_path, 'gemini_live', authorised=True, cap=0.0)
    _write_credential(tmp_path, 'gemini_live', 'secret-value')

    status = local_status(tmp_path)('gemini_live')

    assert status['configured'] is True
    assert status['healthy'] is False
    assert 'the spending cap is zero' in str(status['detail'])


def test_an_unseen_quota_stays_unknown(tmp_path: Path) -> None:
    _write_settings(tmp_path, 'gemini_live', authorised=True, cap=5.0)
    _write_credential(tmp_path, 'gemini_live', 'secret-value')

    assert local_status(tmp_path)('gemini_live')['quota'] == 'unknown'


def test_the_built_in_local_planner_is_always_available(tmp_path: Path) -> None:
    status = local_status(tmp_path)('mock')

    assert status['configured'] is True
    assert status['available'] is True
    assert status['healthy'] is True
    assert status['quota'] == 'not_applicable'


def test_an_unknown_provider_is_not_configured(tmp_path: Path) -> None:
    status = local_status(tmp_path)('something-else')

    assert status['configured'] is False
    assert status['healthy'] is False


def test_the_chargeable_set_matches_the_voice_settings() -> None:
    from jarvis.voice.settings import CAN_INCUR_CHARGES

    assert frozenset(CAN_INCUR_CHARGES) & frozenset(VOICE_PROVIDERS) == CHARGEABLE_PROVIDERS


def test_a_configured_alternative_can_be_approved(tmp_path: Path) -> None:
    _write_settings(tmp_path, 'gemini_live', authorised=True, cap=5.0)
    _write_credential(tmp_path, 'gemini_live', 'secret-value')

    plan = build_plan(
        reason='the clarification was not answered',
        current_provider_id='mock',
        status_lookup=local_status(tmp_path),
    )
    gemini = next(item for item in plan.alternatives if item.provider_id == 'gemini_live')
    assert gemini.usable_now is True
    assert gemini.quota is QuotaState.UNKNOWN

    approval = approve_alternative(
        plan,
        'gemini_live',
        owner_approved=True,
        approval_hash=plan.preview_sha256,
    )
    assert approval.provider_id == 'gemini_live'
    assert approval.destination == voice_endpoint('gemini_live')
    assert approval.applied is False


def test_an_unconfigured_alternative_cannot_be_approved(tmp_path: Path) -> None:
    _write_settings(tmp_path, 'gemini_live', authorised=False, cap=5.0)

    plan = build_plan(
        reason='the clarification was not answered',
        current_provider_id='mock',
        status_lookup=local_status(tmp_path),
    )
    with pytest.raises(Refused) as caught:
        approve_alternative(
            plan,
            'gemini_live',
            owner_approved=True,
            approval_hash=plan.preview_sha256,
        )
    assert caught.value.code == 'fallback_not_usable'


def test_a_paid_alternative_is_approved_only_with_its_own_permission() -> None:
    def status(provider_id: str) -> dict[str, object]:
        if provider_id == 'openai':
            return {'configured': True, 'available': True, 'healthy': True, 'detail': 'installed'}
        return {}

    plan = build_plan(reason='no answer', current_provider_id='mock', status_lookup=status)
    openai = next(item for item in plan.alternatives if item.provider_id == 'openai')
    assert openai.paid is True
    assert openai.paid_permission_required is True

    with pytest.raises(Refused) as caught:
        approve_alternative(plan, 'openai', owner_approved=True, approval_hash=plan.preview_sha256)
    assert caught.value.code == 'fallback_paid_permission_required'

    approval = approve_alternative(
        plan,
        'openai',
        owner_approved=True,
        approval_hash=plan.preview_sha256,
        paid_permission=True,
    )
    assert approval.provider_id == 'openai'
    assert approval.paid is True
    assert approval.applied is False
    assert approval.requires_restart is True


def test_a_reported_limit_stops_the_run_and_nothing_is_retried(tmp_path: Path) -> None:
    plan = build_plan(
        reason='the provider reported a limit',
        current_provider_id='gemini_live',
        limit_reported=True,
        status_lookup=local_status(tmp_path),
    )
    assert plan.stopped is True
    assert plan.limit_reported is True
    assert plan.quota_unknown is True
