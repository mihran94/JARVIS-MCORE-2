"""The approval-bound Notepad write-and-verify flow.

Notepad is the one application the control engine may drive end to end, because it is the
owner's own safe test surface: a plain text editor that writes nothing outside the
workspace the owner approved.

This module owns the *decisions*. It never sends a keystroke itself:

* :class:`NotepadSaveFlow` checks every precondition, decides what happens and refuses
  whenever one of them does not hold;
* the platform adapter (:mod:`jarvis.control.adapters.windows`) does the operating system
  work and reports exactly what it did.

The order of the checks matters, because each one stops the flow before the effect that
would make it matter:

1. an active control session that names Notepad and the window, keyboard and text
   categories - a stopped session ends the run before a single key is pressed;
2. an available input runtime - if the adapter cannot send keyboard input the flow stops
   and says why. **Nothing is ever installed** to make a check pass;
3. a verified window: the identity must still match, the window must be the foreground
   window, and the observation must be fresh;
4. a destination that does not exist yet - an existing file is never overwritten;
5. the text is typed into that window, and the document is saved to the fresh path;
6. the saved bytes are read back by an independent reader and compared with the expected
   UTF-8 bytes, so a wrong, truncated or empty save is reported as a failure instead of
   as a success.

Two phases, two different questions
------------------------------------
**Before the save is committed** the question is *may this destination be written?*, and
the answer is checked with the destination's freshness. The freshness check is asked only
in this phase: once before anything is typed, so a name that is already taken costs no
keystroke, and once more immediately before the save is committed, as late as possible.

**After the save is committed** the question is *what was actually written?*, and the
answer is the independent readback of the file. Freshness is no longer a valid question
there - the file is *supposed* to exist by then, so a freshness check after the save
would report every successful save as a failure. Nothing after the commit asks about
freshness.

A step whose outcome cannot be confirmed raises :class:`UncertainEffect`, which the broker
records as ``uncertain`` and never replays.

Windows findings that shaped this module
----------------------------------------
* ``send_keys`` can only produce characters the keyboard has, so a UTF-8 test string with
  Tamil, accented or non-Latin characters cannot be typed. Those strings travel through
  the clipboard instead, and the clipboard is preserved completely - or the paste is
  refused without touching it.
* Notepad may write a UTF-8 byte-order mark and CRLF line endings. Neither changes the
  content the owner typed, so the comparison reports *both* the exact byte comparison and
  the content comparison, and never hides which one matched.
* The Save As dialog is a separate top-level window. It is bound to the reviewed Notepad
  window by process, by UI thread and by owner, and its file name field is bound to that
  dialog. When either binding fails, the run fails: there is no fallback that types into
  whatever happens to have the focus.
"""

from __future__ import annotations

import codecs
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.errors import Refused, UncertainEffect
from ..core.hashing import digest_bytes
from ..core.paths import FILE_ATTRIBUTE_REPARSE_POINT, checked_directory, safe_new_file
from ..tasks.models import EvidenceRecord
from ..verification.verifier import observation
from .models import ActionOutcome, ControlAction, ControlActionKind, ControlTarget, Observation
from .runtime import ControlRuntime

#: The only application this flow may drive.
NOTEPAD_APP_ID = 'notepad'

#: The approved test workspace, inside the owner's own workspace.
LIVE_TEST_DIRECTORY = 'notepad-live'

#: The categories a control session must cover for this flow.
REQUIRED_CATEGORIES: tuple[str, ...] = ('window', 'keyboard', 'text')

#: The most text one save may carry.
MAX_TEXT_CHARACTERS = 20_000


