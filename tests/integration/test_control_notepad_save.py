"""The verified Notepad save: approval, refusal and byte-level verification.

Every test runs against the deterministic simulator, so no test can reach the
owner's desktop, the owner's clipboard or the owner's filesystem outside a
temporary directory.

A simulated run proves the plumbing and every refusal. It never proves that the
real Windows Notepad saved a file: that proof is the owner's live test, and the
checklist for it is docs/NOTEPAD_SAVE_LIVE_TEST.md.
"""

from __future__ import annotations

import codecs
import tempfile
import time
from pathlib import Path

import pytest

from jarvis.control.adapters.simulator import SimulatorAdapter
from jarvis.control.inventory import CapabilityStatus
from jarvis.control.models import ControlTarget, Observation
from jarvis.control.notepad import compare_saved_bytes
from jarvis.core.errors import InvalidState, Refused, UncertainEffect
from jarvis.core.hashing import digest_bytes
from jarvis.core.ids import new_id

#: The test string. It is deliberately not ASCII: a keyboard cannot type a Tamil
#: letter, an em dash or an emoji, so the flow has to carry the exact UTF-8 bytes.
UTF8_TEXT = 'Jarvis M-CORE — தமிழ் ✓ \U0001f680'


class MeasuredSimulator(SimulatorAdapter):
    """A simulator that measures window identity the way the Windows adapter does.

    The real adapter reads the identity from the operating system, so a target
    that claims the wrong window handle is caught before any input is sent. The
    plain simulator echoes the caller's claim, which would hide that guard.

    The three switches below let one simulator play the failure modes the flow
    has to survive, without a second adapter and without a second desktop.
    """

    #: When set, the save writes these bytes instead of what was typed.
    saved_override: bytes | None = None
    #: When set, a file with these bytes appears just before the save is committed.
    intruder_before_commit: bytes | None = None
    #: When set, another process writes these bytes the moment after the save.
    replaced_after_save: bytes | None = None
    #: When true, the window loses the foreground before the save is attempted.
    lose_focus_before_save: bool = False
    #: When false, the adapter reports that it cannot send keyboard or text input.
    input_available: bool = True
    #: When true, the save reports that its outcome is unknown.
    uncertain_save: bool = False

    def observe(self, target: ControlTarget) -> Observation:
        window = self._window_for(target)
        measured = target.model_copy(
            update={'pid': window.pid, 'hwnd': window.hwnd, 'foreground': window.foreground}
        )
        return Observation(
            observation_id=new_id('obs'),
            target=measured,
            observed_at=time.time(),
            generation=self.generation,
            dpi_scale=window.dpi_scale,
            focused_control=window.focused_control,
            tree_digest=f'{window.app_id}:{len(window.text)}',
            screen_digest=f'{window.on_screen_text}:{self.generation}',
            note=None,
        )

    def capability_status(self) -> CapabilityStatus:
        if self.input_available:
            return super().capability_status()
        return CapabilityStatus(
            adapter_id=self.adapter_id,
            available=False,
            detail=(
                'pywinauto could not be imported, so no keyboard or mouse input can be sent'
            ),
            features={'pointer': False, 'keyboard': False, 'text': False, 'window': True, 'uia': False},
        )

    def save_notepad_document(self, target, destination, *, check_dispatch, check_active, check_destination):
        if self.uncertain_save:
            check_active()
            raise UncertainEffect('The Save As dialog did not close; the outcome is unknown')
        if self.lose_focus_before_save:
            # The owner clicks another window between the typing and the save.
            self._window_for(target).foreground = False

        def check_destination_then_intruder() -> None:
            check_destination()
            if self.intruder_before_commit is not None:
                # A file appears in the window between the freshness check and the
                # commit. It must not be overwritten.
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(self.intruder_before_commit)

        detail = super().save_notepad_document(
            target,
            destination,
            check_dispatch=check_dispatch,
            check_active=check_active,
            check_destination=check_destination_then_intruder,
        )
        if self.replaced_after_save is not None:
            # Another process writes the file the moment after the save.
            destination.write_bytes(self.replaced_after_save)
        if self.saved_override is not None:
            destination.write_bytes(self.saved_override)
        return detail


@pytest.fixture
def simulator(app):
    """One simulated foreground Notepad window and a session that covers it."""
    adapter = MeasuredSimulator()
    adapter.add_window(app_id='notepad', title='Untitled - Notepad', process_name='notepad.exe')
    app.control.register(adapter)
    app.control.sessions.start(
        allowed_apps=('notepad',),
        allowed_categories=('window', 'keyboard', 'text'),
    )
    return adapter


