"""The mobile companion service.

This is the surface a paired phone uses. It can read task state, ask for a task to
be created and ask the owner to approve an action. It can never approve an
action itself: the approval path is not reachable from this module at all, and a
device request only creates a *request* for the owner to action in the main app.

Every call authenticates the device first and then checks the scope the owner
granted at pairing time.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from ..core.clock import now
from ..core.errors import NotFound, Refused
from ..core.redaction import redact
from .models import DeviceStatus, MobileScope, MobileTaskView, PairedDevice
from .pairing import PairingService
from .store import MobileStore
from .transport import TransportPolicy, transport_policy

MAX_GOAL_CHARS = 2000


class TaskOrchestrator(Protocol):
    """The part of the orchestrator the companion is allowed to use."""

    def submit(self, goal: str, *, locale: str = 'en', source: str = 'text') -> dict[str, Any]: ...

    def get_task(self, task_id: str) -> dict[str, Any]: ...

    def status(self) -> dict[str, Any]: ...


class AuditSink(Protocol):
    """The append-only audit log, used as it is and never re-implemented."""

    def append(
        self,
        *,
        event: str,
        actor: str = 'system',
        task_id: str | None = None,
        action_id: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> int: ...


class MobileCompanion:
    """The companion surface used by a paired device."""

    def __init__(
        self,
        *,
        store: MobileStore,
        pairing: PairingService,
        orchestrator: TaskOrchestrator | None = None,
        audit: AuditSink | None = None,
        clock: Callable[[], float] = now,
        policy: TransportPolicy | None = None,
    ) -> None:
        self.store = store
        self.pairing = pairing
        self.orchestrator = orchestrator
        self.audit = audit
        self.clock = clock
        self.policy = policy if policy is not None else transport_policy()

    # ------------------------------------------------------------------ internals
    def _authenticate(self, device_id: str, token: str, scope: MobileScope) -> PairedDevice:
        """Authenticate the device and check the scope it was granted."""
        device = self.pairing.authenticate(device_id, token)
        if not device.has_scope(scope):
            raise Refused(
                f'the device was not granted the {scope.value} scope',
                code='scope_not_granted',
            )
        return device

    def _require_orchestrator(self) -> TaskOrchestrator:
        if self.orchestrator is None:
            raise Refused('the mobile companion is not connected to the task orchestrator')
        return self.orchestrator

    def _project(self, task_id: str) -> MobileTaskView:
        """Build the redacted task view a device is allowed to see."""
        data = self._require_orchestrator().get_task(task_id)
        task = dict(data.get('task') or {})
        actions = []
        for action in data.get('actions') or []:
            actions.append(
                {
                    'action_id': action.get('action_id'),
                    'tool_id': action.get('tool_id'),
                    'risk': action.get('risk'),
                    'status': action.get('status'),
                    'effects': list(action.get('effects') or []),
                }
            )
        return MobileTaskView(
            task_id=str(task.get('task_id', task_id)),
            goal=str(task.get('goal', '')),
            status=str(task.get('status', 'UNKNOWN')),
            created_at=float(task.get('created_at', 0.0)),
            updated_at=float(task.get('updated_at', 0.0)),
            error_code=task.get('error_code'),
            actions=actions,
        )

    def _audit(self, event: str, *, actor: str, task_id: str | None = None, action_id: str | None = None,
               decision: str | None = None, reason: str | None = None,
               metadata: dict[str, Any] | None = None) -> None:
        if self.audit is None:
            return
        self.audit.append(
            event=event,
            actor=actor,
            task_id=task_id,
            action_id=action_id,
            decision=decision,
            reason=reason,
            metadata=metadata,
        )

    # --------------------------------------------------------------------- reads
    def device_status(self, device_id: str, token: str) -> dict[str, Any]:
        """The device's own status and the scopes it holds."""
        device = self.pairing.authenticate(device_id, token)
        return {
            'device': device.describe(),
            'transport': self.policy.describe(),
            'server_time': self.clock(),
        }

    def list_tasks(self, device_id: str, token: str) -> dict[str, Any]:
        """The task list, as a redacted projection."""
        self._authenticate(device_id, token, MobileScope.READ_TASKS)
        status = self._require_orchestrator().status()
        tasks = [
            {
                'task_id': item.get('task_id'),
                'goal': item.get('goal'),
                'status': item.get('status'),
                'created_at': item.get('created_at'),
                'updated_at': item.get('updated_at'),
                'error_code': item.get('error_code'),
            }
            for item in status.get('tasks', [])
        ]
        return {'tasks': redact(tasks), 'server_time': self.clock()}

    def task_status(self, device_id: str, token: str, task_id: str) -> dict[str, Any]:
        """The state of one task."""
        self._authenticate(device_id, token, MobileScope.READ_TASKS)
        view = self._project(task_id)
        return {'task': redact(view.model_dump(mode='json')), 'server_time': self.clock()}

    # -------------------------------------------------------------------- writes
    def request_task(self, device_id: str, token: str, goal: str) -> dict[str, Any]:
        """Ask for a task to be created.

        The task goes through the normal policy, the normal approval flow and the
        normal broker. The device never gets to bypass any of them.
        """
        device = self._authenticate(device_id, token, MobileScope.REQUEST_TASK)
        text = str(goal).strip()
        if not text:
            raise Refused('a goal is required')
        if len(text) > MAX_GOAL_CHARS:
            raise Refused(f'the goal exceeds {MAX_GOAL_CHARS} characters')
        result = self._require_orchestrator().submit(text, locale='en', source='api')
        task = result.get('task') or {}
        task_id = str(task.get('task_id', ''))
        self._audit(
            'mobile_task_requested',
            actor=f'mobile:{device.device_id}',
            task_id=task_id,
            decision='allow',
            reason='device_request',
            metadata={'scopes': [scope.value for scope in device.scopes]},
        )
        return {
            'task_id': task_id,
            'status': task.get('status'),
            'awaiting_owner_approval': task.get('status') == 'WAITING_APPROVAL',
            'server_time': self.clock(),
        }

    def request_approval(self, device_id: str, token: str, task_id: str, action_id: str) -> dict[str, Any]:
        """Ask the owner to approve an action.

        This records a request. It never approves: the owner approves in the main
        application, exactly as for any other task.
        """
        device = self._authenticate(device_id, token, MobileScope.REQUEST_APPROVAL)
        view = self._project(task_id)
        target = None
        for action in view.actions:
            if action.get('action_id') == action_id:
                target = action
                break
        if target is None:
            raise NotFound(f'Unknown action for this task: {action_id!r}')
        if target.get('status') != 'proposed':
            raise Refused(
                f'the action is {target.get("status")} and is not awaiting approval',
                code='action_not_pending',
            )
        self._audit(
            'mobile_approval_requested',
            actor=f'mobile:{device.device_id}',
            task_id=task_id,
            action_id=action_id,
            decision='owner_action_required',
            reason='device_request',
            metadata={'tool_id': target.get('tool_id')},
        )
        return {
            'task_id': task_id,
            'action_id': action_id,
            'approved': False,
            'status': 'owner_approval_required',
            'detail': (
                'the device asked for approval; only the owner can approve it, '
                'in the main application'
            ),
            'server_time': self.clock(),
        }

    # ------------------------------------------------------------------ reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest per-capability status of this companion."""
        return capability_report(self)


