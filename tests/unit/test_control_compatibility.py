"""Unit tests for the honest application compatibility matrix (CTRL-01).

An application is only 'supported' when an adapter was really exercised against it.
These tests prove that rule, and that every status carries the evidence behind it.
"""

from __future__ import annotations

from jarvis.control.compatibility import capability_matrix, capability_report
from jarvis.control.exercises import (
    EVIDENCE_ISOLATED_BROWSER,
    EVIDENCE_LIVE_APPLICATION,
    EVIDENCE_SIMULATED,
    ExerciseLedger,
)
from jarvis.control.inventory import classify_detailed


def _row(rows, app_id):
    for row in rows:
        if row['app_id'] == app_id:
            return row
    raise AssertionError(f'no row for {app_id!r}')


def test_every_row_carries_the_evidence_behind_its_status():
    for row in capability_matrix():
        assert row['capability_status'] in {'supported', 'limited', 'blocked', 'not_tested'}
        assert row['evidence'] is not None, row
        assert row['evidence']['kind']
        assert row['evidence']['source']
        assert row['evidence']['detail']


def test_an_application_is_not_supported_before_it_was_exercised():
    # An empty ledger is the precondition this test is about: nothing was
    # exercised, so no row may claim the application works. The ledger is named
    # explicitly, so the test does not depend on what ran before it.
    row = _row(capability_matrix(ledger=ExerciseLedger()), 'chrome')
    assert row['capability_status'] == 'not_tested'
    assert row['evidence']['kind'] == 'not_exercised'


def test_a_simulated_exercise_does_not_make_an_application_supported():
    ledger = ExerciseLedger()
    ledger.record(
        app_id='chrome',
        adapter_id='simulator',
        kind=EVIDENCE_SIMULATED,
        action='type_text',
    )
    status, note, evidence = classify_detailed(
        'chrome', 'Google Chrome', 'chrome.exe', ledger=ledger
    )
    assert status == 'not_tested'
    assert evidence.kind == EVIDENCE_SIMULATED
    assert 'not claimed as working' in note


def test_an_isolated_browser_exercise_does_not_make_an_application_supported():
    ledger = ExerciseLedger()
    ledger.record(
        app_id='chrome',
        adapter_id='browser',
        kind=EVIDENCE_ISOLATED_BROWSER,
        action='browser_click',
    )
    status, _note, evidence = classify_detailed(
        'chrome', 'Google Chrome', 'chrome.exe', ledger=ledger
    )
    assert status == 'not_tested'
    assert evidence.kind == EVIDENCE_ISOLATED_BROWSER


def test_a_live_exercise_makes_an_application_supported_with_its_evidence():
    ledger = ExerciseLedger()
    ledger.record(
        app_id='chrome',
        adapter_id='windows',
        kind=EVIDENCE_LIVE_APPLICATION,
        action='type_text',
        detail='an owner-observed run against the installed browser',
    )
    status, _note, evidence = classify_detailed(
        'chrome', 'Google Chrome', 'chrome.exe', ledger=ledger
    )
    assert status == 'supported'
    assert evidence.kind == EVIDENCE_LIVE_APPLICATION
    assert evidence.adapter_id == 'windows'
    assert evidence.exercised_at is not None


def test_a_restricted_application_stays_restricted_even_when_exercised():
    ledger = ExerciseLedger()
    ledger.record(
        app_id='explorer',
        adapter_id='windows',
        kind=EVIDENCE_LIVE_APPLICATION,
        action='type_text',
    )
    status, _note, evidence = classify_detailed(
        'explorer', 'File Explorer', 'explorer.exe', ledger=ledger
    )
    assert status == 'limited'
    assert evidence.kind == 'adapter_restricted'


def test_a_limited_application_is_limited_by_its_adapter_not_by_the_run():
    status, _note, evidence = classify_detailed('word', 'Microsoft Word', 'winword.exe')
    assert status == 'limited'
    assert evidence.kind == 'adapter_restricted'


def test_the_ledger_is_persisted_and_reloaded(tmp_path):
    path = tmp_path / 'exercises.json'
    first = ExerciseLedger(path)
    first.record(
        app_id='chrome',
        adapter_id='windows',
        kind=EVIDENCE_LIVE_APPLICATION,
        action='type_text',
    )
    second = ExerciseLedger(path)
    assert second.proven_app_ids() == {'chrome'}
    assert second.latest('chrome').adapter_id == 'windows'


