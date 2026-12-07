"""The honest compatibility matrix and the control engine's capability report.

Coverage is a goal, not a guarantee. Every application is classified
``supported``, ``limited``, ``blocked`` or ``not_tested``, and every
classification carries the evidence that produced it. An application is only
``supported`` when an adapter was really exercised against it: a reviewed adapter
existing is not evidence that it works, and a simulated exercise proves the plumbing,
never the application.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .applications import APPLICATION_ADAPTERS, ApplicationAdapter
from .exercises import ExerciseLedger, active_ledger
from .inventory import AppInfo, build_inventory, classify_declared_application

if TYPE_CHECKING:
    from .runtime import ControlRuntime


def capability_matrix(
    *,
    ledger: ExerciseLedger | None = None,
    include_registry: bool = True,
) -> list[dict[str, Any]]:
    """One row per known application, with the evidence behind its status."""
    if ledger is None:
        ledger = active_ledger()
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for app in build_inventory(include_registry=include_registry, ledger=ledger):
        seen.add(app.app_id)
        rows.append(_inventory_row(app, ledger))
    # A declared application that is not installed on this machine still belongs
    # in the register. The ledger knows what was really exercised against it,
    # and a row that says nothing would hide that evidence.
    for adapter in APPLICATION_ADAPTERS.values():
        if adapter.app_id in seen:
            continue
        seen.add(adapter.app_id)
        rows.append(_declared_row(adapter, ledger))
    return rows


def _inventory_row(app: AppInfo, ledger: ExerciseLedger | None) -> dict[str, Any]:
    """The register row of an application this machine knows about."""
    record = ledger.latest(app.app_id) if ledger is not None else None
    return {
        'app_id': app.app_id,
        'name': app.name,
        'installed': app.installed,
        # The app version, as measured on this machine.
        'app_version': app.version,
        'capability_status': app.capability_status,
        'adapter_available': app.adapter_available,
        # The adapter version that was really exercised, if any.
        'adapter_version': record.adapter_version if record else None,
        # The actions that were really exercised, and when.
        'tested_actions': ledger.actions_for(app.app_id) if ledger is not None else [],
        # The declared workflows that were really exercised.
        'tested_workflows': ledger.workflows_for(app.app_id) if ledger is not None else [],
        'last_exercised_at': record.exercised_at if record else None,
        # What this application may not be used for.
        'limits': app.note,
        'note': app.note,
        'source': app.source,
        'evidence': app.evidence.model_dump(mode='json') if app.evidence else None,
    }


def _declared_row(adapter: ApplicationAdapter, ledger: ExerciseLedger | None) -> dict[str, Any]:
    """The register row of a declared application that is not installed here.

    The status is never upgraded by a simulated or isolated exercise: only a
    live run against the owner's own application may say supported.
    """
    record = ledger.latest(adapter.app_id) if ledger is not None else None
    # The status comes from the inventory's own vocabulary: a restricted
    # application stays restricted, and a simulated exercise never says supported.
    status, note, evidence = classify_declared_application(
        adapter.app_id, adapter.name, ledger=ledger
    )
    return {
        'app_id': adapter.app_id,
        'name': adapter.name,
        'installed': False,
        'app_version': None,
        'capability_status': status,
        'adapter_available': True,
        'adapter_version': record.adapter_version if record else None,
        'tested_actions': ledger.actions_for(adapter.app_id) if ledger is not None else [],
        'tested_workflows': ledger.workflows_for(adapter.app_id) if ledger is not None else [],
        'last_exercised_at': record.exercised_at if record else None,
        'limits': adapter.notes,
        'note': note,
        'source': 'declared_adapter',
        'evidence': evidence.model_dump(mode='json'),
    }


def browser_engine_matrix(probe: Any = None) -> list[dict[str, Any]]:
    """One row per supported browser engine, with its availability evidence."""
    from .adapters.browser import BROWSER_ENGINE_SPECS, BrowserEngineProbe

    probe = probe or BrowserEngineProbe()
    rows: list[dict[str, Any]] = []
    for spec in BROWSER_ENGINE_SPECS:
        availability = probe.probe(spec.engine)
        rows.append(
            {
                'engine': spec.engine,
                'label': spec.label,
                'app_id': spec.app_id,
                'browser_type': spec.browser_type,
                'channel': spec.channel,
                'install': spec.install,
                'available': availability.available,
                'detail': availability.detail,
                'evidence': availability.evidence,
                'source': availability.source,
                'note': spec.note,
            }
        )
    return rows


def capability_report(runtime: ControlRuntime | None = None) -> dict[str, Any]:
    """What the control engine can actually do, right now, on this machine.

    The report never claims more than it can show: an adapter that is not installed,
    a command runner that is not authorised and a download transport that is disabled
    are all reported as such.
    """
    if runtime is None:
        from .exercises import active_ledger, bind_ledger
        from .runtime import build_default_runtime

        # A default runtime binds its own ledger; the previous binding is restored
        # so that asking for a report never changes what a running engine believes.
        previous = active_ledger()
        runtime = build_default_runtime()
        if previous is not None:
            bind_ledger(previous)

    adapters: dict[str, Any] = {}
    for key, adapter in sorted(runtime.adapters().items()):
        status = adapter.capability_status()
        adapters[key] = {
            'available': status.available,
            'detail': status.detail,
            'features': status.features,
        }

    session = runtime.sessions.current()
    applications = capability_matrix(ledger=runtime.exercises)
    counts: dict[str, int] = {}
    for row in applications:
        counts[row['capability_status']] = counts.get(row['capability_status'], 0) + 1

    probe = None
    for adapter in runtime.adapters().values():
        candidate = getattr(adapter, 'probe', None)
        if candidate is not None:
            probe = candidate
            break

    commands = runtime.commands
    allowed = [
        {
            'program': item.program,
            'summary': item.summary,
            'policy': item.policy.value,
            'min_args': item.min_args,
            'max_args': item.max_args,
        }
        for item in commands.allowed_commands()
    ]

    return {
        'default_adapter': runtime.default_adapter_id,
        'adapters': adapters,
        'session': session.model_dump(mode='json') if session else None,
        'controller_on': bool(session and session.state == 'active'),
        'browsers': {'engines': browser_engine_matrix(probe=probe)},
        'command_broker': {
            'available': commands.available(),
            'runner': commands.runner.runner_id,
            'scope_app_id': 'jarvis.machine',
            'commands': allowed,
        },
        'downloads': {
            'available': runtime.downloads.available(),
            'transport': runtime.downloads.transport_id(),
        },
        'applications': applications,
        'application_counts': counts,
        'note': (
            'A capability is reported as supported only when an adapter was really '
            'exercised against it; a simulated or isolated exercise proves the '
            'plumbing, never the application.'
        ),
    }
