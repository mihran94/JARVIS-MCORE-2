"""The exercise ledger is not empty any more (COMP-01).

The declared application workflows are run against the deterministic simulator and
every run is recorded in the ledger, so the compatibility register carries real
rows: the application, the adapter and its version, the actions and the
workflows that were exercised, the date, the kind of evidence and the limits.

The register still refuses to call any of them supported. A simulated run proves
the plumbing, never the application, and nothing here has been exercised on the
owner's machine.
"""

from __future__ import annotations

import json
from pathlib import Path

from jarvis.__main__ import main
from jarvis.control.applications import APPLICATION_ADAPTERS
from jarvis.control.compatibility import capability_matrix
from jarvis.control.exercise_runner import exercise_declared_workflows
from jarvis.control.exercises import EVIDENCE_SIMULATED


def _row(rows, app_id):
    for row in rows:
        if row['app_id'] == app_id:
            return row
    raise AssertionError(f'no row for {app_id!r}')


def test_every_declared_workflow_is_exercised_against_the_simulator(app):
    """The declared workflows run, and every run is recorded."""
    exercises = exercise_declared_workflows(app.control)
    assert exercises
    exercised = [item for item in exercises if item.exercised]
    assert exercised, 'the declared workflows were really exercised'

    # Every declared application is represented, except the two whose tool is a
    # service tool: those are not desktop actions and are reported as such.
    covered = {item.app_id for item in exercised}
    assert covered == set(APPLICATION_ADAPTERS) - {'cmd', 'notepad'}
    for item in exercises:
        if item.exercised:
            assert item.action
            assert item.detail

    # The ledger holds a row per exercised application, with the adapter, its
    # version, the action, the workflow and the date.
    for app_id in covered:
        record = app.control.exercises.latest(app_id)
        assert record is not None, app_id
        assert record.kind == EVIDENCE_SIMULATED
        assert record.adapter_id == 'simulator'
        assert record.adapter_version == '1.0.0'
        assert record.action
        assert record.workflow
        assert record.exercised_at > 0


def test_a_workflow_that_is_not_a_desktop_action_is_not_claimed(app):
    """A service tool has its own verified flow, so this run does not claim it."""
    exercises = exercise_declared_workflows(app.control)
    skipped = [item for item in exercises if not item.exercised]
    assert {item.app_id for item in skipped} == {'cmd', 'notepad'}
    for item in skipped:
        assert 'not a desktop action' in item.detail
        assert item.action == ''
    assert app.control.exercises.latest('cmd') is None


def test_the_register_carries_a_real_row_for_every_exercised_application(app):
    """The row names the app, the adapter and its version, the actions, the
    workflows, the date, the kind of evidence and the limits."""
    exercise_declared_workflows(app.control)
    rows = capability_matrix(ledger=app.control.exercises)
    for adapter in APPLICATION_ADAPTERS.values():
        row = _row(rows, adapter.app_id)
        assert row['app_id'] == adapter.app_id
        assert row['name']
        assert row['limits'], 'the row names what the application may not be used for'
        if adapter.app_id in {'cmd', 'notepad'}:
            assert row['tested_actions'] == []
            continue
        assert row['tested_actions'], row
        assert row['tested_workflows'], row
        assert row['adapter_version'] == '1.0.0'
        assert row['last_exercised_at'] is not None
        if row['capability_status'] == 'limited':
            # A deliberately restricted adapter stays restricted whatever was
            # exercised against it.
            assert row['evidence']['kind'] == 'adapter_restricted'
        else:
            assert row['evidence']['kind'] == EVIDENCE_SIMULATED
            assert row['evidence']['source'] == 'exercise_ledger'


def test_no_application_is_reported_as_supported_after_a_full_run(app):
    """A simulated run proves the plumbing, never the application."""
    exercise_declared_workflows(app.control)
    rows = capability_matrix(ledger=app.control.exercises)
    assert rows
    for row in rows:
        assert row['capability_status'] != 'supported', row
        assert row['capability_status'] in {'supported', 'limited', 'blocked', 'not_tested'}
    # Only a live exercise may prove an application, and none was recorded.
    assert app.control.exercises.proven_app_ids() == frozenset()


def test_the_ledger_keeps_its_rows_across_a_restart(app):
    """The ledger is the memory of what was exercised, so it is persisted."""
    exercise_declared_workflows(app.control)
    path = app.control.exercises.path
    assert path is not None and path.exists()
    payload = json.loads(path.read_text(encoding='utf-8'))
    assert payload['records'], 'the ledger file holds the recorded exercises'
    assert payload['workflows'], 'and the workflows they covered'


def test_the_owner_can_run_the_exercise_from_the_command_line(capsys, tmp_path: Path):
    """The command the owner runs, and what it says about the result."""
    code = main(['--root', str(tmp_path / 'd'), 'control-exercise', '--app', 'chrome'])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    report = json.loads(captured.out)
    assert report['exercises'], 'the run is reported'
    assert report['applications'], 'and so is the register it produced'
    for row in report["applications"]:
        assert row['capability_status'] != 'supported'
        assert row['evidence']['kind'] == EVIDENCE_SIMULATED
    assert 'never the application' in report['note']

