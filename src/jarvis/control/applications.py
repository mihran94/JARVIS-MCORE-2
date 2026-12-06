"""Application adapters: what each reviewed application can be asked to do.

An adapter is a declaration, not a script of screen coordinates. It says which
application it covers, which reusable workflows it offers, what each workflow needs
and what the honest capability status is. A workflow names the existing control tool
it uses, so it is audited, approved and verified like everything else, and a
coordinate is never hardcoded.

Nothing here is exercised until an adapter is really run against the application, so
every row starts at not_tested. A row may only claim supported when the exercise
ledger holds a live exercise for that application, and the compatibility register
is the only place that says so.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: The capability states an adapter may report.
CAPABILITY_NOT_TESTED = 'not_tested'
CAPABILITY_SUPPORTED = 'supported'
CAPABILITY_LIMITED = 'limited'
CAPABILITY_BLOCKED = 'blocked'


@dataclass(frozen=True)
class Workflow:
    """One reusable workflow of an application.

    The workflow names the control tool it drives and the categories it needs, so
    the session scope can be checked before anything is attempted.
    """

    name: str
    summary: str
    tool_id: str
    requires: tuple[str, ...] = ()
    needs_target: bool = True
    needs_approval: bool = False


@dataclass(frozen=True)
class ApplicationAdapter:
    """What one reviewed application can be asked to do."""

    app_id: str
    name: str
    workflows: tuple[Workflow, ...]
    notes: str = ''
    capability_status: str = CAPABILITY_NOT_TESTED
    evidence: str = ''

    def workflow(self, name: str) -> Workflow | None:
        """One workflow by name, or None when this application does not offer it."""
        for workflow in self.workflows:
            if workflow.name == name:
                return workflow
        return None

    def as_dict(self) -> dict[str, Any]:
        return {
            'app_id': self.app_id,
            'name': self.name,
            'capability_status': self.capability_status,
            'notes': self.notes,
            'evidence': self.evidence,
            'workflows': [
                {
                    'name': workflow.name,
                    'summary': workflow.summary,
                    'tool_id': workflow.tool_id,
                    'requires': list(workflow.requires),
                    'needs_target': workflow.needs_target,
                    'needs_approval': workflow.needs_approval,
                }
                for workflow in self.workflows
            ],
        }


_BROWSER_WORKFLOWS = (
    Workflow(
        name='open_url',
        summary='Open an approved origin in a new tab',
        tool_id='control.browser_navigate',
        requires=('window',),
    ),
    Workflow(
        name='read_page',
        summary='Read the visible text of the page',
        tool_id='control.browser_read',
        requires=('window',),
    ),
    Workflow(
        name='submit_once',
        summary='Submit one form, after an exact approval',
        tool_id='control.browser_submit',
        requires=('window',),
        needs_approval=True,
    ),
)

_APPLICATION_ADAPTERS: tuple[ApplicationAdapter, ...] = (
    ApplicationAdapter(
        app_id='explorer',
        name='Windows File Explorer',
        workflows=(
            Workflow(
                name='open_path',
                summary='Type an absolute path into the address bar and open it',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='select_by_name',
                summary='Select an item by its accessible name',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='create_folder',
                summary='Create a folder in the current location',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
        ),
        notes='Reusable workflows, never coordinates. The path is always typed, so the '
        'window may be anywhere on the screen.',
    ),
    ApplicationAdapter(
        app_id='cmd',
        name='Command Prompt',
        workflows=(
            Workflow(
                name='run_allowlisted_command',
                summary='Run one allow-listed inspection command and read its output',
                tool_id='control.command_run',
                requires=('window',),
                needs_approval=True,
            ),
        ),
        notes='Only the commands in the allow-list may run, and the command broker '
        'decides that, not this adapter.',
    ),
    ApplicationAdapter(
        app_id='chrome',
        name='Google Chrome',
        workflows=_BROWSER_WORKFLOWS,
        notes='The browser adapter runs in an isolated context with its own origin '
        'allow-list.',
    ),
    ApplicationAdapter(
        app_id='edge',
        name='Microsoft Edge',
        workflows=_BROWSER_WORKFLOWS,
        notes='The browser adapter runs in an isolated context with its own origin '
        'allow-list.',
    ),
    ApplicationAdapter(
        app_id='firefox',
        name='Mozilla Firefox',
        workflows=_BROWSER_WORKFLOWS,
        notes='The browser adapter runs in an isolated context with its own origin '
        'allow-list.',
    ),
    ApplicationAdapter(
        app_id='word',
        name='Microsoft Word',
        workflows=(
            Workflow(
                name='open_document',
                summary='Open a document from an approved path',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='save_as',
                summary='Save the document as a fresh file in the approved workspace',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='read_back',
                summary='Read the document text back for verification',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
        ),
        notes='Saving always targets a fresh path. An existing file is never overwritten.',
    ),
    ApplicationAdapter(
        app_id='excel',
        name='Microsoft Excel',
        workflows=(
            Workflow(
                name='open_workbook',
                summary='Open a workbook from an approved path',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='read_cell',
                summary='Read one cell back for verification',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
        ),
        notes='Only reading and typing are declared here. No macro, no formula '
        'evaluation and no external link is driven.',
    ),
    ApplicationAdapter(
        app_id='outlook',
        name='Microsoft Outlook',
        workflows=(
            Workflow(
                name='draft_message',
                summary='Write a draft, after an exact approval',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
                needs_approval=True,
            ),
        ),
        notes='Sending is not declared. A draft is the furthest this adapter goes '
        'without a separate, explicit approval of the recipient and the content.',
    ),
    ApplicationAdapter(
        app_id='vscode',
        name='Visual Studio Code',
        workflows=(
            Workflow(
                name='open_folder',
                summary='Open a folder in the editor',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='open_file',
                summary='Open a file in the editor',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='save_file',
                summary='Save the open file, never overwriting another one',
                tool_id='control.hotkey',
                requires=('keyboard',),
            ),
        ),
        notes='The editor is driven through its own keyboard commands, not through '
        'screen coordinates.',
    ),
    ApplicationAdapter(
        app_id='capcut',
        name='CapCut',
        workflows=(
            Workflow(
                name='import_media',
                summary='Import an approved media file into the project',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='export',
                summary='Export the project to a fresh path',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
                needs_approval=True,
            ),
        ),
        notes='The creative studio owns the media pipeline and the artifact '
        'verification. This adapter only says which application workflows exist.',
    ),
    ApplicationAdapter(
        app_id='photoshop',
        name='Adobe Photoshop',
        workflows=(
            Workflow(
                name='open_document',
                summary='Open an approved document',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='export',
                summary='Export to a fresh path, after an exact approval',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
                needs_approval=True,
            ),
        ),
        notes='No plugin, script or batch action is driven. The export is a real file '
        'with a verified checksum.',
    ),
    ApplicationAdapter(
        app_id='aftereffects',
        name='Adobe After Effects',
        workflows=(
            Workflow(
                name='open_project',
                summary='Open an approved project',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='render',
                summary='Render the composition to a fresh path, after an exact approval',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
                needs_approval=True,
            ),
        ),
        notes='Rendering is slow and long running. It is bounded by the task runtime '
        'budget like every other effect.',
    ),
    ApplicationAdapter(
        app_id='davinci',
        name='DaVinci Resolve',
        workflows=(
            Workflow(
                name='import_media',
                summary='Import approved media into the project',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
            ),
            Workflow(
                name='render',
                summary='Deliver the timeline to a fresh path, after an exact approval',
                tool_id='control.type_text',
                requires=('keyboard', 'text'),
                needs_approval=True,
            ),
        ),
        notes='The colour and grading panels are not declared. Only the project, the '
        'media and the delivery are.',
    ),
    ApplicationAdapter(
        app_id='notepad',
        name='Windows Notepad',
        workflows=(
            Workflow(
                name='write_and_save',
                summary='Write the text into the document and save it to a fresh path',
                tool_id='control.notepad_save',
                requires=('keyboard', 'text', 'window'),
                needs_approval=True,
            ),
        ),
        notes='The verified Notepad save writes into the document control, saves it '
        'fresh and compares the saved bytes independently.',
    ),
)

#: Every application adapter, by application id.
APPLICATION_ADAPTERS: dict[str, ApplicationAdapter] = {
    adapter.app_id: adapter for adapter in _APPLICATION_ADAPTERS
}


def adapter_for(app_id: str) -> ApplicationAdapter | None:
    """The adapter for one application, or None when none is declared."""
    return APPLICATION_ADAPTERS.get(app_id)


def adapter_report() -> list[dict[str, Any]]:
    """Every declared adapter, with its workflows and its honest status."""
    return [adapter.as_dict() for adapter in _APPLICATION_ADAPTERS]


def workflow_for(app_id: str, name: str) -> Workflow | None:
    """One workflow of one application, or None when it does not exist."""
    adapter = adapter_for(app_id)
    return adapter.workflow(name) if adapter is not None else None