def window_target(simulator: MeasuredSimulator) -> ControlTarget:
    window = simulator.windows[0]
    return ControlTarget(
        target_id=window.target_id,
        app_id=window.app_id,
        kind='window',
        pid=window.pid,
        hwnd=window.hwnd,
        window_title=window.title,
        process_name=window.process_name,
        foreground=True,
    )


def destination_for(app, name: str = 'notepad-live') -> Path:
    return app.workspace / 'notepad-live' / f'{name}.txt'


def submit(app, simulator, *, text: str = UTF8_TEXT, name: str = 'notepad-live', target=None):
    args = {
        'target': (target or window_target(simulator)).model_dump(mode='json'),
        'text': text,
        'destination': str(destination_for(app, name)),
        'adapter_id': 'simulator',
    }
    return app.orchestrator.submit_typed_action(tool_id='control.notepad_save', typed_args=args)


def approve(app, result):
    action = result['actions'][0]
    app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    return action


# --------------------------------------------------------------- the happy path
def test_the_approved_save_writes_the_exact_utf8_bytes_and_verifies_them(app, simulator):
    result = submit(app, simulator)
    action = result['actions'][0]
    assert action['tool_id'] == 'control.notepad_save'
    assert action['risk'] == 'R2'
    assert action['status'] == 'proposed'
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'succeeded'
    destination = destination_for(app)
    assert destination.read_bytes() == UTF8_TEXT.encode('utf-8')
    assert simulator.typed_text == [UTF8_TEXT]
    output = result['actions'][0]['result']['output']
    assert output['ok'] is True
    assert output['comparison']['exact'] is True
    assert output['comparison']['content'] is True
    assert output['comparison']['saved_sha256'] == digest_bytes(UTF8_TEXT.encode('utf-8'))
    assert output['comparison']['expected_sha256'] == digest_bytes(UTF8_TEXT.encode('utf-8'))
    assert output['typed_characters'] == len(UTF8_TEXT)
    assert output['adapter_id'] == 'simulator'
    assert output['evidence_kind'] == 'simulated'
    assert [record['result'] for record in result['actions'][0]['evidence']] == ['pass']


# -------------------------------------------------------------------- approval
def test_a_save_that_was_not_approved_never_types_and_never_writes(app, simulator):
    result = submit(app, simulator)
    action = result['actions'][0]
    assert action['status'] == 'proposed'
    assert simulator.typed_text == []
    assert not destination_for(app).exists()

    # An unapproved task cannot even be started: it is still waiting for approval.
    with pytest.raises(InvalidState):
        app.orchestrator.run(result['task']['task_id'])
    assert simulator.typed_text == []
    assert not destination_for(app).exists()

    # And an explicit denial ends the task for good.
    app.orchestrator.deny_action(action['action_id'])
    with pytest.raises(InvalidState):
        app.orchestrator.run(result['task']['task_id'])
    assert simulator.typed_text == []
    assert not destination_for(app).exists()


# ----------------------------------------------------------------- wrong window
def test_a_window_handle_that_does_not_match_is_refused_before_any_input(app, simulator):
    wrong = window_target(simulator).model_copy(update={'hwnd': 0x99999})
    result = submit(app, simulator, target=wrong)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'window_handle_mismatch'
    assert simulator.typed_text == []
    assert not destination_for(app).exists()


def test_a_window_that_is_not_notepad_is_refused_before_any_input(app, simulator):
    other = window_target(simulator).model_copy(update={'app_id': 'chrome'})
    result = submit(app, simulator, target=other)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'notepad_window_mismatch'
    assert simulator.typed_text == []
    assert not destination_for(app).exists()


def test_a_window_that_is_not_in_the_foreground_is_refused_before_any_input(app, simulator):
    simulator.windows[0].foreground = False
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'target_not_foreground'
    assert simulator.typed_text == []
    assert not destination_for(app).exists()


# ---------------------------------------------------------------------- the stop
def test_the_control_emergency_stop_ends_the_run_before_anything_is_typed(app, simulator):
    result = submit(app, simulator)
    approve(app, result)
    app.control.emergency_stop(actor='owner')
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'session_stopped'
    assert simulator.typed_text == []
    assert not destination_for(app).exists()


def test_the_global_emergency_stop_blocks_the_dispatch_entirely(app, simulator):
    result = submit(app, simulator)
    approve(app, result)
    app.orchestrator.emergency_stop(actor='owner')
    with pytest.raises(Refused):
        app.orchestrator.run(result['task']['task_id'])
    assert simulator.typed_text == []
    assert not destination_for(app).exists()


