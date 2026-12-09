"""What was actually exercised, and the evidence that produced it.

An application is only ``supported`` when an adapter was really run against it. This
module is the ledger of those runs. It is deliberately a leaf module: the inventory
reads it to classify an application, and the runtime writes it, without either
importing the other.

Three kinds of exercise are distinguished, because they prove very different things:

``simulated``          the deterministic simulator answered. It proves the plumbing,
                       never the application.
``isolated_browser``   an isolated browser context answered. It proves the DOM
                       adapter, never the owner's own browser.
``live_application``   the owner's own installed application answered. Only this
                       kind of evidence may turn an application into ``supported``.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from ..core.clock import now
from ..core.ids import new_id

#: A simulated exercise proves the plumbing, never the application.
EVIDENCE_SIMULATED = 'simulated'
#: An isolated browser context proves the DOM adapter, never the owner's browser.
EVIDENCE_ISOLATED_BROWSER = 'isolated_browser'
#: A run against the owner's own installed application.
EVIDENCE_LIVE_APPLICATION = 'live_application'

#: Only these kinds of evidence may turn an application into ``supported``.
PROVING_EVIDENCE_KINDS: frozenset[str] = frozenset({EVIDENCE_LIVE_APPLICATION})


class CapabilityEvidence(BaseModel):
    """Why a capability status was decided. Never a bare assertion."""

    model_config = ConfigDict(extra='forbid')

    #: Which kind of fact this is: ``live_exercise``, ``adapter_restricted``,
    #: ``blocked_surface``, ``not_exercised`` and so on.
    kind: str = 'unknown'
    #: Where the fact came from: ``exercise_ledger``, ``known_table``,
    #: ``registry``, ``filesystem`` and so on.
    source: str = 'unknown'
    adapter_id: str | None = None
    exercised_at: float | None = None
    #: The declared workflow this exercise covered, when it covered one.
    workflow: str | None = None
    detail: str = ''


class ExerciseRecord(BaseModel):
    """One completed run of an adapter against an application."""

    model_config = ConfigDict(extra='forbid')

    record_id: str
    app_id: str
    adapter_id: str
    #: The version of the adapter that produced this exercise, so a register
    #: entry names the implementation that was really run.
    adapter_version: str | None = None
    kind: str
    action: str = ''
    #: The declared workflow this exercise covered, when it covered one. The
    #: action says what was driven; the workflow says which reusable operation
    #: of the application it was.
    workflow: str | None = None
    exercised_at: float
    detail: str = ''


class ExerciseLedger:
    """Append-only record of the exercises that actually happened on this machine.

    The ledger is persisted next to the control engine's other private state, so an
    application that was exercised yesterday is still reported as exercised today.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else None
        self._records: dict[str, ExerciseRecord] = {}
        #: The distinct actions that were really exercised, per application.
        self._actions: dict[str, list[str]] = {}
        #: The distinct declared workflows that were really exercised, per application.
        self._workflows: dict[str, list[str]] = {}
        self._load()

    # ------------------------------------------------------------------ writing
    def record(
        self,
        *,
        app_id: str,
        adapter_id: str,
        kind: str,
        action: str = '',
        detail: str = '',
        adapter_version: str | None = None,
        workflow: str | None = None,
    ) -> ExerciseRecord:
        """Record one exercise. The latest exercise for an application wins.

        The distinct actions that were exercised are kept as well, so the
        compatibility register can name what was really tried.
        """
        record = ExerciseRecord(
            record_id=new_id('exr'),
            app_id=app_id,
            adapter_id=adapter_id,
            adapter_version=adapter_version,
            kind=kind,
            action=action,
            workflow=workflow,
            exercised_at=now(),
            detail=detail,
        )
        self._records[app_id] = record
        if action:
            exercised = self._actions.setdefault(app_id, [])
            if action not in exercised:
                exercised.append(action)
        if workflow:
            covered = self._workflows.setdefault(app_id, [])
            if workflow not in covered:
                covered.append(workflow)
        self._save()
        return record

    # ------------------------------------------------------------------ reading
    def latest(self, app_id: str) -> ExerciseRecord | None:
        return self._records.get(app_id)

    def records(self) -> dict[str, ExerciseRecord]:
        return dict(self._records)

    def actions_for(self, app_id: str) -> list[str]:
        """The distinct actions that were really exercised against an application."""
        return list(self._actions.get(app_id, []))

    def workflows_for(self, app_id: str) -> list[str]:
        """The distinct declared workflows that were really exercised."""
        return list(self._workflows.get(app_id, []))

    def proven_app_ids(self) -> frozenset[str]:
        """Applications a live adapter was really exercised against."""
        return frozenset(
            app_id
            for app_id, record in self._records.items()
            if record.kind in PROVING_EVIDENCE_KINDS
        )

    def evidence_for(self, app_id: str) -> CapabilityEvidence | None:
        """The evidence for one application, or ``None`` when it was never exercised."""
        record = self._records.get(app_id)
        if record is None:
            return None
        return CapabilityEvidence(
            kind=record.kind,
            source='exercise_ledger',
            adapter_id=record.adapter_id,
            exercised_at=record.exercised_at,
            workflow=record.workflow,
            detail=record.detail or f'{record.adapter_id} exercised {record.action or "an action"}',
        )

    # -------------------------------------------------------------- persistence
    def _load(self) -> None:
        if self.path is None or not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return
        if not isinstance(payload, dict):
            return
        for item in payload.get('records', []):
            try:
                record = ExerciseRecord.model_validate(item)
            except Exception:  # noqa: BLE001 - a corrupt entry is ignored, never fatal
                continue
            self._records[record.app_id] = record
        actions = payload.get('actions', {})
        if isinstance(actions, dict):
            for app_id, values in actions.items():
                if isinstance(app_id, str) and isinstance(values, list):
                    self._actions[app_id] = [str(item) for item in values]
        workflows = payload.get('workflows', {})
        if isinstance(workflows, dict):
            for app_id, values in workflows.items():
                if isinstance(app_id, str) and isinstance(values, list):
                    self._workflows[app_id] = [str(item) for item in values]

    def _save(self) -> None:
        if self.path is None:
            return
        payload = {
            'version': 1,
            'records': [record.model_dump(mode='json') for record in self._records.values()],
            'actions': {app_id: list(values) for app_id, values in self._actions.items()},
            'workflows': {app_id: list(values) for app_id, values in self._workflows.items()},
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle, tmp_name = tempfile.mkstemp(dir=str(self.path.parent), suffix='.tmp')
            try:
                with os.fdopen(handle, 'w', encoding='utf-8') as stream:
                    json.dump(payload, stream, sort_keys=True)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp_name, self.path)
            except OSError:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_name)
        except OSError:
            # A ledger that cannot be written is still useful in memory; the engine
            # must never fail an action because its evidence could not be persisted.
            return


_ACTIVE_LEDGER: ExerciseLedger | None = None


def bind_ledger(ledger: ExerciseLedger) -> ExerciseLedger:
    """Bind the process-wide ledger the inventory classifies applications against."""
    global _ACTIVE_LEDGER
    _ACTIVE_LEDGER = ledger
    return ledger


def active_ledger() -> ExerciseLedger | None:
    """The ledger bound to this process, if the control runtime created one."""
    return _ACTIVE_LEDGER
