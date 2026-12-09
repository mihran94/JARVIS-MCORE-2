"""The voice console: the door that reaches the voice agent.

Three rules are proved here. The wake gate holds, so a turn without the wake
signal plans nothing and runs nothing. The task goes through the ordinary path,
so the policy gateway and the audit log still apply. And nothing is ever reported
as live that was not: the transcript is typed, the speaker is a fixture and no
audio is written.
"""

from __future__ import annotations

import json

import pytest

from jarvis.core.errors import ValidationFailed
from jarvis.voice.agent import SessionSpeaker
from jarvis.voice_console import (
    _transcript_chunks,
    build_agent,
    detect_wake,
    outcome_for,
    turn_report,
    voice_doctor,
    voice_turn,
)
from support import REPORT_GOAL


def test_a_turn_without_the_wake_phrase_plans_nothing(app):
    report = voice_turn(app, 'list the windows on this machine')
    assert report['status'] == 'ignored'
    assert report['wake_triggered'] is False
    assert report['task_id'] is None
    assert report['goal'] == ''
    assert report['answer'] == ''
    assert report['spoken_chunks'] == 0
    assert app.orchestrator.status()['counts']['tasks'] == 0


def test_a_turn_with_the_wake_phrase_runs_the_task(app):
    report = voice_turn(app, 'Hey Jarvis, list the windows on this machine')
    assert report['status'] == 'answered'
    assert report['wake_triggered'] is True
    assert report['task_id']
    assert report['task_status'] == 'SUCCEEDED'
    assert 'finished' in report['answer']


def test_the_wake_override_is_the_owners(app):
    assert detect_wake('do the thing', 'always') is True
    assert detect_wake('Hey Jarvis, do the thing', 'never') is False
    with pytest.raises(ValidationFailed):
        detect_wake('anything', 'maybe')


def test_the_tamil_wake_phrase_is_detected(app):
    # A Tamil word ends in a combining vowel sign, so a word boundary never matches
    # inside one. The phrase is matched as a whole, never with a word boundary.
    assert detect_wake('ஹே ஜார்விஸ், list the windows on this machine') is True


def test_a_turn_never_claims_audio(app):
    report = voice_turn(app, 'Hey Jarvis, list the windows on this machine')
    assert report['speaker'] == 'fixture'
    assert report['audio_written'] is False
    assert report['transcript_source'] == 'typed'


def test_a_live_session_without_chunks_does_not_claim_playback(app):
    """An open live session is not evidence that the owner heard audio."""
    speaker = SessionSpeaker()
    agent = build_agent(app, speaker=speaker, locale='en')
    turn = agent.handle(
        _transcript_chunks('Hey Jarvis, list the windows on this machine'),
        wake_triggered=True,
    )
    report = turn_report(turn, None, wake_mode='auto', transcript_source='typed', speaker=speaker)
    assert report['speaker'] == 'not_played'
    assert report['spoken_chunks'] == 0


def test_the_emergency_stop_refuses_the_turn(app):
    app.orchestrator.emergency_stop(actor='owner')
    with pytest.raises(Exception) as caught:
        voice_turn(app, 'Hey Jarvis, list the windows on this machine')
    assert 'stop' in str(caught.value).lower()


def test_an_empty_turn_is_refused(app):
    with pytest.raises(ValidationFailed):
        voice_turn(app, '   ')


def test_the_doctor_never_claims_a_live_session(app):
    report = voice_doctor(app)
    assert report['live_sessions'] == 0
    assert report['devices']['device_count'] == 0
    assert report['wake']['acoustic_detector'] == 'not_configured'
    for row in report['transports'].values():
        assert row['live_sessions'] == 0
        assert row['state'] in ('no_transport', 'not_authorised', 'transport_ready')


def test_the_doctor_never_carries_a_credential(app):
    app.provider_settings.store_credential('gemini_live', 'super-secret-credential-value')
    report = voice_doctor(app)
    assert 'super-secret-credential-value' not in json.dumps(report)
    row = next(item for item in report['providers'] if item['provider_id'] == 'gemini_live')
    assert row['credential'] == 'present'


def test_the_doctor_reports_the_owner_switch_and_the_cap(app):
    app.provider_settings.set_authorised('gemini_live', True)
    app.provider_settings.set_cap('gemini_live', 1.5)
    report = voice_doctor(app)
    row = next(item for item in report['providers'] if item['provider_id'] == 'gemini_live')
    assert row['owner_enabled'] is True
    assert row['spending_cap'] == 1.5

def test_a_voice_turn_that_needs_an_approval_waits_for_the_owner(app):
    """The safety case: a voice turn never runs an action the owner has not approved."""
    report = voice_turn(app, 'Hey Jarvis, ' + REPORT_GOAL)
    assert report['outcome'] == 'awaiting_approval'
    assert report['task_status'] == 'WAITING_APPROVAL'
    assert 'approval' in report['answer'].lower()
    pending = [action for action in report['actions'] if action['status'] == 'proposed']
    assert pending, 'the turn must report the action that waits'
    assert pending[0]['action_hash'], 'the owner approves an exact hash, so the hash must be there'
    # Nothing ran. The task waits, so no action was dispatched at all.
    assert not [action for action in report['actions'] if action['status'] == 'succeeded']


def test_a_successful_turn_reports_the_succeeded_outcome(app):
    report = voice_turn(app, 'Hey Jarvis, list the windows on this machine')
    assert report['outcome'] == 'succeeded'
    assert report['task_status'] == 'SUCCEEDED'


def test_an_ignored_turn_reports_the_ignored_outcome(app):
    report = voice_turn(app, 'list the windows on this machine')
    assert report['outcome'] == 'ignored'
    assert report['task_status'] is None


def test_the_outcome_follows_the_task_not_the_turn():
    assert outcome_for('answered', 'SUCCEEDED') == 'succeeded'
    assert outcome_for('answered', 'WAITING_APPROVAL') == 'awaiting_approval'
    assert outcome_for('answered', 'NEEDS_RECONCILIATION') == 'uncertain'
    assert outcome_for('answered', 'BLOCKED') == 'blocked'
    assert outcome_for('answered', 'FAILED') == 'blocked'
    assert outcome_for('ignored', None) == 'ignored'
    assert outcome_for('refused', None) == 'refused'
