"""The optional smart-home integration is read-only and disabled by default."""

from __future__ import annotations

import pytest

from jarvis.core.errors import NotFound, Refused
from jarvis.offline import SmartHomeAdapter, SmartHomeDevice

DEVICES = (
    SmartHomeDevice(device_id='lamp-1', name='Desk lamp', kind='light', room='office', state={'on': True}),
    SmartHomeDevice(device_id='thermo-1', name='Hallway thermostat', kind='sensor', room='hall', state={'c': 19.5}),
)


def test_the_integration_is_disabled_by_default() -> None:
    adapter = SmartHomeAdapter(devices=DEVICES)

    report = adapter.capability_report()

    assert report['status'] == 'disabled'
    assert report['enabled'] is False
    assert report['read_only'] is True
    assert report['control_supported'] is False
    assert report['network_requests'] is False


def test_a_disabled_integration_refuses_to_list_devices() -> None:
    adapter = SmartHomeAdapter(devices=DEVICES)

    with pytest.raises(Refused) as info:
        adapter.list_devices()

    assert 'disabled' in info.value.message


def test_an_enabled_integration_reads_the_owner_snapshot() -> None:
    adapter = SmartHomeAdapter(enabled=True, devices=DEVICES)

    devices = adapter.list_devices()
    state = adapter.read_state('lamp-1')

    assert [device.device_id for device in devices] == ['lamp-1', 'thermo-1']
    assert state['device']['state'] == {'on': True}
    assert state['read_only'] is True


def test_an_unknown_device_is_not_found() -> None:
    adapter = SmartHomeAdapter(enabled=True, devices=DEVICES)

    with pytest.raises(NotFound):
        adapter.read_state('lamp-99')


def test_controlling_a_device_is_never_implemented() -> None:
    adapter = SmartHomeAdapter(enabled=True, devices=DEVICES)

    with pytest.raises(Refused) as info:
        adapter.set_state('lamp-1', on=False)

    assert 'read-only' in info.value.message
    assert 'no device command is ever sent' in info.value.message


def test_controlling_a_device_is_refused_even_when_disabled() -> None:
    adapter = SmartHomeAdapter(enabled=False, devices=DEVICES)

    with pytest.raises(Refused):
        adapter.set_state('lamp-1', on=True)