# --------------------------------------------------------------- name collision
def test_an_existing_file_is_never_overwritten_and_costs_no_keystroke(app, simulator):
    destination = destination_for(app)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('the original content', encoding='utf-8')
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'destination_exists'
    assert destination.read_text(encoding='utf-8') == 'the original content'
    assert simulator.typed_text == []


# ------------------------------------------------------------ mismatched content
def test_a_save_whose_bytes_do_not_match_is_reported_and_the_file_is_kept(app, simulator):
    simulator.saved_override = b'the wrong bytes'
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'uncertain'
    assert result['actions'][0]['result']['error_code'] == 'verification_failed'
    output = result['actions'][0]['result']['output']
    assert output['ok'] is False
    assert output['comparison']['exact'] is False
    assert output['comparison']['content'] is False
    assert [record['result'] for record in result['actions'][0]['evidence']] == ['fail']
    # The file is left in place for the owner to inspect; it is never deleted.
    assert destination_for(app).read_bytes() == b'the wrong bytes'


# ------------------------------------------------------------ unavailable runtime
def test_an_unavailable_input_runtime_stops_the_run_and_installs_nothing(app, simulator):
    simulator.input_available = False
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'input_runtime_unavailable'
    assert simulator.typed_text == []
    assert not destination_for(app).exists()


# -------------------------------------------------------------- uncertain effect
def test_an_uncertain_save_is_never_replayed(app, simulator):
    simulator.uncertain_save = True
    result = submit(app, simulator)
    approve(app, result)
    task_id = result['task']['task_id']
    result = app.orchestrator.run(task_id)
    assert result['actions'][0]['status'] == 'uncertain'
    assert result['actions'][0]['result']['error_code'] == 'uncertain_effect'
    with pytest.raises(InvalidState):
        app.orchestrator.run(task_id)
    assert simulator.typed_text == [UTF8_TEXT]


# ------------------------------------------------------------------- the scope
def test_a_session_without_the_text_category_is_refused(app, simulator):
    app.control.sessions.stop(reason='test')
    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'category_not_in_session_scope'
    assert simulator.typed_text == []


def test_a_destination_outside_the_approved_test_workspace_is_refused(app, simulator):
    args = {
        'target': window_target(simulator).model_dump(mode='json'),
        'text': UTF8_TEXT,
        'destination': str(app.workspace / 'escaped.txt'),
        'adapter_id': 'simulator',
    }
    result = app.orchestrator.submit_typed_action(tool_id='control.notepad_save', typed_args=args)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'invalid_destination'
    assert simulator.typed_text == []
    assert not (app.workspace / 'escaped.txt').exists()


def test_a_destination_outside_the_workspace_is_denied_by_the_policy(app, simulator):
    args = {
        'target': window_target(simulator).model_dump(mode='json'),
        'text': UTF8_TEXT,
        'destination': str(Path(tempfile.gettempdir()) / 'jarvis-escape.txt'),
        'adapter_id': 'simulator',
    }
    result = app.orchestrator.submit_typed_action(tool_id='control.notepad_save', typed_args=args)
    assert result['task']['status'] == 'BLOCKED'
    assert result['task']['error_code'] == 'policy_denied'
    assert simulator.typed_text == []


# ------------------------------------------------------- the byte comparison
def test_the_comparison_separates_bytes_from_content():
    expected = b'one\ntwo'
    assert compare_saved_bytes(expected, expected).exact is True
    assert compare_saved_bytes(expected, expected).content is True

    crlf = b'one\r\ntwo'
    comparison = compare_saved_bytes(crlf, expected)
    assert comparison.exact is False
    assert comparison.content is True
    assert comparison.used_crlf is True

    with_bom = codecs.BOM_UTF8 + expected
    comparison = compare_saved_bytes(with_bom, expected)
    assert comparison.exact is False
    assert comparison.content is True
    assert comparison.had_bom is True

    wrong = b'one\nthree'
    comparison = compare_saved_bytes(wrong, expected)
    assert comparison.exact is False
    assert comparison.content is False


# ------------------------------------------- a file that appears around the save
def test_a_file_that_appears_immediately_after_the_save_is_not_reported_as_a_success(app, simulator):
    """The readback is the only post-commit check, and it catches the other writer."""
    simulator.replaced_after_save = b'somebody else wrote this'
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'uncertain'
    assert result['actions'][0]['result']['error_code'] == 'verification_failed'
    output = result['actions'][0]['result']['output']
    assert output['ok'] is False
    assert output['comparison']['content'] is False
    assert output['comparison']['exact'] is False
    # The other writer's bytes are left exactly as they are; nothing is deleted.
    assert destination_for(app).read_bytes() == b'somebody else wrote this'


