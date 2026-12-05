"""The action runner that connects an agent request to the typed tool broker.

An agent request is a *proposal*. This executor turns an approved proposal into a normal
typed action, so every effect an agent can cause passes the same policy gateway, the same
single-use approval service, the same tool broker and the same audit log as anything else.

Two properties are deliberate:

* **No approval is ever bypassed.** The gateway's approval authorises the agent's intent;
  it is *not* a substitute for the owner's exact, single-use approval of the broker action,
  because the broker's action hash covers fields that do not exist until the action is
  created. A consequential action therefore lands as ``proposed`` and waits for the owner.
* **Nothing is ever claimed that did not happen.** The result says ``executed: false`` with
  a reason when work was only queued, so the audit trail cannot record an effect that did
  not occur.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..core.errors import InvalidState, Refused, ValidationFailed
from .models import GatewayRequest


def build_action_runner(
    orchestrator: Any,
    *,
    audit: Any | None = None,
) -> Callable[[GatewayRequest], dict[str, Any]]:
    """Return an executor bound to one orchestrator."""

    def execute(request: GatewayRequest) -> dict[str, Any]:
        registry = orchestrator.policy.registry
        if not registry.known(request.tool_id):
            return {'executed': False, 'reason': 'unregistered_tool', 'tool_id': request.tool_id}

        try:
            task = orchestrator.submit_typed_action(
                tool_id=request.tool_id,
                typed_args=dict(request.typed_args or {}),
                scope_target=request.target,
                source='agent',
                goal=request.summary or f'agent {request.agent_id} requested {request.tool_id}',
            )
        except (Refused, ValidationFailed) as exc:
            return {
                'executed': False,
                'reason': getattr(exc, 'code', 'refused'),
                'detail': str(exc),
            }

        actions = task.get('actions') or []
        if not actions:
            return {
                'executed': False,
                'reason': task['task'].get('error_code') or 'no_action',
                'task_id': task['task']['task_id'],
            }

        action = actions[0]
        if action['status'] == 'proposed':
            # The owner approved the agent's intent at the gateway; the effect itself still
            # needs the owner's exact approval of this action hash. Nothing ran.
            if audit is not None:
                audit.append(
                    event='agent_action_awaiting_owner_approval',
                    actor=request.agent_id,
                    task_id=task['task']['task_id'],
                    action_id=action['action_id'],
                    decision='deny',
                    reason='broker_approval_required',
                    metadata={'tool_id': request.tool_id, 'risk': action['risk']},
                )
            return {
                'executed': False,
                'reason': 'awaiting_owner_approval',
                'task_id': task['task']['task_id'],
                'action_id': action['action_id'],
                'action_hash': action['action_hash'],
            }

        try:
            result = orchestrator.run(task['task']['task_id'])
        except (Refused, InvalidState) as exc:
            return {
                'executed': False,
                'reason': getattr(exc, 'code', 'refused'),
                'task_id': task['task']['task_id'],
            }

        return {
            'executed': True,
            'task_id': task['task']['task_id'],
            'action_id': action['action_id'],
            'status': result['task']['status'],
        }

    return execute
