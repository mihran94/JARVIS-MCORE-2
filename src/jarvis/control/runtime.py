"""The control runtime: adapters, sessions and the guarded execution path.

The service performs the whole guarded sequence for one action, in this order:

1. session scope (app, origin, operation category, action budget, lease);
2. a fresh observation of the target;
3. the scope check again, now against that observation (freshness, identity, focus,
   process, window handle, DPI);
4. the adapter performs the action;
5. the session budget is consumed.

Any failure releases the adapter's held keys and buttons.
"""

from __future__ import annotations

import contextlib
import shutil
import time
from pathlib import Path
from typing import Any

from ..core.errors import Refused, UncertainEffect
from ..core.ids import new_id
from .adapters.base import DesktopAdapter
from .adapters.simulator import SimulatorAdapter
from .commands import CommandBroker
from .downloads import DownloadBroker
from .exercises import EVIDENCE_LIVE_APPLICATION, ExerciseLedger, bind_ledger
from .models import ActionOutcome, ControlAction, ControlTarget, Observation
from .session import ControlSessionManager


class ControlRuntime:
    """Holds the adapters and the session manager for one process."""

    def __init__(
        self,
        *,
        sessions: ControlSessionManager | None = None,
        adapters: dict[str, DesktopAdapter] | None = None,
        default_adapter: str = 'simulator',
        storage: Path | None = None,
        workspace: Path | None = None,
        command_runner: Any = None,
        download_transport: Any = None,
        exercise_ledger: ExerciseLedger | None = None,
    ) -> None:
        self.sessions = sessions or ControlSessionManager()
        self._adapters: dict[str, DesktopAdapter] = dict(adapters or {})
        self.default_adapter_id = default_adapter
        if default_adapter not in self._adapters:
            self._adapters[default_adapter] = SimulatorAdapter()
        self.storage = Path(storage) if storage else None
        # The owner's approved workspace. A capture belongs inside it: the policy
        # engine's permitted root covers it, so the audit trail can point at the
        # file and the owner can find it.
        self.workspace = Path(workspace) if workspace else self.storage
        # The ledger is what makes the compatibility matrix honest: an application
        # is only 'supported' when an adapter was really exercised against it.
        self.exercises = exercise_ledger or ExerciseLedger(
            self.storage / 'exercises.json' if self.storage else None
        )
        bind_ledger(self.exercises)
        # The command runner is disabled and the download transport is disabled by
        # default, so nothing is executed and no socket is opened unless the owner
        # wires an authorised one in.
        self.commands = CommandBroker(runner=command_runner)
        self.downloads = DownloadBroker(transport=download_transport)

    def register(self, adapter: DesktopAdapter) -> None:
        self._adapters[adapter.adapter_id] = adapter

    def adapter(self, adapter_id: str | None = None) -> DesktopAdapter:
        self.sessions.require_enabled()
        return self._registered_adapter(adapter_id)

    def _registered_adapter(self, adapter_id: str | None = None) -> DesktopAdapter:
        key = adapter_id or self.default_adapter_id
        if key not in self._adapters:
            raise Refused(f'Unknown control adapter {key!r}; registered: {", ".join(sorted(self._adapters))}')
        return self._adapters[key]

    def set_enabled(self, enabled: bool) -> None:
        self.sessions.set_enabled(enabled)
        if not enabled:
            for adapter in self._adapters.values():
                with contextlib.suppress(Exception):
                    adapter.release_all()

    def adapters(self) -> dict[str, DesktopAdapter]:
        return dict(self._adapters)

    def execute(
        self,
        action: ControlAction,
        *,
        adapter_id: str | None = None,
        observation: Observation | None = None,
        perform: Any = None,
    ) -> ActionOutcome:
        """Run one guarded action through the control service."""
        return ControlService(self).execute(
            action, adapter_id=adapter_id, observation=observation, perform=perform
        )

    def emergency_stop(self, *, actor: str = 'owner') -> dict[str, Any]:
        """Stop every adapter, end the session and release the lease."""
        return ControlService(self).emergency_stop(actor=actor)

    def release_all(self, *, adapter_id: str | None = None) -> None:
        """Release every pressed key and mouse button on one adapter."""
        ControlService(self).release_all(adapter_id=adapter_id)

    def capability_report(self) -> dict[str, Any]:
        """The honest report for the whole control engine."""
        from .compatibility import capability_report

        return capability_report(self)

    def store_capture(self, record: dict[str, Any]) -> dict[str, Any]:
        """Keep a capture in the approved workspace and describe it.

        The adapter writes the image into its own storage, because the adapter
        knows how to capture. The file belongs to the owner, so it is moved into
        the approved workspace, inside the permitted root, and the digest is
        recomputed from the bytes that are actually kept.
        """
        source = Path(str(record.get('path') or ''))
        if not source.is_file():
            raise Refused('The capture produced no file to keep', code='capture_missing')
        if self.workspace is None:
            return dict(record)
        from ..core.hashing import digest_bytes
        from ..core.paths import assert_within

        directory = assert_within(self.workspace, self.workspace / 'captures')
        directory.mkdir(parents=True, exist_ok=True)
        destination = assert_within(self.workspace, directory / source.name)
        # Exclusive creation protects an existing owner file even if an adapter
        # unexpectedly reuses a filename.
        with source.open('rb') as image, destination.open('xb') as output:
            shutil.copyfileobj(image, output)
        source.unlink()
        payload = destination.read_bytes()
        return {
            'path': str(destination),
            'name': destination.name,
            'sha256': digest_bytes(payload),
            'bytes': len(payload),
            'width': record.get('width'),
            'height': record.get('height'),
            'method': record.get('method'),
            'occluded_supported': bool(record.get('occluded_supported', False)),
            'note': str(record.get('note') or ''),
        }

    def record_exercise(self, action: ControlAction, adapter: DesktopAdapter) -> None:
        """Record that an adapter was really exercised against an application.

        The kind of exercise decides how much it proves: the simulator proves the
        plumbing, an isolated browser proves the DOM adapter, and only a run against
        the owner's own installed application may make it 'supported'.
        """
        kind = getattr(adapter, 'evidence_kind', EVIDENCE_LIVE_APPLICATION)
        self.exercises.record(
            app_id=action.target.app_id,
            adapter_id=adapter.adapter_id,
            adapter_version=getattr(adapter, 'adapter_version', None),
            kind=kind,
            action=action.kind.value,
            detail=f'{adapter.adapter_id} performed {action.kind.value} against {action.target.app_id}',
        )


