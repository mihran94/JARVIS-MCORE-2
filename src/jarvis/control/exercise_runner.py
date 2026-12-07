"""Run the declared application workflows against the deterministic simulator.

A declared workflow is a promise, not evidence. The application adapters declare
the reusable operations each application offers, and every application stays
not_tested until one of them was really run against it.

This module runs those declared workflows against the simulator - the
deterministic fake desktop the rest of the test suite uses - through the same
guarded path every other control action takes, and records each run in the
exercise ledger.

What that proves is the plumbing: the typed action, the session scope, the
fresh observation, the action budget and the ledger all work, and the register
publishes a real row for the application - the app, the adapter and its
version, the actions and the workflows that were exercised, the date, the kind
of evidence and the limits.

What it does not prove is the application. A simulated run never turns an
application into supported: the register keeps it not_tested and names the kind
of exercise it has. Only a live run against the owner own installed
application may do that, and nothing here can fake one.

The run takes the exclusive desktop lease while it works, because the control
engine allows only one controller at a time. A session that was already open is
closed for the duration of the run, and the run closes its own session again.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .applications import APPLICATION_ADAPTERS, ApplicationAdapter, Workflow
from .exercises import EVIDENCE_SIMULATED, ExerciseLedger
from .models import CATEGORY_BY_KIND, ControlAction, ControlActionKind, ControlTarget
from .runtime import ControlService

if TYPE_CHECKING:
    from .adapters.simulator import SimulatorAdapter
    from .runtime import ControlRuntime

#: The loopback origin the browser workflows are exercised against.
#:
#: The simulator answers every action, so nothing is ever fetched. The origin is
#: loopback-only and fixed, so a run never depends on the moment, on the network
#: or on anything outside this machine.
EXERCISE_ORIGIN = 'http://127.0.0.1'
EXERCISE_URL = f'{EXERCISE_ORIGIN}/jm-core-exercise'

#: The typed desktop action each declared workflow drives.
#:
#: A workflow whose tool is a service tool - one that is not a desktop action -
#: is not exercised here: it has its own verified flow and its own approval
#: requirement, and pretending otherwise would be a false claim.
ACTION_BY_TOOL: dict[str, ControlActionKind] = {
    'control.click': ControlActionKind.CLICK,
    'control.type_text': ControlActionKind.TYPE_TEXT,
    'control.hotkey': ControlActionKind.HOTKEY,
    'control.key_press': ControlActionKind.KEY_PRESS,
    'control.browser_navigate': ControlActionKind.BROWSER_NAVIGATE,
    'control.browser_click': ControlActionKind.BROWSER_CLICK,
    'control.browser_type': ControlActionKind.BROWSER_TYPE,
    'control.browser_read': ControlActionKind.BROWSER_READ,
    'control.browser_submit': ControlActionKind.BROWSER_SUBMIT,
}

#: The fixed arguments each action is exercised with.
#:
#: They are the same every time, so a run is repeatable and the recorded
#: evidence never depends on the moment it was made.
SAMPLE_ARGUMENTS: dict[ControlActionKind, dict[str, Any]] = {
    ControlActionKind.CLICK: {'x': 10, 'y': 10},
    ControlActionKind.TYPE_TEXT: {'text': 'jarvis exercise'},
    ControlActionKind.KEY_PRESS: {'keys': ('enter',)},
    ControlActionKind.HOTKEY: {'keys': ('ctrl', 's')},
    ControlActionKind.BROWSER_NAVIGATE: {'url': EXERCISE_URL},
    ControlActionKind.BROWSER_CLICK: {'selector': '#field'},
    ControlActionKind.BROWSER_TYPE: {'selector': '#field', 'text': 'jarvis exercise'},
    ControlActionKind.BROWSER_READ: {'selector': '#result'},
    ControlActionKind.BROWSER_SUBMIT: {'selector': '#submit'},
}


@dataclass(frozen=True)
class WorkflowExercise:
    """What one declared workflow did when it was exercised against the simulator."""

    app_id: str
    workflow: str
    tool_id: str
    action: str
    exercised: bool
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return {
            'app_id': self.app_id,
            'workflow': self.workflow,
            'tool_id': self.tool_id,
            'action': self.action,
            'exercised': self.exercised,
            'detail': self.detail,
        }


def exercise_declared_workflows(
    runtime: ControlRuntime,
    *,
    app_ids: tuple[str, ...] | None = None,
    ledger: ExerciseLedger | None = None,
) -> list[WorkflowExercise]:
    """Exercise the declared workflows against the simulator and record the runs.

    Every successful run is recorded in the ledger as a simulated exercise: the
    application, the adapter and its version, the action, the workflow and the
    date. The register reads that ledger and keeps the application not_tested,
    because a simulated run proves the plumbing and never the application.
    """
    ledger = ledger if ledger is not None else runtime.exercises
    simulator: SimulatorAdapter = runtime.adapter('simulator')
    sessions = runtime.sessions
    declared = [
        adapter
        for adapter in APPLICATION_ADAPTERS.values()
        if app_ids is None or adapter.app_id in app_ids
    ]
    if not declared:
        return []

    categories: set[str] = set()
    for adapter in declared:
        for workflow in adapter.workflows:
            kind = ACTION_BY_TOOL.get(workflow.tool_id)
            if kind is not None:
                categories.add(str(CATEGORY_BY_KIND[kind]))
            categories.update(workflow.requires)

    # The run needs the exclusive desktop lease. Only one controller may drive
    # the desktop, so a session that is already open is closed first.
    if sessions.current() is not None:
        sessions.stop(reason='exercise_run_took_the_lease')
    sessions.start(
        allowed_apps=tuple(adapter.app_id for adapter in declared),
        allowed_origins=(EXERCISE_ORIGIN,),
        allowed_categories=tuple(sorted(categories)),
        ttl_seconds=300.0,
    )
    try:
        return [
            _exercise_one(runtime, simulator, ledger, adapter, workflow)
            for adapter in declared
            for workflow in adapter.workflows
        ]
    finally:
        sessions.stop(reason='exercise_run_finished')


def _exercise_one(
    runtime: ControlRuntime,
    simulator: SimulatorAdapter,
    ledger: ExerciseLedger,
    adapter: ApplicationAdapter,
    workflow: Workflow,
) -> WorkflowExercise:
    kind = ACTION_BY_TOOL.get(workflow.tool_id)
    if kind is None:
        return WorkflowExercise(
            app_id=adapter.app_id,
            workflow=workflow.name,
            tool_id=workflow.tool_id,
            action='',
            exercised=False,
            detail=(
                f'{workflow.tool_id} is not a desktop action: it has its own verified flow '
                'and its own approval, so this run does not exercise it'
            ),
        )

    window = _simulated_window(simulator, adapter.app_id, adapter.name)
    target = ControlTarget(
        target_id=window.target_id,
        app_id=adapter.app_id,
        kind='window',
        pid=window.pid,
        hwnd=window.hwnd,
        window_title=window.title,
        process_name=window.process_name,
        geometry=window.geometry,
        dpi_scale=window.dpi_scale,
        foreground=True,
    )
    action = ControlAction(kind=kind, target=target, **SAMPLE_ARGUMENTS.get(kind, {}))
    outcome = ControlService(runtime).execute(action, adapter_id=simulator.adapter_id)
    if not outcome.ok:
        return WorkflowExercise(
            app_id=adapter.app_id,
            workflow=workflow.name,
            tool_id=workflow.tool_id,
            action=kind.value,
            exercised=False,
            detail=f'the simulator refused it: {outcome.error_code}: {outcome.detail}',
        )

    ledger.record(
        app_id=adapter.app_id,
        adapter_id=simulator.adapter_id,
        adapter_version=getattr(simulator, 'adapter_version', None),
        kind=EVIDENCE_SIMULATED,
        action=kind.value,
        workflow=workflow.name,
        detail=(
            f'the deterministic simulator answered {workflow.name} for {adapter.app_id}; '
            'it proves the plumbing, never the application'
        ),
    )
    return WorkflowExercise(
        app_id=adapter.app_id,
        workflow=workflow.name,
        tool_id=workflow.tool_id,
        action=kind.value,
        exercised=True,
        detail=(
            f'the deterministic simulator answered {workflow.name} for {adapter.app_id}; '
            'it proves the plumbing, never the application'
        ),
    )


def _simulated_window(simulator: SimulatorAdapter, app_id: str, name: str) -> Any:
    """The simulated window of one application, created once and reused."""
    for window in simulator.windows:
        if window.app_id == app_id:
            return window
    return simulator.add_window(
        app_id=app_id,
        title=f'[Simulated] {name}',
        process_name=f'{app_id}.exe',
    )