def test_the_ledger_ignores_a_corrupt_file(tmp_path):
    path = tmp_path / 'exercises.json'
    path.write_text('not json at all', encoding='utf-8')
    ledger = ExerciseLedger(path)
    assert ledger.proven_app_ids() == frozenset()


def test_a_successful_control_action_records_the_exercise(app):
    """A live adapter that performed an action is evidence for that application."""
    window = app.control.adapter('simulator').add_window(app_id='chrome', title='Chrome')
    from jarvis.control.models import ControlAction, ControlActionKind, ControlTarget

    target = ControlTarget(
        target_id=window.target_id,
        app_id='chrome',
        kind='window',
        pid=window.pid,
        hwnd=window.hwnd,
        geometry=window.geometry,
        dpi_scale=1.0,
        foreground=True,
    )
    app.control.sessions.start(
        allowed_apps=('chrome',),
        allowed_categories=('text',),
        ttl_seconds=60,
    )
    action = ControlAction(kind=ControlActionKind.TYPE_TEXT, target=target, text='hello')
    outcome = app.control.execute(action)
    assert outcome.ok is True

    record = app.control.exercises.latest('chrome')
    assert record is not None
    assert record.kind == EVIDENCE_SIMULATED
    assert record.adapter_id == 'simulator'
    # A simulated exercise never makes the application 'supported'.
    row = _row(capability_matrix(ledger=app.control.exercises), 'chrome')
    assert row['capability_status'] == 'not_tested'


def test_the_capability_report_is_honest_about_what_is_disabled(app):
    report = capability_report(app.control)
    assert report['command_broker']['available'] is False
    assert report['command_broker']['scope_app_id'] == 'jarvis.machine'
    assert report['command_broker']['runner'] == 'subprocess'
    assert report['downloads']['available'] is False
    assert report['downloads']['transport'] == 'disabled'
    assert report['controller_on'] is False
    assert report['applications']
    assert report['application_counts']
    assert {row['engine'] for row in report['browsers']['engines']} == {
        'chromium',
        'chrome',
        'msedge',
        'firefox',
    }


def test_the_capability_report_lists_the_allow_listed_commands(app):
    report = capability_report(app.control)
    programs = {item['program'] for item in report['command_broker']['commands']}
    assert 'ipconfig' in programs
    assert 'powershell' not in programs



def test_the_register_names_the_app_and_adapter_version_the_actions_and_the_limits():
    """COMP-01: a register row states what was really exercised and what it may not do."""
    for row in capability_matrix():
        assert 'app_version' in row
        assert 'adapter_version' in row
        assert 'tested_actions' in row
        assert 'last_exercised_at' in row
        assert 'limits' in row
        assert isinstance(row['tested_actions'], list)
        assert row['limits']


def test_an_exercised_application_names_the_action_the_adapter_version_and_the_date():
    """The evidence is specific: which action, which adapter version, on what day."""
    ledger = ExerciseLedger()
    ledger.record(
        app_id='notepad',
        adapter_id='simulator',
        adapter_version='1.0.0',
        kind=EVIDENCE_SIMULATED,
        action='type_text',
        detail='a simulated run',
    )
    ledger.record(
        app_id='notepad',
        adapter_id='simulator',
        adapter_version='1.0.0',
        kind=EVIDENCE_SIMULATED,
        action='observe',
        detail='a simulated run',
    )
    row = _row(capability_matrix(ledger=ledger), 'notepad')
    assert row['tested_actions'] == ['type_text', 'observe']
    assert row['adapter_version'] == '1.0.0'
    assert row['last_exercised_at'] is not None
    # A simulated exercise proves the plumbing, never the application: the run is
    # recorded, but the capability status is not upgraded by it. The evidence names
    # the kind of exercise, or says the application was never exercised at all;
    # which one depends on whether this platform knows the application.
    assert row['capability_status'] == 'not_tested'
    assert row['evidence']['kind'] != 'live_exercise'


def test_an_application_that_was_never_exercised_names_nothing_it_did_not_do():
    ledger = ExerciseLedger()
    row = _row(capability_matrix(ledger=ledger), 'chrome')
    assert row['tested_actions'] == []
    assert row['adapter_version'] is None
    assert row['last_exercised_at'] is None