@dataclass(frozen=True)
class ContentComparison:
    """The result of comparing the bytes on disk with the bytes that were typed.

    Two comparisons are made and both are reported:

    ``exact``
        the saved bytes are byte-identical to the expected UTF-8 bytes;
    ``content``
        the saved bytes decode to the same text once a UTF-8 byte-order mark and CRLF
        line endings are accounted for.

    Notepad is allowed to add a byte-order mark and to write CRLF, and neither changes
    the content the owner typed. The detail always says which of the two matched, so a
    difference is never hidden behind a pass.
    """

    exact: bool
    content: bool
    had_bom: bool
    used_crlf: bool
    saved_bytes: int
    saved_sha256: str
    expected_sha256: str

    @property
    def detail(self) -> str:
        if self.exact:
            return f'{self.saved_bytes} bytes are byte-identical to the expected content'
        if self.content:
            parts = []
            if self.had_bom:
                parts.append('a UTF-8 byte-order mark')
            if self.used_crlf:
                parts.append('CRLF line endings')
            reason = ' and '.join(parts) if parts else 'a byte-level difference'
            return (
                f'the saved content matches after accounting for {reason}; '
                f'the bytes are not identical'
            )
        return 'the saved content does not match the text that was typed'

    def as_dict(self) -> dict[str, Any]:
        return {
            'exact': self.exact,
            'content': self.content,
            'had_bom': self.had_bom,
            'used_crlf': self.used_crlf,
            'saved_bytes': self.saved_bytes,
            'saved_sha256': self.saved_sha256,
            'expected_sha256': self.expected_sha256,
            'detail': self.detail,
        }


@dataclass(frozen=True)
class NotepadSaveOutcome:
    """What one verified Notepad save produced."""

    ok: bool
    path: str
    adapter_id: str
    evidence_kind: str
    comparison: ContentComparison
    typed_characters: int
    detail: str
    evidence: EvidenceRecord
    #: What the platform reported about the save itself, for the record.
    save_detail: dict[str, Any] = field(default_factory=dict)


def compare_saved_bytes(saved: bytes, expected: bytes) -> ContentComparison:
    """Compare the bytes on disk with the bytes that were meant to be written.

    The comparison is independent of the writer: it reads the file that exists and
    compares it with the expected UTF-8 bytes, so a save that silently dropped a
    character, added one or mangled the encoding is caught here.
    """
    exact = saved == expected
    had_bom = saved.startswith(codecs.BOM_UTF8)
    body = saved[len(codecs.BOM_UTF8):] if had_bom else saved
    decoded: str | None
    try:
        decoded = body.decode('utf-8')
    except UnicodeDecodeError:
        decoded = None
    used_crlf = bool(decoded) and '\r\n' in decoded
    expected_text = expected.decode('utf-8', errors='replace')
    # Both sides are normalised the same way, so a text that genuinely contains CRLF
    # is compared with itself and not with a different string.
    normalised_saved = decoded.replace('\r\n', '\n') if decoded is not None else None
    normalised_expected = expected_text.replace('\r\n', '\n')
    content = normalised_saved == normalised_expected
    return ContentComparison(
        exact=exact,
        content=content,
        had_bom=had_bom,
        used_crlf=used_crlf,
        saved_bytes=len(saved),
        saved_sha256=digest_bytes(saved),
        expected_sha256=digest_bytes(expected),
    )


def _read_saved_document(path: Path) -> bytes:
    """Read a saved document, refusing anything that is not a plain regular file.

    A reparse point or a directory at the destination means the save did not produce
    what was asked for, so the run is uncertain and the path is left for inspection.
    """
    try:
        info = path.lstat()
    except OSError as exc:
        raise UncertainEffect(f'The saved file could not be inspected: {path}: {exc}') from exc
    if not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        raise UncertainEffect(f'The saved file is not a regular file: {path}')
    try:
        return path.read_bytes()
    except OSError as exc:
        raise UncertainEffect(f'The saved file could not be read back: {path}: {exc}') from exc


