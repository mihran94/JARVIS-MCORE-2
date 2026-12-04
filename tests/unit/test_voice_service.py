"""The voice service is the object the app, the API and the HUD talk to."""

from __future__ import annotations

import pytest

from jarvis.core.errors import BudgetExceeded, Refused
from jarvis.voice.devices import AudioDeviceManager, FixtureAudioBackend
from jarvis.voice.models import AudioDevice, AudioDeviceKind
from jarvis.voice.service import VoiceService


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def service():
    devices = FixtureAudioBackend(
        (
            AudioDevice(device_id='mic_1', name='Built-in microphone', kind=AudioDeviceKind.INPUT),
        )
    )
    return VoiceService.create(
        clock=Clock(),
        devices=AudioDeviceManager(devices, preferred_input='mic_1'),
        session_id='ses_1',
    )


def test_the_service_registers_every_provider(service):
    assert set(service.provider_ids()) == {'gemini_live', 'openai', 'minimax', 'groq', 'local'}


def test_the_service_opens_a_session_with_the_local_provider(service):
    session = service.open_session(provider_id='local')
    assert session is not None


def test_the_service_refuses_a_remote_provider_without_a_credential(service):
    with pytest.raises(Refused):
        service.open_session(provider_id='gemini_live')


def test_the_service_refuses_a_session_that_would_break_the_ceiling(service):
    service.cost_guard.set_policy(
        service.cost_guard.policy('local').model_copy(update={'max_cost': 0.0})
    )
    with pytest.raises(BudgetExceeded):
        service.open_session(provider_id='local', estimated_cost=0.5)


def test_the_service_records_the_selection(service):
    service.open_session(provider_id='local')
    assert len(service.selector.history()) == 1
    assert service.selector.history()[0].provider_id == 'local'


def test_the_service_plans_a_transcript_without_executing_it(service):
    request = service.plan('hey jarvis check my pc status')
    assert request.goal == 'check my pc status'
    assert request.source == 'voice'


def test_the_service_detects_the_language(service):
    assert service.detect('bonjour, cree un rapport').language == 'fr'


def test_the_service_assembles_a_context(service):
    from jarvis.voice.models import ContextEntry

    context = service.context([ContextEntry(role='user', text='hello', at=0.0)], max_chars=100)
    assert context.entries[0].text == 'hello'


def test_the_service_reports_its_capabilities(service):
    report = service.capability_report()
    assert report['package'] == 'jarvis.voice'
    assert report['capabilities']['streaming']['status'] == 'available'


def test_the_service_summarises_its_state(service):
    records = service.records()
    assert records['conversation']['session_id'] == 'ses_1'
    assert records['selections'] == 0
    assert 'usage' in records