class ControlService:
    """Executes one typed control action under the session and observation guards."""

    def __init__(self, runtime: ControlRuntime) -> None:
        self.runtime = runtime

    def observe(self, target: ControlTarget, *, adapter_id: str | None = None) -> Observation:
        adapter = self.runtime.adapter(adapter_id)
        return adapter.observe(target)

    def execute(
        self,
        action: ControlAction,
        *,
        adapter_id: str | None = None,
        observation: Observation | None = None,
        perform: Any = None,
    ) -> ActionOutcome:
        """Run one guarded action.

        The perform argument replaces the adapter own perform step while
        keeping every guard: the session scope, the fresh observation, the window
        identity, the foreground check and the action budget are all applied
        exactly as they are for an ordinary action. It exists for an action that
        needs an input method the adapter does not implement for every target,
        such as writing text into one bound control instead of typing at the caret.
        """
        adapter = self.runtime.adapter(adapter_id)

        binding = self.runtime.sessions.lease.binding

        # First pass: session scope only, before a fresh observation is taken.
        decision = self.runtime.sessions.check_action(action, require_observation=False)
        if not decision.granted:
            return ActionOutcome(
                ok=False, error_code=decision.reason, detail='the action is outside the approved control scope'
            )

        if observation is None:
            try:
                observation = adapter.observe(action.target)
            except Exception as exc:
                return ActionOutcome(
                    ok=False, error_code='observation_failed', detail=f'{type(exc).__name__}: {exc}'
                )

        # Second pass: the same scope, now against the fresh observation.
        decision = self.runtime.sessions.check_action(action, observation=observation)
        if not decision.granted:
            return ActionOutcome(
                ok=False,
                error_code=decision.reason,
                detail='the fresh observation does not match the approved target',
            )

        if self.runtime.sessions.lease.binding is not binding:
            return ActionOutcome(
                ok=False, error_code='control_lease_changed', detail='the original control lease ended',
            )

        try:
            outcome = (
                adapter.perform(action, observation) if perform is None else perform(action, observation)
            )
        except UncertainEffect as exc:
            # An effect that may already have happened is uncertain, never a
            # clean failure. It is never replayed.
            adapter.release_all()
            return ActionOutcome(
                ok=False, error_code='uncertain_effect', detail=str(exc), released=True
            )
        except Refused as exc:
            # A refusal keeps its own code, so the reason stays machine-readable.
            adapter.release_all()
            return ActionOutcome(
                ok=False, error_code=exc.code, detail=str(exc), released=True
            )
        except Exception as exc:
            adapter.release_all()
            return ActionOutcome(
                ok=False, error_code='adapter_failed', detail=f'{type(exc).__name__}: {exc}', released=True
            )

        if self.runtime.sessions.lease.binding is not binding:
            return ActionOutcome(
                ok=False, error_code='uncertain_effect',
                detail='the control lease ended during dispatch; inspect the target before taking another action',
            )

        if outcome.ok:
            self.runtime.sessions.consume_action(action)
            self.runtime.sessions.note_success(action)
            self.runtime.record_exercise(action, adapter)
        else:
            self.runtime.sessions.note_error(outcome.error_code or 'action_failed')
            if outcome.error_code == 'owner_intervened':
                adapter.release_all()
        return outcome

    def release_all(self, *, adapter_id: str | None = None) -> None:
        with contextlib.suppress(Refused):
            self.runtime._registered_adapter(adapter_id).release_all()

    def emergency_stop(self, *, actor: str = 'owner') -> dict[str, Any]:
        """Stop every adapter, end the session and release the lease."""
        session = self.runtime.sessions.stop(reason=f'emergency_stop_by_{actor}')
        for adapter in self.runtime.adapters().values():
            with contextlib.suppress(Exception):
                adapter.release_all()
        return {
            'stopped': True,
            'session': session.model_dump(mode='json') if session else None,
            'released_adapters': sorted(self.runtime.adapters()),
            'at': time.time(),
        }


