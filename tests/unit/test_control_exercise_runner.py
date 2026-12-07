"""The exercise runner and the workflow it records (COMP-01).

The runner drives the declared workflows against the simulator, so the register
carries real rows. The rules it keeps are the ones that matter: a declared
workflow whose tool is not a desktop action is reported as not exercised, a
simulated run never proves an application, and the ledger keeps the workflow
beside the action so a row says which operation was really covered.
"""

from __future__ import annotations

from jarvis.control.applications import APPLICATION_ADAPTERS
from jarvis.control.compatibility import capability_matrix
from jarvis.control.exercise_runner import (
    ACTION_BY_TOOL,
    EXERCISE_ORIGIN,
    exercise_declared_workflows,
)
from jarvis.control.exercises import EVIDENCE_SIMULATED, ExerciseLedger
from jarvis.control.tools import CONTROL_SERVICE_TOOL_CLASSES


def test_every_declared_workflow_names_a_tool_the_engine_has():
    """A workflow that names a tool that does not exist could never be run."""
    from jarvis.control.runtime import ControlRuntime
    from jarvis.control.tools import build_control_tools

    known = {tool.spec.tool_id for tool in build_control_tools(ControlRuntime())}
    for adapter in APPLICATION_ADAPTERS.values():
        for workflow in adapter.workflows:
            assert workflow.tool_id in known, workflow.tool_id


def test_every_declared_workflow_is_either_a_desktop_action_or_a_service_tool():
    """Nothing is left unaccounted for, so no workflow is quietly skipped."""
    service_tools = {cls.spec.tool_id for cls in CONTROL_SERVICE_TOOL_CLASSES}
    for adapter in APPLICATION_ADAPTERS.values():
        for workflow in adapter.workflows:
            exercised = workflow.tool_id in ACTION_BY_TOOL
            service = workflow.tool_id in service_tools
            assert exercised or service, workflow.tool_id


def test_the_runner_only_uses_a_loopback_origin():
    """The exercise never leaves this machine."""
    assert EXERCISE_ORIGIN.startswith('http://127.0.0.1')


def test_the_ledger_remembers_the_workflow_beside_the_action(tmp_path):
    """The row says which reusable operation was covered."""
    ledger = ExerciseLedger(tmp_path / 'exercises.json')
    ledger.record(
        app_id='chrome',
        adapter_id='simulator',
        adapter_version='1.0.0',
        kind=EVIDENCE_SIMULATED,
        action='browser_navigate',
        workflow='open_url',
        detail='a simulated run',
    )
    assert ledger.workflows_for('chrome') == ['open_url']
    assert ledger.actions_for('chrome') == ['browser_navigate']
    assert ledger.latest('chrome').workflow == 'open_url'
    reloaded = ExerciseLedger(tmp_path / 'exercises.json')
    assert reloaded.workflows_for('chrome') == ['open_url']
    assert reloaded.latest('chrome').workflow == 'open_url'


def test_a_simulated_run_never_proves_an_application(app):
    """The whole point of the ledger: only a live run may say supported."""
    exercise_declared_workflows(app.control)
    assert app.control.exercises.proven_app_ids() == frozenset()
    rows = capability_matrix(ledger=app.control.exercises)
    assert rows
    assert not [row for row in rows if row['capability_status'] == 'supported']

