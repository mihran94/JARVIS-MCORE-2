"""The Computer Use SDK: one automation vocabulary over the existing control engine.

This is not a second automation system. Every observation reads the existing
adapters, and every action is a typed action that goes through the existing policy
gateway, the single-use approval, the exclusive desktop lease and the evidence
ledger. The SDK only adds the vocabulary that a computer-use agent, the mission
runner and the HUD use to drive what is already there.

The operations are:

    list_windows   get_active_window   inspect_window   capture_window
    get_ui_tree    find_element        ground_element   click            double_click
    type_text      press_keys          scroll           drag
    launch_app     focus_window        wait_for_element verify_result
    stop_execution

An observation is read-only, and one that touches a specific window needs an active
scoped session, so an unscoped caller cannot read another window's controls or
capture the screen. An action is a typed action: inside an active scoped session the
owner grant may cover a routine one, and anything else waits for an exact approval.
The SDK never executes an action behind the owner's back, and it never retries one.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.errors import Refused
from .grounding import ground
from .models import ControlAction, ControlActionKind, ControlTarget, Observation

#: Every operation the SDK exposes, in the order the blueprint lists them.
SDK_OPERATIONS: tuple[str, ...] = (
    'list_windows',
    'get_active_window',
    'inspect_window',
    'capture_window',
    'get_ui_tree',
    'read_visual_text',
    'find_element',
    'ground_element',
    'click',
    'double_click',
    'type_text',
    'press_keys',
    'scroll',
    'drag',
    'launch_app',
    'focus_window',
    'wait_for_element',
    'verify_result',
    'stop_execution',
)

#: The operations that read the screen or a window's controls.
OBSERVATION_OPERATIONS: frozenset[str] = frozenset(
    {
        'inspect_window',
        'capture_window',
        'get_ui_tree',
        'read_visual_text',
        'find_element',
        'ground_element',
        'wait_for_element',
        'verify_result',
    }
)

#: The operations that send input or change something.
ACTION_OPERATIONS: frozenset[str] = frozenset(
    {
        'click',
        'double_click',
        'type_text',
        'press_keys',
        'scroll',
        'drag',
        'launch_app',
        'focus_window',
    }
)


@dataclass
class LifecycleHooks:
    """The controlled lifecycle hooks around every operation.

    A hook never changes the outcome: it observes it. The engine calls the hook and
    then continues, so a hook cannot turn a refusal into a success.
    """

    on_initialize: Callable[[dict[str, Any]], None] | None = None
    on_observe: Callable[[dict[str, Any]], None] | None = None
    on_pre_action: Callable[[dict[str, Any]], None] | None = None
    on_post_action: Callable[[dict[str, Any]], None] | None = None
    on_recovery: Callable[[dict[str, Any]], None] | None = None
    on_cancel: Callable[[dict[str, Any]], None] | None = None


class ComputerUseEngine:
    """The computer-use surface over the control engine."""

    def __init__(
        self,
        runtime: Any,
        *,
        adapter_id: str = 'windows',
        orchestrator: Any = None,
        hooks: LifecycleHooks | None = None,
    ) -> None:
        self.runtime = runtime
        self.adapter_id = adapter_id
        self.orchestrator = orchestrator
        self.hooks = hooks or LifecycleHooks()

    # ------------------------------------------------------------- lifecycle
    def initialize(self) -> dict[str, Any]:
        """Prepare the engine and report what it can actually do here.

        The report is measured, never assumed: an adapter that is not installed says
        so, and nothing is downloaded or installed to change the answer.
        """
        adapter = self.runtime.adapter(self.adapter_id)
        status = adapter.capability_status()
        record = {
            'adapter_id': self.adapter_id,
            'available': status.available,
            'detail': status.detail,
            'features': dict(status.features),
            'operations': list(SDK_OPERATIONS),
            'session_active': self._session_state(),
        }
        self._hook('on_initialize', record)
        return record

    # ----------------------------------------------------------- observations
    def list_windows(self) -> list[dict[str, Any]]:
        """Every window this adapter can see, with its identity and focus."""
        adapter = self.runtime.adapter(self.adapter_id)
        windows = [target.model_dump(mode='json') for target in adapter.list_targets()]
        self._hook('on_observe', {'operation': 'list_windows', 'count': len(windows)})
        return windows

    def get_active_window(self) -> dict[str, Any] | None:
        """The window that has the focus, or None when nothing is focused."""
        for window in self.list_windows():
            if window.get('foreground'):
                return window
        return None

    def inspect_window(self, target: ControlTarget | dict[str, Any]) -> dict[str, Any]:
        """A fresh observation of one window."""
        observation = self._observe_target(target)
        record = {
            'observation_id': observation.observation_id,
            'target': observation.target.model_dump(mode='json'),
            'focused_control': observation.focused_control,
            'note': observation.note,
            'observed_at': observation.observed_at,
        }
        self._hook('on_observe', {'operation': 'inspect_window', **record})
        return record

    def capture_window(self, target: ControlTarget | dict[str, Any]) -> dict[str, Any]:
        """Capture one target window. The image stays on this machine."""
        binding = self.runtime.sessions.lease.binding
        self._observe_target(target)
        adapter = self.runtime.adapter(self.adapter_id)
        capture = getattr(adapter, 'capture_window_wgc', None) or getattr(adapter, 'capture_window', None)
        if capture is None:
            raise Refused(
                'This adapter cannot capture a window', code='capture_not_supported'
            )
        self._require_binding(binding)
        record = capture(self._hwnd(target))
        # A stop, expired lease or scope change during the native capture invalidates
        # the result. Never return an image acquired under a revoked grant.
        try:
            self._confirm_read(target, binding)
        except Refused:
            if record.get('path'):
                Path(record['path']).unlink(missing_ok=True)
            raise
        self._hook('on_observe', {'operation': 'capture_window', 'path': record.get('path')})
        return record

    def get_ui_tree(
        self,
        target: ControlTarget | dict[str, Any],
        *,
        max_depth: int = 6,
        max_nodes: int = 400,
    ) -> dict[str, Any]:
        """The accessibility tree of one window."""
        binding = self.runtime.sessions.lease.binding
        self._observe_target(target)
        adapter = self.runtime.adapter(self.adapter_id)
        tree = getattr(adapter, 'get_ui_tree', None)
        if tree is None:
            raise Refused(
                'This adapter cannot read an accessibility tree', code='ui_tree_not_supported'
            )
        self._require_binding(binding)
        record = tree(self._hwnd(target), max_depth=max_depth, max_nodes=max_nodes)
        self._confirm_read(target, binding)
        self._hook('on_observe', {'operation': 'get_ui_tree'})
        return record

    def read_visual_text(self, target: ControlTarget | dict[str, Any]) -> dict[str, Any]:
        """Read Windows OCR as untrusted text. It never authorises a visual click."""
        binding = self.runtime.sessions.lease.binding
        self._observe_target(target)
        read = getattr(self.runtime.adapter(self.adapter_id), 'read_window_ocr', None)
        if read is None:
            raise Refused('Local window OCR is unavailable', code='ocr_unavailable')
        self._require_binding(binding)
        report = read(self._hwnd(target))
        self._confirm_read(target, binding)
        self._hook('on_observe', {'operation': 'read_visual_text', 'trusted': False})
        return report

    def find_element(
        self,
        target: ControlTarget | dict[str, Any],
        *,
        name: str | None = None,
        control_type: str | None = None,
        automation_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Find one element in a window, before any coordinate is used."""
        binding = self.runtime.sessions.lease.binding
        self._observe_target(target)
        adapter = self.runtime.adapter(self.adapter_id)
        find = getattr(adapter, 'find_element', None)
        if find is None:
            raise Refused(
                'This adapter cannot search for elements', code='element_search_not_supported'
            )
        self._require_binding(binding)
        element = find(
            self._hwnd(target),
            name=name,
            control_type=control_type,
            automation_id=automation_id,
        )
        self._confirm_read(target, binding)
        self._hook('on_observe', {'operation': 'find_element', 'found': element is not None})
        return element

    def ground_element(
        self,
        target: ControlTarget | dict[str, Any],
        *,
        description: str,
    ) -> dict[str, Any]:
        """Ground a description in the window's accessibility tree.

        The engine could already find an element by its exact name. This finds
        the element a person means: "the Save button", "the field next to
        Cancel", the Tamil equivalent. The answer is one element, a set of
        candidates, or nothing. When two elements match the description equally
        well the grounding refuses and reports both, because a wrong element
        becomes a wrong click.
        """
        self._observe_target(target)
        adapter = self.runtime.adapter(self.adapter_id)
        tree = getattr(adapter, 'get_ui_tree', None)
        if tree is None:
            raise Refused(
                'This adapter cannot read an accessibility tree', code='ui_tree_not_supported'
            )
        record = ground(tree(self._hwnd(target)), description).as_dict()
        self._hook('on_observe', {'operation': 'ground_element', 'status': record['status']})
        return record

    def wait_for_element(
        self,
        target: ControlTarget | dict[str, Any],
        *,
        name: str | None = None,
        control_type: str | None = None,
        automation_id: str | None = None,
        timeout: float = 10.0,
    ) -> dict[str, Any] | None:
        """Wait for an element to appear, and report None when it does not."""
        if not math.isfinite(timeout):
            raise Refused('An element wait needs a finite timeout', code='invalid_wait_timeout')
        deadline = time.monotonic() + max(0.0, timeout)
        binding = self.runtime.sessions.lease.binding
        while True:
            self._require_binding(binding)
            element = self.find_element(
                target,
                name=name,
                control_type=control_type,
                automation_id=automation_id,
            )
            if element is not None:
                return element
            if time.monotonic() >= deadline:
                self._hook('on_recovery', {'operation': 'wait_for_element', 'found': False})
                return None
            time.sleep(0.1)

    def verify_result(
        self,
        target: ControlTarget | dict[str, Any],
        *,
        expected_text: str | None = None,
        expected_title: str | None = None,
    ) -> dict[str, Any]:
        """Read the window back and compare it with what was expected.

        Nothing is reported as verified without a read: the document text and the
        window title are read from the window itself.
        """
        binding = self.runtime.sessions.lease.binding
        observation = self._observe_target(target)
        adapter = self.runtime.adapter(self.adapter_id)
        window = observation.target
        actual_text: str | None = None
        reader = getattr(adapter, 'read_document_text', None)
        self._require_binding(binding)
        if expected_text is not None and reader is not None and window.hwnd:
            actual_text = reader(int(window.hwnd))
        self._confirm_read(target, binding)
        actual_title = observation.target.window_title
        checks: list[tuple[str, bool, Any, Any]] = []
        if expected_text is not None:
            checks.append(('text', expected_text == actual_text, expected_text, actual_text))
        if expected_title is not None:
            checks.append(('title', expected_title == actual_title, expected_title, actual_title))
        if not checks:
            raise Refused(
                'A verification needs an expected text or an expected title',
                code='verification_query_empty',
            )
        verified = all(check[1] for check in checks)
        record = {
            'verified': verified,
            'checks': [
                {'name': name, 'matched': matched, 'expected': expected, 'actual': actual}
                for name, matched, expected, actual in checks
            ],
            'observed_at': observation.observed_at,
        }
        self._hook('on_observe', {'operation': 'verify_result', **record})
        return record

    # ----------------------------------------------------------------- actions
    def click(self, target: ControlTarget | dict[str, Any], x: int, y: int) -> dict[str, Any]:
        """Click inside an approved window."""
        return self._act(
            'control.click', {'target': self._target_dict(target), 'x': int(x), 'y': int(y)}
        )

    def double_click(
        self, target: ControlTarget | dict[str, Any], x: int, y: int
    ) -> dict[str, Any]:
        """Double click inside an approved window."""
        return self._act(
            'control.double_click',
            {'target': self._target_dict(target), 'x': int(x), 'y': int(y)},
        )

    def type_text(
        self, target: ControlTarget | dict[str, Any], text: str
    ) -> dict[str, Any]:
        """Type text into an approved window."""
        return self._act(
            'control.type_text', {'target': self._target_dict(target), 'text': str(text)}
        )

    def press_keys(
        self, target: ControlTarget | dict[str, Any], keys: list[str] | tuple[str, ...]
    ) -> dict[str, Any]:
        """Send a keyboard shortcut to an approved window."""
        return self._act(
            'control.hotkey',
            {'target': self._target_dict(target), 'keys': tuple(str(key) for key in keys)},
        )

    def scroll(self, target: ControlTarget | dict[str, Any], amount: int) -> dict[str, Any]:
        """Scroll an approved window."""
        return self._act(
            'control.scroll',
            {'target': self._target_dict(target), 'scroll_amount': int(amount)},
        )

    def drag(
        self,
        target: ControlTarget | dict[str, Any],
        x: int,
        y: int,
        dx: int,
        dy: int,
    ) -> dict[str, Any]:
        """Drag inside an approved window."""
        return self._act(
            'control.drag',
            {
                'target': self._target_dict(target),
                'x': int(x),
                'y': int(y),
                'dx': int(dx),
                'dy': int(dy),
            },
        )

    def focus_window(self, target: ControlTarget | dict[str, Any]) -> dict[str, Any]:
        """Bring an approved window forward."""
        return self._act(
            'control.window', {'target': self._target_dict(target), 'close': False}
        )

    def launch_app(self, app_id: str = 'notepad') -> dict[str, Any]:
        """Open one reviewed application. This is always an exact approval."""
        return self._act('control.app_open', {'app_id': str(app_id)})

    def stop_execution(self, *, actor: str = 'owner') -> dict[str, Any]:
        """Stop everything now: release held input and end the session."""
        report = self.runtime.emergency_stop(actor=actor)
        self._hook('on_cancel', {'operation': 'stop_execution'})
        return report

    # ------------------------------------------------------------------ helpers
    def _act(self, tool_id: str, typed_args: dict[str, Any]) -> dict[str, Any]:
        """Run one typed action through the ordinary path.

        The action is submitted to the orchestrator, so the policy gateway decides
        what happens: inside an active scoped session the owner grant may cover a
        routine action, and anything else waits for an exact approval. The SDK never
        executes an action behind the owner's back, and it never retries one.
        """
        if self.orchestrator is None:
            raise Refused(
                'The Computer Use SDK needs the orchestrator to run an action',
                code='sdk_no_orchestrator',
            )
        # Observations and effects must use the same explicitly selected adapter.
        # App launch has its own reviewed native launcher and no adapter argument.
        typed_args = dict(typed_args)
        if tool_id != 'control.app_open':
            typed_args['adapter_id'] = self.adapter_id
        self._hook('on_pre_action', {'tool_id': tool_id, 'typed_args': typed_args})
        task = self.orchestrator.submit_typed_action(
            tool_id=tool_id, typed_args=typed_args, source='computer_use'
        )
        status = str(task['task']['status'])
        if status not in ('QUEUED', 'WAITING_APPROVAL'):
            record = {
                'status': status.lower(),
                'task_id': task['task']['task_id'],
                'error_code': task['task'].get('error_code'),
                'detail': task['task'].get('error_detail'),
            }
            self._hook('on_post_action', record)
            return record
        if status == 'WAITING_APPROVAL':
            record = {
                'status': 'awaiting_approval',
                'task_id': task['task']['task_id'],
                'action_id': task['actions'][0]['action_id'],
                'detail': 'The action waits for the owner approval in the HUD.',
            }
            self._hook('on_post_action', record)
            return record
        result = self.orchestrator.run(task['task']['task_id'])
        stored = result['actions'][0].get('result') or {}
        record = {
            'status': result['actions'][0]['status'],
            'task_id': task['task']['task_id'],
            'action_id': result['actions'][0]['action_id'],
            'output': stored.get('output') or {},
            'error_code': stored.get('error_code'),
        }
        self._hook('on_post_action', record)
        return record

    def _require_session(self) -> None:
        """A window-scoped operation needs an active, consented session."""
        if self.orchestrator is not None and self.orchestrator.repos.is_stopped():
            raise Refused('Emergency Stop blocks observation', code='emergency_stopped')
        if self._session_state() != 'active':
            raise Refused(
                'This operation needs an active control session',
                code='no_active_control_session',
            )

    def _observe_target(self, target: ControlTarget | dict[str, Any]) -> Observation:
        """Check consent before reading, then bind the read to a measured identity.

        Observation does not require foreground focus: a scoped background window
        may be inspected. It still requires the ordinary app/origin/category,
        expiry, lease and budget guards. Reading never consumes an input action.
        """
        self._require_session()
        binding = self.runtime.sessions.lease.binding
        window = self._as_target(target)
        action = ControlAction(kind=ControlActionKind.OBSERVE, target=window)
        self._check_observation_scope(action)
        adapter = self.runtime.adapter(self.adapter_id)
        live = self._live_window(window)
        self._check_observation_scope(ControlAction(kind=ControlActionKind.OBSERVE, target=live))
        self._require_binding(binding)
        observation = adapter.observe(live)
        self._confirm_read(window, binding)
        self._check_observation_scope(ControlAction(kind=ControlActionKind.OBSERVE, target=observation.target))
        if not self._matches_window(window, observation.target):
            raise Refused('The observed window identity changed', code='target_identity_mismatch')
        age = time.time() - observation.observed_at
        if not math.isfinite(age) or age < 0 or age > self.runtime.sessions.max_observation_age:
            raise Refused('The window observation is stale', code='stale_observation')
        return observation

    def _require_binding(self, binding: tuple[str, object] | None) -> None:
        if self.runtime.sessions.lease.binding is not binding:
            raise Refused('The original observation lease ended', code='observation_lease_changed')

    def _confirm_read(self, target: ControlTarget | dict[str, Any], binding: tuple[str, object] | None) -> None:
        window = self._as_target(target)
        self._check_observation_scope(ControlAction(kind=ControlActionKind.OBSERVE, target=window))
        self._require_binding(binding)
        self._require_session()
        live = self._live_window(window)
        self._check_observation_scope(ControlAction(kind=ControlActionKind.OBSERVE, target=live))
        self._require_binding(binding)

    def _live_window(self, window: ControlTarget) -> ControlTarget:
        adapter = self.runtime.adapter(self.adapter_id)
        live = next((item for item in adapter.list_targets() if self._matches_window(window, item)), None)
        if live is None:
            raise Refused('The reviewed window identity changed', code='target_identity_mismatch')
        return live

    @staticmethod
    def _matches_window(expected: ControlTarget, actual: ControlTarget) -> bool:
        return (expected.identity(), expected.process_name, expected.window_title) == (
            actual.identity(), actual.process_name, actual.window_title,
        )

    def _check_observation_scope(self, action: ControlAction) -> None:
        decision = self.runtime.sessions.check_action(action, require_observation=False)
        if not decision.granted:
            raise Refused('The window is outside the approved observation scope', code=decision.reason)

    def _session_state(self) -> str:
        session = self.runtime.sessions.current()
        if session is None:
            return 'none'
        return str(session.state)

    @staticmethod
    def _as_target(target: ControlTarget | dict[str, Any]) -> ControlTarget:
        if isinstance(target, ControlTarget):
            return target
        return ControlTarget.model_validate(target)

    @classmethod
    def _target_dict(cls, target: ControlTarget | dict[str, Any]) -> dict[str, Any]:
        return cls._as_target(target).model_dump(mode='json')

    @classmethod
    def _hwnd(cls, target: ControlTarget | dict[str, Any]) -> int:
        window = cls._as_target(target)
        if not window.hwnd:
            raise Refused(
                'This operation needs a measured window handle', code='unmeasured_target'
            )
        return int(window.hwnd)

    def _hook(self, name: str, payload: dict[str, Any]) -> None:
        hook = getattr(self.hooks, name, None)
        if hook is None:
            return
        try:
            hook(deepcopy(payload))
        except Exception:  # noqa: BLE001 - a hook cannot change the outcome
            return