def build_default_runtime(
    *, storage: Path | None = None, workspace: Path | None = None
) -> ControlRuntime:
    """Runtime with the simulator always available and the real adapters when present.

    The default adapter is always the simulator. A plan can never silently select the
    owner's real mouse and keyboard: real-desktop control requires an explicit
    ``adapter_id`` in the action arguments.

    The simulator is seeded with one clearly labelled window so that the control path
    can be exercised end to end without touching a real desktop. Its title is prefixed
    ``[Simulated]`` and its application id is ``notepad``, so it can be selected in the
    HUD's approval chips. It is a simulation only: it proves the plumbing, and it is
    never a substitute for an owner-observed run against the real application.
    """
    runtime = ControlRuntime(storage=storage, workspace=workspace)
    simulator = SimulatorAdapter()
    simulator.add_window(
        app_id='notepad',
        title='[Simulated] Untitled - Notepad',
        process_name='notepad.exe',
    )
    runtime.register(simulator)
    try:
        from .adapters.windows import WindowsAdapter

        runtime.register(WindowsAdapter())
    except Exception:
        pass
    try:
        from .adapters.browser import BROWSER_ENGINE_SPECS, BrowserAdapter

        # One adapter per supported engine. Each engine probes its own
        # availability and refuses to launch when it is not installed, so a missing
        # browser is reported instead of silently substituted.
        runtime.register(BrowserAdapter(engine='chromium'))
        for spec in BROWSER_ENGINE_SPECS:
            if spec.engine == 'chromium':
                continue
            runtime.register(
                BrowserAdapter(engine=spec.engine, adapter_id=f'browser.{spec.engine}')
            )
    except Exception:
        pass
    try:
        from .adapters.screen import ScreenAdapter

        runtime.register(ScreenAdapter(storage=storage))
    except Exception:
        pass
    return runtime


def new_target_id() -> str:
    return new_id('tgt')
