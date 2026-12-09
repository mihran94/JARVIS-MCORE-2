"""Typed wake phrases do not imply microphone or speaker activity."""

import pytest

from jarvis.api.auth import CSRF_HEADER
from jarvis.voice_console import detect_wake


@pytest.mark.parametrize('text', [
    'HEY JARVIS, show the system status',
    'Hi\tJARVIS! Check the system status',
    'ஹே ஜார்விஸ், check the system status',
    'they jarvis; hi jarvis.',
])
def test_complete_wake_phrases_are_detected(text):
    assert detect_wake(text) is True


@pytest.mark.parametrize('text', [
    'they jarvis',
    'sushi jarvis',
    'hey jarvises',
    'hi jarvis2',
    'hi jarvis_status',
    'hi jarvis\u0301',
    'ஹே ஜார்விஸ்கூட',
])
def test_parts_of_other_tokens_do_not_wake(text):
    assert detect_wake(text) is False


def test_hud_typed_voice_endpoint_uses_the_wake_gate(api_client):
    client, csrf = api_client
    headers = {CSRF_HEADER: csrf}
    ignored = client.post(
        '/api/voice/turn', json={'text': 'They jarvis, list the windows on this machine'}, headers=headers,
    )
    accepted = client.post(
        '/api/voice/turn', json={'text': 'Hi Jarvis, list the windows on this machine'}, headers=headers,
    )

    assert ignored.status_code == 200
    assert ignored.json()['outcome'] == 'ignored'
    assert ignored.json()['task_id'] is None
    assert accepted.status_code == 200
    report = accepted.json()
    assert report['outcome'] == 'succeeded'
    assert report['task_id']
    assert report['transcript_source'] == 'typed'
    assert report['speaker'] == 'fixture'
    assert report['audio_written'] is False