def capability_report(companion: MobileCompanion | None = None) -> dict[str, Any]:
    """The honest per-capability status of the companion.

    Without an instance the static facts are reported and the device counters
    are zero, because no companion is attached. With an instance the real
    device counters are reported.
    """
    devices = (
        companion.store.counts()
        if companion is not None
        else {status.value: 0 for status in DeviceStatus}
    )
    policy = companion.policy if companion is not None else transport_policy()
    attached = companion is not None and companion.orchestrator is not None
    return {
        'phase': 6,
        'status': 'available',
        'packaging': 'none',
        'transport': policy.describe(),
        'devices': devices,
        'scopes': [scope.value for scope in MobileScope],
        'features': {
            'pairing': 'available',
            'revocation': 'available',
            'remote_task_status': 'available' if attached else 'not_configured',
            'scoped_approvals': 'owner_only',
            'device_approvals': 'not_implemented',
        },
        'notes': [
            'A device can read task state and ask for work; it can never approve.',
            'Credentials are short lived and the owner can revoke a device at any time.',
            'No LAN or public exposure: the companion uses the loopback interface.',
            'No APK, installer or packaging exists.',
        ],
    }


def build_mobile_companion(
    db: Any,
    *,
    orchestrator: TaskOrchestrator | None = None,
    audit: AuditSink | None = None,
    owner_id: str = 'local-owner',
    clock: Callable[[], float] = now,
    policy: TransportPolicy | None = None,
) -> MobileCompanion:
    """Factory for the integrator: the companion over an existing database.

    The companion tables are created on first use. The orchestrator and the audit
    log are optional, and the companion reports itself as not_configured without
    them rather than pretending to work.
    """
    from .pairing import PairingService
    from .store import MobileStore

    store = MobileStore(db)
    pairing = PairingService(store, owner_id=owner_id, clock=clock)
    return MobileCompanion(
        store=store,
        pairing=pairing,
        orchestrator=orchestrator,
        audit=audit,
        clock=clock,
        policy=policy,
    )


__all__ = ['AuditSink', 'MobileCompanion', 'TaskOrchestrator', 'build_mobile_companion']