def test_a_file_that_appears_before_the_commit_is_never_overwritten(app, simulator):
    """A file that appears between the freshness check and the commit is refused."""
    simulator.intruder_before_commit = b'the file that appeared'
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'destination_exists'
    # The file that appeared is untouched: it was never overwritten.
    assert destination_for(app).read_bytes() == b'the file that appeared'


def test_focus_lost_between_typing_and_saving_refuses_the_save(app, simulator):
    """The focus is re-checked before the save, so a click elsewhere stops it."""
    simulator.lose_focus_before_save = True
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'target_not_foreground'
    # The text was typed, but nothing was saved.
    assert simulator.typed_text == [UTF8_TEXT]
    assert not destination_for(app).exists()


def test_a_file_that_appears_after_the_filename_entry_is_never_overwritten(app, simulator):
    """A file that appears after the name was entered is caught before the commit."""
    simulator.appear_after_filename_entry = b'the file that appeared'
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'failed'
    assert result['actions'][0]['result']['error_code'] == 'destination_exists'
    # The file that appeared is untouched: it was never overwritten.
    assert destination_for(app).read_bytes() == b'the file that appeared'


def test_the_flow_never_touches_the_global_clipboard(app, simulator):
    """The text goes into the bound control, so the clipboard is left alone."""
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'succeeded'
    assert simulator.clipboard == ''
    assert simulator.clipboard_copies == []


def test_a_write_that_does_not_read_back_exactly_is_uncertain_not_a_failure(app, simulator):
    """A text that is written but does not read back is an uncertain effect."""
    simulator.corrupt_readback = True
    result = submit(app, simulator)
    approve(app, result)
    result = app.orchestrator.run(result['task']['task_id'])
    assert result['actions'][0]['status'] == 'uncertain'
    assert result['actions'][0]['result']['error_code'] == 'uncertain_effect'
    # Nothing was saved, and the action is never replayed.
    assert not destination_for(app).exists()
    with pytest.raises(InvalidState):
        app.orchestrator.run(result['task']['task_id'])


def test_disabling_the_plugin_revokes_notepad_approval_without_stopping_other_tasks(
    app, simulator, api_client, queued_report_task
):
    client, csrf = api_client
    header = {'X-Jarvis-CSRF': csrf}
    pending = submit(app, simulator, name='no-replay')
    approve(app, pending)
    assert app.control.sessions.current().state == 'active'
    assert client.get('/api/plugins').json()['plugins'][0]['enabled'] is True
    assert client.put('/api/plugins/computer-use', json={'enabled': False}).status_code == 403
    result = client.put('/api/plugins/computer-use', headers=header, json={'enabled': False})
    assert result.status_code == 200
    assert result.json()['plugins'][0]['enabled'] is False
    assert app.control.sessions.current().state == 'stopped'
    assert not app.repos.is_stopped()
    assert app.orchestrator.get_task(queued_report_task['task']['task_id'])['task']['status'] == 'QUEUED'
    assert app.orchestrator.get_task(pending['task']['task_id'])['task']['status'] == 'CANCELLED'
    assert client.get('/api/control/targets').status_code == 403
    assert client.post('/api/control/session/resume', headers=header).status_code == 403
    with pytest.raises(Refused, match='disabled'):
        submit(app, simulator, name='blocked')
    assert client.put('/api/plugins/computer-use', headers=header, json={'enabled': True}).status_code == 200
    assert app.control.sessions.current().state == 'stopped'
    with pytest.raises(InvalidState):
        app.orchestrator.run(pending['task']['task_id'])
    assert not destination_for(app, 'no-replay').exists()
    assert simulator.typed_text == []

    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window', 'keyboard', 'text'))
    fresh = submit(app, simulator, name='new-approval')
    assert fresh['actions'][0]['status'] == 'proposed'
    approve(app, fresh)
    result = app.orchestrator.run(fresh['task']['task_id'])
    assert result['actions'][0]['status'] == 'succeeded'
    assert destination_for(app, 'new-approval').read_bytes() == UTF8_TEXT.encode('utf-8')


def test_plugin_state_persists_and_never_resumes_emergency_stop(data_root):
    from jarvis.app import App

    with App.open(data_root) as app:
        app.plugins.change('computer-use', False)
    with App.open(data_root) as app:
        assert app.plugins.catalog()['plugins'][0]['enabled'] is False
        with pytest.raises(Refused, match='disabled'):
            app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))
        app.orchestrator.emergency_stop()
        with pytest.raises(Refused, match='Emergency Stop'):
            app.plugins.change('computer-use', True)
        assert app.repos.is_stopped()
        assert app.plugins.catalog()['plugins'][0]['enabled'] is False
