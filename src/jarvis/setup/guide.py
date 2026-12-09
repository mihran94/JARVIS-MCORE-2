"""The guided setup: what is ready, what is missing and the exact next command.

A first run should not be a wall of options. The guide reads the **live** state of
this installation and answers three questions for every step:

* what is the state - done, pending or blocked;
* why is it in that state, in one sentence;
* what is the exact command that moves it forward.

Every step is derived from a fact that was actually measured. Nothing here is
asserted: the workspace is checked, the credential store is asked whether a value
exists, the spending cap is read, the local runtime is asked on the loopback
interface. A step that cannot be measured is reported as unknown rather than as
done.

The guide never performs a setup action and never spends anything. It reads.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.clock import now

#: The states a setup step can be in.
DONE = 'done'
PENDING = 'pending'
BLOCKED = 'blocked'
UNKNOWN = 'unknown'


@dataclass(frozen=True)
class SetupStep:
    """One step of the guided setup."""

    step_id: str
    title: str
    status: str
    detail: str
    #: The exact command the owner runs to move this step forward. Empty when the
    #: step needs no action.
    next_command: str = ''
    #: Why the step is in this state, in the owner's words.
    why: str = ''
    #: The facts the state was derived from.
    evidence: dict[str, Any] = field(default_factory=dict)

    @property
    def needs_action(self) -> bool:
        return self.status in (PENDING, BLOCKED)

    def as_dict(self) -> dict[str, Any]:
        return {
            'step_id': self.step_id,
            'title': self.title,
            'status': self.status,
            'detail': self.detail,
            'next_command': self.next_command,
            'why': self.why,
            'needs_action': self.needs_action,
            'evidence': dict(self.evidence),
        }


class SetupGuide:
    """Builds the guided setup from the running installation."""

    def __init__(self, app: Any, *, project_root: Path | None = None):
        self.app = app
        self.project_root = Path(project_root) if project_root else Path(app.root)

    # --------------------------------------------------------------------- steps
    def steps(self) -> list[SetupStep]:
        """Every setup step, in the order the owner works through them."""
        return [
            self._workspace_step(),
            self._local_runtime_step(),
            self._credential_step(),
            self._authorisation_step(),
            self._spending_cap_step(),
            self._hud_step(),
            self._desktop_dependency_step(),
        ]

    def _workspace_step(self) -> SetupStep:
        """The data root and the workspace must be usable before anything else."""
        root = Path(self.app.root)
        workspace = Path(self.app.workspace)
        writable = os.access(root, os.W_OK) and os.access(workspace, os.W_OK)
        present = root.is_dir() and workspace.is_dir()
        if present and writable:
            status, detail = DONE, 'The data root and the workspace exist and are writable.'
        elif present:
            status, detail = BLOCKED, 'The data root or the workspace is not writable.'
        else:
            status, detail = BLOCKED, 'The data root or the workspace is missing.'
        return SetupStep(
            step_id='workspace',
            title='Data root and workspace',
            status=status,
            detail=detail,
            next_command='' if status == DONE else f'check the folder {root}',
            why='Every task, memory and mission is stored here, so nothing else can work first.',
            evidence={
                'data_root': str(root),
                'workspace': str(workspace),
                'exists': present,
                'writable': writable,
            },
        )

    def _local_runtime_step(self) -> SetupStep:
        """The local model runtime is the one free path, so it is checked first."""
        from ..offline.ollama import LoopbackHttpTransport, OllamaAdapter

        host = '127.0.0.1'
        port = 11434
        try:
            adapter = OllamaAdapter(
                host=host,
                port=port,
                enabled=True,
                transport=LoopbackHttpTransport(host=host, port=port, timeout=2.0),
            )
            report = adapter.status()
        except Exception as exc:  # noqa: BLE001 - an absent runtime is the answer
            report = {'available': False, 'detail': f'{type(exc).__name__}', 'models': []}
        models = list(report.get('models') or [])
        if report.get('available') and models:
            status = DONE
            detail = f'The local model runtime answered and holds {len(models)} model(s).'
            command = ''
        elif report.get('available'):
            status = PENDING
            detail = 'The local model runtime answered but holds no model yet.'
            command = 'ollama list   (then: ollama pull <model> after you choose one)'
        else:
            status = PENDING
            detail = 'The local model runtime did not answer on the loopback interface.'
            command = 'ollama serve   (in a second CMD window, on your own machine)'
        return SetupStep(
            step_id='local_runtime',
            title='Local model runtime (the zero-cost path)',
            status=status,
            detail=detail,
            next_command=command,
            why=(
                'A local model is the only provider path that cannot incur a charge, so it '
                'is the one that works with the spending cap at zero.'
            ),
            evidence={
                'host': host,
                'port': port,
                'available': bool(report.get('available')),
                'models': models,
                'detail': report.get('detail', ''),
            },
        )

    def _credential_step(self) -> SetupStep:
        """Is a credential present for the primary provider?"""
        settings = self.app.provider_settings
        rows = {row.provider_id: row for row in settings.all()}
        primary = next(
            (row for row in rows.values() if row.provider_id == 'gemini_live'),
            None,
        )
        if primary is None:
            return SetupStep(
                step_id='credential',
                title='Provider credential',
                status=UNKNOWN,
                detail='The primary voice provider is not registered in this build.',
                why='A credential is entered locally and never leaves the machine.',
                evidence={},
            )
        if primary.credential_present:
            status, detail, command = DONE, 'A credential is present for the primary provider.', ''
        else:
            status = PENDING
            detail = 'No credential is stored for the primary provider.'
            command = 'jarvis credential set gemini_live'
        return SetupStep(
            step_id='credential',
            title='Provider credential',
            status=status,
            detail=detail,
            next_command=command,
            why=(
                'The credential is entered in a hidden prompt, stored in an owner-private '
                'file and never echoed, logged or put in a URL.'
            ),
            evidence={
                'provider_id': primary.provider_id,
                'credential': 'present' if primary.credential_present else 'missing',
            },
        )

    def _authorisation_step(self) -> SetupStep:
        """Has the owner enabled the provider, and is there a transport?"""
        settings = self.app.provider_settings
        rows = {row.provider_id: row for row in settings.all()}
        primary = rows.get('gemini_live')
        if primary is None:
            return SetupStep(
                step_id='authorisation',
                title='Owner authorisation',
                status=UNKNOWN,
                detail='The primary voice provider is not registered in this build.',
                why='Nothing is sent anywhere until the owner enables it.',
                evidence={},
            )
        if primary.owner_enabled:
            status = DONE
            detail = 'The owner has enabled the primary provider.'
            command = ''
        else:
            status = PENDING
            detail = 'The owner has not enabled the primary provider.'
            command = 'enable it in Settings > Providers in the HUD'
        return SetupStep(
            step_id='authorisation',
            title='Owner authorisation',
            status=status,
            detail=detail,
            next_command=command,
            why=(
                'A key alone does not authorise a call. The owner switch is what permits '
                'data to leave this machine, and it is separate for every provider.'
            ),
            evidence={
                'provider_id': primary.provider_id,
                'owner_enabled': primary.owner_enabled,
                'transport_available': primary.transport_available,
            },
        )

    def _spending_cap_step(self) -> SetupStep:
        """The spending cap is the last thing between a key and an invoice."""
        settings = self.app.provider_settings
        rows = {row.provider_id: row for row in settings.all()}
        billable = [row for row in rows.values() if row.can_incur_charges]
        capped = [row for row in billable if row.spending_cap > 0.0]
        free = [row for row in rows.values() if not row.can_incur_charges]
        if capped:
            status = DONE
            detail = (
                f'{len(capped)} billable provider(s) have a cap above zero, so a paid '
                'request is now possible.'
            )
            command = ''
        else:
            status = BLOCKED
            detail = (
                'The spending cap is zero, so every billable provider is refused before '
                'anything is sent.'
            )
            command = 'decide the cap in Settings > Providers in the HUD, then raise it there'
        return SetupStep(
            step_id='spending_cap',
            title='Spending cap',
            status=status,
            detail=detail,
            next_command=command,
            why=(
                'A key or a subscription does not make a request free. The cap stays at '
                'zero until the owner chooses otherwise. Free right now: '
                + (', '.join(row.provider_id for row in free) or 'none')
                + '.'
            ),
            evidence={
                'billable_providers': [row.provider_id for row in billable],
                'capped_providers': [row.provider_id for row in capped],
                'zero_cost_providers': [row.provider_id for row in free],
            },
        )

    def _hud_step(self) -> SetupStep:
        """Is the HUD built and served?"""
        from ..api.server import hud_dist_path

        index = hud_dist_path() / 'index.html'
        if index.is_file():
            status, detail, command = DONE, 'The HUD is built and is served by the local API.', ''
        else:
            status = PENDING
            detail = 'The HUD has not been built, so the API runs without it.'
            command = r'cd apps\hud && npm install && npm run build'
        return SetupStep(
            step_id='hud',
            title='M-CORE HUD',
            status=status,
            detail=detail,
            next_command=command,
            why='The HUD is where the owner approves, denies, stops and watches the work.',
            evidence={'index': str(index), 'built': index.is_file()},
        )

    def _desktop_dependency_step(self) -> SetupStep:
        """Desktop control needs one Windows component. The check is read-only."""
        from .desktop import probe

        report = probe()
        if not report.get('applicable'):
            return SetupStep(
                step_id='desktop_dependency',
                title='Windows desktop dependency',
                status=UNKNOWN,
                detail='This is not a Windows host, so the desktop dependency was not checked.',
                next_command='python scripts/windows_dependency_probe.py   (on your Windows PC)',
                why=(
                    'The check needs Windows. It is read-only, and this guide never installs '
                    'anything.'
                ),
                evidence=dict(report),
            )
        present = bool(report.get('mfc_present'))
        status = DONE if present else PENDING
        detail = (
            'The Windows desktop runtime is present.'
            if present
            else 'The Windows desktop runtime is missing, so live desktop control is unavailable.'
        )
        return SetupStep(
            step_id='desktop_dependency',
            title='Windows desktop dependency',
            status=status,
            detail=detail,
            next_command='' if present else 'python scripts/windows_dependency_probe.py',
            why=(
                'Only the read-only probe runs here. Nothing is installed by this guide.'
            ),
            evidence=dict(report),
        )

    # -------------------------------------------------------------------- report
    def report(self) -> dict[str, Any]:
        """The whole guide as one report."""
        steps = self.steps()
        outstanding = [step for step in steps if step.needs_action]
        return {
            'generated_at': now(),
            'steps': [step.as_dict() for step in steps],
            'counts': {
                'total': len(steps),
                'done': sum(1 for step in steps if step.status == DONE),
                'pending': sum(1 for step in steps if step.status == PENDING),
                'blocked': sum(1 for step in steps if step.status == BLOCKED),
                'unknown': sum(1 for step in steps if step.status == UNKNOWN),
            },
            'ready': not outstanding,
            'outstanding': [step.step_id for step in outstanding],
            'note': (
                'Every state was measured on this machine just now. This guide reads; '
                'it never installs, downloads or spends anything.'
            ),
        }


__all__ = ['BLOCKED', 'DONE', 'PENDING', 'UNKNOWN', 'SetupGuide', 'SetupStep']
