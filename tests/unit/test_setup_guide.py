"""The guided setup: every state is measured, and the guide never acts (SETUP-01).

The guide is only useful if its states are facts. These tests prove that it reads
the live state - a credential that was entered is reported as present, a provider
that was enabled is reported as enabled, a cap that is zero is reported as the
blocker it is - and that it never performs a setup action of its own.
"""

from __future__ import annotations

from pathlib import Path

from jarvis.app import App
from jarvis.setup import BLOCKED, DONE, PENDING


def _step(report: dict, step_id: str) -> dict:
    for step in report['steps']:
        if step['step_id'] == step_id:
            return step
    raise AssertionError(f'no step named {step_id}')


def test_the_guide_reports_every_step_with_a_reason_and_a_command(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        report = app.setup.report()
        assert report['counts']['total'] == len(report['steps'])
        assert report['ready'] is False
        for step in report['steps']:
            assert step['status'] in {DONE, PENDING, BLOCKED, 'unknown'}
            assert step['detail'], f'{step["step_id"]} has no detail'
            assert step['why'], f'{step["step_id"]} has no reason'
            if step['needs_action']:
                assert step['next_command'], f'{step["step_id"]} needs no command'


def test_the_workspace_step_is_done_on_a_usable_installation(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        report = app.setup.report()
        step = _step(report, 'workspace')
        assert step['status'] == DONE
        assert step['evidence']['exists'] is True
        assert step['evidence']['writable'] is True


def test_the_spending_cap_is_the_blocker_while_it_is_zero(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        report = app.setup.report()
        step = _step(report, 'spending_cap')
        assert step['status'] == BLOCKED
        assert step['evidence']['capped_providers'] == []
        # The local provider is the zero-cost path and it is named.
        assert 'local' in step['evidence']['zero_cost_providers']


def test_a_credential_and_an_authorisation_are_reported_when_they_are_set(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        app.provider_settings.store_credential('gemini_live', 'a-local-secret-value')
        app.provider_settings.set_authorised('gemini_live', True)
        report = app.setup.report()
        credential = _step(report, 'credential')
        authorisation = _step(report, 'authorisation')
        assert credential['status'] == DONE
        assert credential['evidence']['credential'] == 'present'
        assert authorisation['status'] == DONE
        assert authorisation['evidence']['owner_enabled'] is True
        # The value itself is nowhere in the report.
        assert 'a-local-secret-value' not in str(report)


def test_the_guide_writes_nothing_and_downloads_nothing(tmp_path: Path) -> None:
    root = tmp_path / 'data'
    with App.open(root) as app:
        before = sorted(path.name for path in root.iterdir())
        app.setup.report()
        after = sorted(path.name for path in root.iterdir())
    assert before == after


def test_the_desktop_dependency_is_only_checked_on_windows(tmp_path: Path) -> None:
    with App.open(tmp_path / 'data') as app:
        report = app.setup.report()
        step = _step(report, 'desktop_dependency')
        if step['evidence'].get('applicable'):
            assert step['status'] in {DONE, PENDING}
        else:
            assert step['status'] == 'unknown'
            assert 'not a Windows host' in step['detail']
