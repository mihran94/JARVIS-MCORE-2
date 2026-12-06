"""The application adapters must declare real, registered, honest workflows.

An adapter is a declaration of what an application can be asked to do. It is never a
script of screen coordinates, every workflow names a control tool that exists, and no
adapter may claim more than the evidence ledger supports.
"""

from __future__ import annotations

from jarvis.control.applications import (
    APPLICATION_ADAPTERS,
    CAPABILITY_NOT_TESTED,
    adapter_for,
    adapter_report,
    workflow_for,
)
from jarvis.control.tools import (
    CONTROL_SERVICE_TOOL_CLASSES,
    CONTROL_TOOL_CLASSES,
)


def _registered_tool_ids() -> set[str]:
    ids = set()
    for tool_class in (*CONTROL_TOOL_CLASSES, *CONTROL_SERVICE_TOOL_CLASSES):
        ids.add(tool_class.spec.tool_id)
    return ids


def test_the_declared_applications_are_the_ones_the_specification_names():
    for app_id in (
        'explorer',
        'cmd',
        'chrome',
        'edge',
        'firefox',
        'word',
        'excel',
        'outlook',
        'vscode',
        'capcut',
        'photoshop',
        'aftereffects',
        'davinci',
        'notepad',
    ):
        assert app_id in APPLICATION_ADAPTERS, f'{app_id} has no adapter'


def test_every_workflow_names_a_control_tool_that_exists():
    registered = _registered_tool_ids()
    for adapter in APPLICATION_ADAPTERS.values():
        assert adapter.workflows, f'{adapter.app_id} declares no workflow'
        for workflow in adapter.workflows:
            assert workflow.tool_id in registered, (
                f'{adapter.app_id}.{workflow.name} names an unknown tool {workflow.tool_id}'
            )
            assert workflow.summary


def test_no_adapter_claims_more_than_the_evidence_supports():
    """Nothing has been exercised on the owner desktop, so nothing may claim support."""
    for adapter in APPLICATION_ADAPTERS.values():
        assert adapter.capability_status == CAPABILITY_NOT_TESTED, adapter.app_id
        assert adapter.evidence == ''


def test_the_consequential_workflows_are_marked_as_needing_an_approval():
    by_name = {
        (app_id, workflow.name): workflow
        for app_id, adapter in APPLICATION_ADAPTERS.items()
        for workflow in adapter.workflows
    }
    for key in (
        ('cmd', 'run_allowlisted_command'),
        ('chrome', 'submit_once'),
        ('outlook', 'draft_message'),
        ('photoshop', 'export'),
        ('notepad', 'write_and_save'),
    ):
        assert by_name[key].needs_approval is True, key
    # A read-only workflow does not need one.
    assert by_name[('chrome', 'read_page')].needs_approval is False


def test_the_registry_is_reachable_and_reports_itself():
    adapter = adapter_for('vscode')
    assert adapter is not None
    assert adapter.name == 'Visual Studio Code'
    assert adapter.workflow('open_folder') is not None
    assert adapter.workflow('nothing like this') is None
    assert adapter_for('an application that does not exist') is None
    assert workflow_for('vscode', 'save_file') is not None
    assert workflow_for('vscode', 'nothing') is None

    report = adapter_report()
    assert len(report) == len(APPLICATION_ADAPTERS)
    for row in report:
        assert row['workflows']
        assert row['capability_status'] == CAPABILITY_NOT_TESTED
