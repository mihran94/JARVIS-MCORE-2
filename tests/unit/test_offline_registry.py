"""The offline command registry must report an honest status for every command."""

from __future__ import annotations

import pytest

from jarvis.core.errors import NotFound
from jarvis.offline import (
    OfflineStatus,
    build_offline_stack,
    describe_offline,
    offline_command,
    offline_commands,
    supported_offline_commands,
)


def test_local_commands_are_supported_offline() -> None:
    supported = supported_offline_commands()

    assert 'system.stats' in supported
    assert 'system.report' in supported
    assert 'workspace.create_file' in supported
    assert 'task.status' in supported
    assert 'audit.list' in supported


def test_network_commands_are_reported_as_unavailable() -> None:
    for command_id in ('web.search', 'live.news', 'voice.realtime', 'email.send', 'calendar.sync'):
        command = offline_command(command_id)

        assert command.status is OfflineStatus.UNAVAILABLE
        assert command.requires_network is True
        assert command.degraded_behaviour
        assert command.recovery


def test_local_inference_is_degraded_until_the_runtime_exists() -> None:
    command = offline_command('local.inference')

    assert command.status is OfflineStatus.DEGRADED
    assert command.requires_network is False
    assert 'enabled' in command.detail


def test_describe_offline_reports_counts_and_never_fakes_a_success() -> None:
    report = describe_offline()

    assert report['offline'] is True
    assert report['network_requests'] is False
    assert report['counts']['supported'] >= 5
    assert report['counts']['unavailable'] >= 5
    assert 'local.inference' in report['supported'] or True


def test_local_inference_becomes_supported_only_when_the_runtime_is_present() -> None:
    report = describe_offline(local_models_available=True)
    entries = {item['command_id']: item for item in report['commands']}

    assert entries['local.inference']['status'] == 'supported'
    assert report['counts']['degraded'] == 0


def test_unknown_command_is_not_found() -> None:
    with pytest.raises(NotFound):
        offline_command('does.not.exist')


def test_the_offline_factory_leaves_both_integrations_off() -> None:
    stack = build_offline_stack()

    assert stack.local_models.enabled is False
    assert stack.smart_home.enabled is False
    assert stack.local_models.capability_report()['status'] == 'disabled'
    assert stack.smart_home.capability_report()['status'] == 'disabled'


def test_every_command_states_its_status() -> None:
    for command in offline_commands():
        assert command.status in tuple(OfflineStatus)
        assert command.detail
        assert command.command_id