class NotepadSaveFlow:
    """Type a UTF-8 string into a verified Notepad window, save it fresh, verify the bytes.

    The flow is deliberately linear and every step is checked before the step that
    depends on it. It never asks the platform to do anything it has not first verified.
    """

    def __init__(
        self,
        runtime: ControlRuntime,
        *,
        workspace: Path,
        text: str,
        destination: Path,
        target: ControlTarget,
        adapter_id: str = 'windows',
    ) -> None:
        self.runtime = runtime
        self.workspace = Path(workspace)
        self.text = text
        self.destination = Path(destination)
        self.target = target
        self.adapter_id = adapter_id
        #: Set once the save has actually been dispatched. It is what makes an
        #: interrupted run reportable as uncertain instead of as never-started.
        self.dispatched = False
        #: Set once the text has been written into the bound control.
        self.typed = False

    # ------------------------------------------------------------------ running
    def run(self, *, action_id: str) -> NotepadSaveOutcome:
        """Run the whole flow and return what happened."""
        self._check_session()
        adapter = self.runtime.adapter(self.adapter_id)
        self._check_input_runtime(adapter)
        self._check_target()
        path = self._resolve_destination()
        # Pre-commit phase. The destination is checked before anything is typed: a
        # name that is already taken must never cost the owner a keystroke.
        self._check_destination_is_fresh(path)
        self._type(adapter)
        save_detail = self._save(adapter, path)
        # Post-commit phase. The only question left is what was actually written, and
        # the independent readback is the only thing that answers it.
        comparison = self._verify(path, action_id=action_id)
        return NotepadSaveOutcome(
            ok=comparison.content,
            path=str(path),
            adapter_id=self.adapter_id,
            evidence_kind=getattr(adapter, 'evidence_kind', 'unknown'),
            comparison=comparison,
            typed_characters=len(self.text),
            detail=comparison.detail,
            evidence=self._evidence(action_id=action_id, path=path, comparison=comparison),
            save_detail=save_detail,
        )

    # ----------------------------------------------------------------- checking
    def _check_session(self) -> None:
        """The session must be active and must cover this flow."""
        session = self.runtime.sessions.current()
        if session is None:
            raise Refused('No active control session', code='no_active_control_session')
        if session.state != 'active':
            # An emergency stop ends the session, so this is where a stopped run stops.
            raise Refused(f'The control session is {session.state}', code=f'session_{session.state}')
        if not session.covers_app(NOTEPAD_APP_ID):
            raise Refused(
                'The control session does not cover Notepad',
                code='app_not_in_session_scope',
            )
        missing = [name for name in REQUIRED_CATEGORIES if not session.covers_category(name)]
        if missing:
            raise Refused(
                f'The control session does not cover {", ".join(missing)}',
                code='category_not_in_session_scope',
            )

    def _check_input_runtime(self, adapter: Any) -> None:
        """The input runtime must be able to send keyboard and text input.

        When it cannot, the flow stops and reports the reason. It never installs,
        downloads or configures anything to change the answer.
        """
        status = adapter.capability_status()
        if not status.available:
            raise Refused(
                f'The {adapter.adapter_id} input runtime is unavailable: {status.detail}',
                code='input_runtime_unavailable',
            )
        features = dict(getattr(status, 'features', None) or {})
        if not features.get('keyboard') or not features.get('text'):
            raise Refused(
                f'The {adapter.adapter_id} input runtime cannot send keyboard and text '
                f'input: {status.detail}',
                code='input_runtime_unavailable',
            )

    def _check_target(self) -> None:
        """The approved target must be a measured Notepad window."""
        if self.target.app_id != NOTEPAD_APP_ID:
            raise Refused(
                f'The approved target is {self.target.app_id!r}, not the Notepad window',
                code='notepad_window_mismatch',
            )
        if not self.target.hwnd or not self.target.pid:
            raise Refused(
                'The approved target has no measured window handle and process id',
                code='unmeasured_target',
            )

    def _resolve_destination(self) -> Path:
        """Resolve the fresh destination inside the approved test workspace."""
        workspace = checked_directory(self.workspace)
        live = checked_directory(workspace / LIVE_TEST_DIRECTORY, create=True)
        destination = Path(os.path.abspath(self.destination))
        if destination.parent != live:
            raise Refused(
                f'The destination must be directly inside {live}',
                code='invalid_destination',
            )
        # An existing file is refused here, before the name is validated, so the
        # reason is the collision and not the name.
        if destination.exists() or destination.is_symlink():
            raise Refused(
                'The destination already exists; overwrite is never performed',
                code='destination_exists',
            )
        try:
            resolved = safe_new_file(live, destination.name, '')
        except Exception as exc:
            raise Refused(f'The destination name is not usable: {exc}', code='invalid_destination') from exc
        if resolved != destination:
            raise Refused(
                'The destination name is not a safe file name',
                code='invalid_destination',
            )
        return resolved

    def _check_destination_is_fresh(self, path: Path) -> None:
        """An existing file is never overwritten.

        This is a pre-commit question only. After the save has been committed the file
        is supposed to exist, and the readback is what answers the question then.
        """
        if path.exists() or path.is_symlink():
            raise Refused(
                'The destination already exists; overwrite is never performed',
                code='destination_exists',
            )

    # ------------------------------------------------------------------ acting
    def _type(self, adapter: Any) -> None:
        """Write the text into the verified window own document control.

        The text goes into that control, not to the caret and not through the
        global clipboard, so it is exact for any script and the owner clipboard is
        never touched. The control is read back and compared with what was asked
        for, so the input is exact or it is refused.

        Every guard still applies. The ordinary control service runs the action,
        so the session scope, the fresh observation, the window identity, the
        foreground check and the owner's own interference are all enforced again
        immediately before the input. The flow supplies only the input method.
        """
        from .runtime import ControlService

        action = ControlAction(
            kind=ControlActionKind.TYPE_TEXT,
            target=self.target,
            text=self.text,
        )
        def check_active() -> None:
            """The session must still be active when the text is written."""
            self._check_session()

        def check_dispatch() -> None:
            """The one-time gate, immediately before the write."""
            self._check_session()
            self.typed = True

        def perform(action: ControlAction, observation: Observation) -> ActionOutcome:
            enter = getattr(adapter, 'enter_text_in_target', None)
            if enter is None:
                raise Refused(
                    f'The {adapter.adapter_id} adapter cannot write text into a bound control',
                    code='target_input_unavailable',
                )
            detail = enter(
                action.target,
                action.text or '',
                check_dispatch=check_dispatch,
                check_active=check_active,
            )
            return ActionOutcome(
                ok=True,
                detail='the text was written into the bound control and read back',
                observation_id=observation.observation_id,
                evidence=detail,
            )

        outcome = ControlService(self.runtime).execute(
            action, adapter_id=self.adapter_id, perform=perform
        )
        if not outcome.ok:
            if outcome.error_code == 'uncertain_effect':
                # The text may have been written and does not read back exactly.
                # That is uncertain, not a clean failure, and it is never replayed.
                raise UncertainEffect(outcome.detail)
            raise Refused(
                f'{outcome.error_code or "type_failed"}: {outcome.detail}',
                code=outcome.error_code or 'type_failed',
            )

    def _save(self, adapter: Any, path: Path) -> dict[str, Any]:
        """Ask the adapter to save the document to the fresh path.

        Three guards, with three different jobs:

        ``check_dispatch``
            the one-time gate, before the first keystroke of the save;
        ``check_active``
            the session, re-checked before every input and during the waits. It
            deliberately does **not** look at the destination: after the save the file
            exists on purpose, so freshness is no longer a valid question there;
        ``check_destination``
            the freshness of the destination, asked only in the pre-commit phase, as
            late as possible before the save is committed.
        """
        save = getattr(adapter, 'save_notepad_document', None)
        if save is None:
            raise Refused(
                f'The {adapter.adapter_id} adapter cannot save a Notepad document',
                code='save_not_supported',
            )

        def check_active() -> None:
            """The session must still be active between two steps of the save."""
            self._check_session()

        def check_dispatch() -> None:
            """The one-time gate, called immediately before the first save keystroke."""
            self._check_session()
            self.dispatched = True

        def check_destination() -> None:
            """The destination must still be free, as late as possible before the commit."""
            self._check_destination_is_fresh(path)

        detail = save(
            self.target,
            path,
            check_dispatch=check_dispatch,
            check_active=check_active,
            check_destination=check_destination,
        )
        self.runtime.record_exercise(
            ControlAction(kind=ControlActionKind.TYPE_TEXT, target=self.target),
            adapter,
        )
        return dict(detail) if isinstance(detail, dict) else {'detail': str(detail)}

    # -------------------------------------------------------------- verifying
    def _verify(self, path: Path, *, action_id: str) -> ContentComparison:
        """Read the saved bytes back and compare them with the expected content.

        This is the post-commit check. It replaces the freshness check: the file is
        expected to exist now, and the only question is whether it holds what was
        typed.
        """
        expected = self.text.encode('utf-8')
        saved = _read_saved_document(path)
        return compare_saved_bytes(saved, expected)

    def _evidence(self, *, action_id: str, path: Path, comparison: ContentComparison) -> EvidenceRecord:
        return observation(
            action_id=action_id,
            kind='file',
            source=str(path),
            verifier='control.notepad_save/1',
            result='pass' if comparison.content else 'fail',
            ref=str(path),
            checksum=comparison.saved_sha256,
            detail=comparison.detail,
        )
