"""Phase 1 task orchestrator.

Turns a goal into a typed task with bounded steps and durable state, obtains approvals,
dispatches through the broker, verifies, and records everything. It owns the state
machine; it never performs an effect itself.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..approvals.service import ApprovalService
from ..audit.log import AuditLog
from ..core.clock import monotonic, now
from ..core.errors import InvalidState, Refused, ValidationFailed
from ..core.hashing import digest
from ..core.ids import new_id
from ..policy.engine import ActionGrant, PolicyEngine
from ..providers.base import PlanRequest
from ..providers.router import ProviderRouter
from ..storage.mapping import dumps, row_to_approval, row_to_evidence, row_to_proposal, row_to_result, row_to_task
from ..storage.repositories import Repositories
from ..tasks.models import ActionProposal, ActionStatus, Limits, TaskStatus
from ..tasks.specialists import (
    SNAPSHOT_PROVIDER,
    SNAPSHOT_READS,
    SNAPSHOT_TOOL,
    is_agent_check_goal,
    local_workflow_plan,
    specialist_for,
)
from ..tasks.state import (
    IN_FLIGHT,
    SAFE_TO_RESUME,
    STOP_CANCELLABLE,
    assert_transition,
)
from ..tools.broker import ToolBroker

PLAN_TTL_SECONDS = 900.0
MAX_GOAL_CHARS = 2000
ALLOWED_LOCALES = ('en', 'fr', 'ta', 'tanglish')
ALLOWED_SOURCES = ('text', 'voice', 'api', 'cli')


class Orchestrator:
    def __init__(
        self,
        *,
        repos: Repositories,
        audit: AuditLog,
        policy: PolicyEngine,
        approvals: ApprovalService,
        broker: ToolBroker,
        router: ProviderRouter,
        workspace: Path,
        owner_id: str = 'local-owner',
        limits: Limits | None = None,
        profile: str = 'unknown',
        grant: Callable[[], ActionGrant | None] | None = None,
        tool_guard: Callable[[str], None] | None = None,
        memory: Any | None = None,
    ):
        self.repos = repos
        self.audit = audit
        self.policy = policy
        self.approvals = approvals
        self.broker = broker
        self.router = router
        self.workspace = Path(workspace)
        self.owner_id = owner_id
        self.limits = limits if limits is not None else Limits()
        self.profile = profile
        self._grant = grant
        self._tool_guard = tool_guard
        #: Optional owner memory. Only active, trusted preferences are ever consulted,
        #: and a memory failure must never break planning.
        self.memory = memory

    # -------------------------------------------------------------------- submit
    def submit(self, goal: str, *, locale: str = 'en', source: str = 'text',
               context: dict[str, Any] | None = None, limits: Limits | None = None,
               _task_id: str | None = None) -> dict[str, Any]:
        """Create a task, plan it with the selected provider, and gate it on policy."""
        ts = now()
        if self.repos.is_stopped():
            self.audit.append(
                event='submit_refused', actor=self.owner_id, decision='deny', reason='emergency_stop_active'
            )
            raise Refused('Emergency stop is active')
        if not isinstance(goal, str) or not goal.strip():
            raise ValidationFailed('Goal must be a non-empty string')
        if len(goal) > MAX_GOAL_CHARS:
            raise ValidationFailed(f'Goal exceeds {MAX_GOAL_CHARS} characters')
        if locale not in ALLOWED_LOCALES:
            raise ValidationFailed(f'Unsupported locale {locale!r}; allowed: {", ".join(ALLOWED_LOCALES)}')
        if source not in ALLOWED_SOURCES:
            raise ValidationFailed(f'Unsupported source {source!r}')

        task_id = _task_id or new_id('tsk')
        limits = limits or self.limits
        if any(getattr(limits, key) > getattr(self.limits, key) for key in
               ('max_actions', 'max_tool_calls', 'max_runtime_seconds', 'max_cost', 'max_output_bytes')):
            raise Refused('A task cannot widen the configured budgets')
        with self.repos.db.tx():
            self.repos.insert_task(
                task_id=task_id,
                owner_id=self.owner_id,
                locale=locale,
                goal=goal,
                source=source,
                status=TaskStatus.RECEIVED.value,
                plan_version=0,
                plan_hash=None,
                provider_id=self.router.selected_id,
                limits=dumps(limits.model_dump()),
                error_code=None,
                error_detail=None,
                created_at=ts,
                updated_at=ts,
            )
            self.audit.append(
                event='task_received',
                actor=self.owner_id,
                task_id=task_id,
                metadata={'locale': locale, 'source': source, 'goal_chars': len(goal)},
            )

        preferences = self._preferences(task_id)
        planner_context = dict(context or {})
        recalled = self._recalled_context(goal, task_id)
        if recalled:
            planner_context['owner_memory'] = recalled

        request = PlanRequest(
            goal=goal, locale=locale, workspace=self.workspace, now=ts, limits=limits,
            allocate_action_id=lambda: new_id('act'), preferences=preferences, context=planner_context,
        )
        local_workflow = local_workflow_plan(request, self.policy.registry)
        plan = local_workflow if local_workflow is not None else self.router.plan(request)
        if local_workflow is None and any(action.tool_id == SNAPSHOT_TOOL for action in plan.actions):
            return self._block(task_id, 'workflow_only_tool', 'This tool requires a pinned system snapshot workflow.')

        if not plan.understood:
            return self._block(task_id, plan.intent, plan.reason)

        proposals = self._build_proposals(task_id, plan.actions, ts)
        plan_hash = digest(
            {'task_id': task_id, 'plan_version': 1, 'actions': [p.hash_material() for p in proposals]}
        )

        needs_approval = False
        denial: str | None = None
        with self.repos.db.tx():
            for proposal in proposals:
                if self.repos.get_task(task_id)['status'] == TaskStatus.CANCELLED.value:
                    return self.get_task(task_id)
                decision = self.policy.evaluate(proposal, stopped=self.repos.is_stopped(), ts=ts)
                if decision.denied:
                    status = ActionStatus.CANCELLED
                    denial = decision.reason
                elif decision.needs_approval:
                    status = ActionStatus.PROPOSED
                    needs_approval = True
                else:
                    status = ActionStatus.APPROVED
                self.repos.insert_action(
                    action_id=proposal.action_id,
                    task_id=task_id,
                    seq=proposal.seq,
                    tool_id=proposal.tool_id,
                    tool_version=proposal.tool_version,
                    typed_args=dumps(proposal.typed_args),
                    risk=proposal.risk.value,
                    target=proposal.target,
                    effects=dumps(list(proposal.effects)),
                    estimated_cost=proposal.estimated_cost,
                    idempotency_key=proposal.idempotency_key,
                    expires_at=proposal.expires_at,
                    action_hash=proposal.action_hash,
                    status=status.value,
                    created_at=ts,
                    updated_at=ts,
                )
                self.audit.append(
                    event='policy_decision',
                    actor='policy',
                    task_id=task_id,
                    action_id=proposal.action_id,
                    decision=decision.outcome,
                    reason=decision.reason,
                    metadata={'tool_id': proposal.tool_id, 'risk': proposal.risk.value},
                )
            assert_transition(TaskStatus.RECEIVED, TaskStatus.PLANNED)
            self.repos.update_task(
                task_id, ts=ts, status=TaskStatus.PLANNED.value, plan_version=1, plan_hash=plan_hash,
                provider_id=plan.provider_id,
            )
            self.audit.append(
                event='task_planned',
                actor=plan.provider_id,
                task_id=task_id,
                metadata={'intent': plan.intent, 'actions': len(proposals), 'plan_hash': plan_hash, 'usage': plan.usage},
            )

        if denial is not None:
            return self._block(task_id, 'policy_denied', f'Policy denied an action: {denial}')

        target = TaskStatus.WAITING_APPROVAL if needs_approval else TaskStatus.QUEUED
        with self.repos.db.tx():
            if self.repos.get_task(task_id)['status'] == TaskStatus.CANCELLED.value:
                return self.get_task(task_id)
            assert_transition(TaskStatus.PLANNED, target)
            self.repos.update_task(task_id, ts=now(), status=target.value)
            self.audit.append(
                event='task_gated',
                actor='policy',
                task_id=task_id,
                decision=target.value,
                reason='approval_required' if needs_approval else 'read_only_within_scope',
            )
        return self.get_task(task_id)

    def _build_proposals(self, task_id: str, planned: tuple[Any, ...], ts: float) -> list[ActionProposal]:
        proposals: list[ActionProposal] = []
        for seq, item in enumerate(planned, start=1):
            proposal = ActionProposal(
                action_id=item.action_id,
                task_id=task_id,
                seq=seq,
                tool_id=item.tool_id,
                tool_version=item.tool_version,
                typed_args=item.typed_args,
                risk=item.risk,
                target=item.target,
                effects=tuple(item.effects),
                estimated_cost=item.estimated_cost,
                idempotency_key=digest(
                    {'task_id': task_id, 'seq': seq, 'tool_id': item.tool_id, 'typed_args': item.typed_args}
                ),
                expires_at=ts + PLAN_TTL_SECONDS,
            )
            proposal.action_hash = proposal.compute_hash()
            proposals.append(proposal)
        return proposals

    def _preferences(self, task_id: str) -> dict[str, str]:
        """Read the owner's active, trusted preferences and record that we did.

        The audit entry records how many preferences were consulted, never their
        content, so a stored preference cannot leak into the audit log.
        """
        if self.memory is None:
            return {}
        try:
            preferences = dict(self.memory.preferences())
        except Exception:  # noqa: BLE001 - memory must never break planning
            return {}
        self.audit.append(
            event='memory_consulted',
            actor=self.owner_id,
            task_id=task_id,
            metadata={'preferences': len(preferences)},
        )
        return preferences

    def _recalled_context(self, goal: str, task_id: str) -> dict[str, Any]:
        """Assemble the recalled facts and documents that may inform a plan.

        The memory service builds the context: it redacts it, bounds it, and keeps a
        quarantined record and any instruction-shaped content out of it. It reaches
        the planner as **data**, with the name and the trust of every section carried
        beside it, so the planner is told exactly what it is looking at.

        A memory may inform a plan. It may never widen one: the risk, the scope and
        the destination of every proposal come from the registered tool, not from
        here.

        The audit entry records how many records were included and how many were
        excluded, never their content, so a stored fact cannot leak into the audit
        log.
        """
        if self.memory is None:
            return {}
        try:
            context = self.memory.build_context(goal)
        except Exception:  # noqa: BLE001 - memory must never break planning
            return {}
        sections = [
            {'name': section.name, 'trust': section.trust, 'count': len(section.entries)}
            for section in context.sections
        ]
        self.audit.append(
            event='memory_recalled',
            actor=self.owner_id,
            task_id=task_id,
            metadata={
                'sections': len(sections),
                'included': len(context.included_memory_ids),
                'excluded': len(context.excluded_memory_ids),
                'bytes': context.byte_size,
                'truncated': context.truncated,
            },
        )
        return {
            'source': 'owner_memory',
            'trust': 'untrusted_reference',
            'text': context.text,
            'sections': sections,
            'byte_size': context.byte_size,
            'truncated': context.truncated,
        }

    # ------------------------------------------------------- typed single action
    def submit_typed_action(
        self,
        *,
        tool_id: str,
        typed_args: dict[str, Any],
        scope_target: str | None = None,
        source: str = 'control',
        goal: str | None = None,
    ) -> dict[str, Any]:
        """Create a task holding exactly one typed action, without going through the planner.

        This is how a control action enters the system: it is an explicit, typed request
        from the owner, it goes through the same policy gateway, approval service and
        broker as any other action, and it is audited like any other action.
        """
        ts = now()
        if self.repos.is_stopped():
            raise Refused('Emergency stop is active')
        spec, _ = self.policy.registry.get(tool_id)
        if spec.tool_id == SNAPSHOT_TOOL:
            raise Refused('This tool requires a pinned system snapshot workflow', code='workflow_only_tool')
        if self._tool_guard is not None:
            self._tool_guard(spec.tool_id)
        try:
            spec.args_model.model_validate(typed_args)
        except ValidationError as exc:
            raise ValidationFailed(f'invalid arguments for {tool_id}: {exc}') from exc

        task_id = new_id('tsk')
        action_id = new_id('act')
        if spec.tool_id.startswith('control.'):
            # The scope token is derived from the action's own arguments so a caller
            # cannot omit the destination origin of a navigation.
            from ..control.tools import scope_target_for

            scope_target = scope_target_for(spec.tool_id, typed_args)
        proposal = ActionProposal(
            action_id=action_id,
            task_id=task_id,
            seq=1,
            tool_id=spec.tool_id,
            tool_version=spec.version,
            typed_args=typed_args,
            risk=spec.risk,
            target=scope_target,
            effects=tuple(spec.effects),
            estimated_cost=0.0,
            idempotency_key=digest(
                {'task_id': task_id, 'tool_id': tool_id, 'seq': 1, 'typed_args': typed_args}
            ),
            expires_at=ts + PLAN_TTL_SECONDS,
        )
        proposal.action_hash = proposal.compute_hash()

        # The task row exists before the decision, so a refusal is recorded rather than lost.
        with self.repos.db.tx():
            self.repos.insert_task(
                task_id=task_id,
                owner_id=self.owner_id,
                locale='en',
                goal=goal or f'{tool_id} via {source}',
                source=source,
                status=TaskStatus.RECEIVED.value,
                plan_version=1,
                plan_hash=None,
                provider_id=None,
                limits=dumps(self.limits.model_dump()),
                error_code=None,
                error_detail=None,
                created_at=ts,
                updated_at=ts,
            )

        decision = self.policy.evaluate(
            proposal, stopped=False, ts=ts, grant=self._grant() if self._grant else None
        )
        if decision.denied:
            return self._block(task_id, 'policy_denied', f'Policy denied the action: {decision.reason}')

        action_status = ActionStatus.PROPOSED if decision.needs_approval else ActionStatus.APPROVED
        with self.repos.db.tx():
            self.repos.insert_action(
                action_id=action_id,
                task_id=task_id,
                seq=1,
                tool_id=proposal.tool_id,
                tool_version=proposal.tool_version,
                typed_args=dumps(proposal.typed_args),
                risk=proposal.risk.value,
                target=proposal.target,
                effects=dumps(list(proposal.effects)),
                estimated_cost=0.0,
                idempotency_key=proposal.idempotency_key,
                expires_at=proposal.expires_at,
                action_hash=proposal.action_hash,
                status=action_status.value,
                created_at=ts,
                updated_at=ts,
            )
            self.audit.append(
                event='policy_decision',
                actor='policy',
                task_id=task_id,
                action_id=action_id,
                decision=decision.outcome,
                reason=decision.reason,
                metadata={'tool_id': tool_id, 'risk': proposal.risk.value},
            )
            assert_transition(TaskStatus.RECEIVED, TaskStatus.PLANNED)
            self.repos.update_task(task_id, ts=ts, status=TaskStatus.PLANNED.value, plan_version=1)
            target = TaskStatus.WAITING_APPROVAL if decision.needs_approval else TaskStatus.QUEUED
            assert_transition(TaskStatus.PLANNED, target)
            self.repos.update_task(task_id, ts=now(), status=target.value)
        return self.get_task(task_id)

    def _block(self, task_id: str, code: str, detail: str) -> dict[str, Any]:
        ts = now()
        with self.repos.db.tx():
            current = TaskStatus(self.repos.get_task(task_id)['status'])
            if current is TaskStatus.CANCELLED:
                return self.get_task(task_id)
            if current is TaskStatus.RECEIVED:
                assert_transition(current, TaskStatus.PLANNED)
                self.repos.update_task(task_id, ts=ts, status=TaskStatus.PLANNED.value)
                current = TaskStatus.PLANNED
            assert_transition(current, TaskStatus.BLOCKED)
            self.repos.update_task(
                task_id, ts=ts, status=TaskStatus.BLOCKED.value, error_code=code, error_detail=detail
            )
            self.audit.append(
                event='task_blocked', actor='policy', task_id=task_id, decision='deny', reason=code,
                metadata={'detail': detail},
            )
        return self.get_task(task_id)

    # ------------------------------------------------------------------ approvals
    def approve_action(
        self, action_id: str, action_hash: str, *, owner_id: str | None = None, scope: str = 'single_action'
    ) -> dict[str, Any]:
        ts = now()
        actor = owner_id or self.owner_id
        if self.repos.is_stopped():
            raise Refused('Emergency stop is active')
        proposal = row_to_proposal(self.repos.get_action(action_id))
        task = self.repos.get_task(proposal.task_id)
        if task['status'] != TaskStatus.WAITING_APPROVAL.value:
            raise Refused('Task is not awaiting approval')

        self.approvals.approve(
            action=proposal, presented_hash=action_hash, owner_id=actor, scope=scope, ts=ts
        )

        actions = self.repos.actions_for_task(proposal.task_id)
        if all(row['status'] == ActionStatus.APPROVED.value for row in actions):
            with self.repos.db.tx():
                assert_transition(TaskStatus.WAITING_APPROVAL, TaskStatus.QUEUED)
                self.repos.update_task(proposal.task_id, ts=now(), status=TaskStatus.QUEUED.value)
                self.audit.append(event='task_queued', actor=actor, task_id=proposal.task_id, decision='allow')
        return self.get_task(proposal.task_id)

    def deny_action(self, action_id: str, *, owner_id: str | None = None) -> dict[str, Any]:
        ts = now()
        actor = owner_id or self.owner_id
        proposal = row_to_proposal(self.repos.get_action(action_id))
        task = self.repos.get_task(proposal.task_id)
        current = TaskStatus(task['status'])
        if current is not TaskStatus.WAITING_APPROVAL:
            raise Refused('Task is not awaiting approval')

        self.approvals.deny(action=proposal, owner_id=actor, ts=ts)
        with self.repos.db.tx():
            assert_transition(current, TaskStatus.CANCELLED)
            self.repos.update_task(
                proposal.task_id,
                ts=now(),
                status=TaskStatus.CANCELLED.value,
                error_code='action_denied',
                error_detail=f'Owner denied action {action_id}; no action of this task was executed.',
            )
            for row in self.repos.actions_for_task(proposal.task_id):
                if row['status'] in (ActionStatus.PROPOSED.value, ActionStatus.APPROVED.value):
                    self.repos.update_action(row['action_id'], ts=now(), status=ActionStatus.CANCELLED.value)
            self.audit.append(
                event='task_cancelled', actor=actor, task_id=proposal.task_id, decision='deny',
                reason='action_denied', metadata={'action_id': action_id},
            )
        return self.get_task(proposal.task_id)

    # ------------------------------------------------------------------- execution
    def run(self, task_id: str, *, _mission_token: str | None = None,
            _max_runtime_seconds: float | None = None) -> dict[str, Any]:
        """Execute every approved action of a QUEUED task, then verify."""
        ts = now()
        if self.repos.is_stopped():
            raise Refused('Emergency stop is active')
        from ..missions.guards import task_permitted

        if not task_permitted(self.repos.db, task_id, _mission_token):
            raise Refused('Use the active mission runner for this linked task')
        task_row = self.repos.get_task(task_id)
        status = TaskStatus(task_row['status'])
        if status is not TaskStatus.QUEUED:
            raise InvalidState(f'Task is {status.value}; only a QUEUED task can run')

        actions = self.repos.actions_for_task(task_id)
        if not actions:
            raise InvalidState('Task has no actions')
        if not all(row['status'] == ActionStatus.APPROVED.value for row in actions):
            raise Refused('Not every action of this task is approved')

        limits = row_to_task(task_row).limits
        seconds = limits.max_runtime_seconds
        if _max_runtime_seconds is not None:
            seconds = min(seconds, _max_runtime_seconds)
        if seconds <= 0 or (_max_runtime_seconds is not None and seconds < 1):
            raise Refused('Task runtime budget exhausted')
        deadline = monotonic() + seconds

        with self.repos.db.tx():
            if self.repos.is_stopped() or self.repos.get_task(task_id)['status'] != TaskStatus.QUEUED.value:
                raise Refused('The task is no longer authorized to start')
            stop_marker = self.repos.emergency_stop_marker()
            assert_transition(status, TaskStatus.RUNNING)
            self.repos.update_task(task_id, ts=ts, status=TaskStatus.RUNNING.value)
            self.audit.append(event='task_started', actor=self.owner_id, task_id=task_id, decision='allow')

        def revoked() -> bool:
            return self.repos.is_stopped() or self.repos.emergency_stop_marker() != stop_marker

        tool_calls = 0
        abort: tuple[TaskStatus, str, str] | None = None

        def dispatch(row: Any) -> dict[str, Any]:
            return self.broker.dispatch(
                action_id=row['action_id'], deadline_seconds=max(1.0, deadline - monotonic()),
                _mission_token=_mission_token, _revoked=revoked,
            )

        # Only the two proven independent, read-only steps in the pinned workflow may
        # run concurrently. All desktop, browser, provider and file writes stay serial
        # within a task and remain subject to their own broker and resource scopes.
        pinned_reads = (
            task_row['provider_id'] == SNAPSHOT_PROVIDER and len(actions) == 3
            and tuple(row['tool_id'] for row in actions) == (*SNAPSHOT_READS, SNAPSHOT_TOOL)
            and all(row['risk'] == 'R0' for row in actions[:2])
        )
        agent_check_reads = (
            task_row['provider_id'] == SNAPSHOT_PROVIDER and is_agent_check_goal(task_row['goal'])
            and tuple(row['tool_id'] for row in actions) == SNAPSHOT_READS
            and all(row['risk'] == 'R0' for row in actions)
        )
        if agent_check_reads:
            batches = [actions]
        elif pinned_reads:
            batches = [actions[:2], actions[2:]]
        else:
            batches = [[row] for row in actions]
        for batch in batches:
            if monotonic() > deadline:
                abort = (TaskStatus.FAILED, 'deadline_exceeded', 'Task runtime budget exhausted')
                break
            if revoked():
                abort = (
                    TaskStatus.CANCELLED, 'emergency_stop',
                    'Emergency stop engaged before this action; no further dispatch.',
                )
                break
            if tool_calls + len(batch) > limits.max_tool_calls:
                abort = (TaskStatus.FAILED, 'tool_call_budget_exceeded', 'Tool call budget exhausted')
                break
            tool_calls += len(batch)
            try:
                if len(batch) == 2:
                    with ThreadPoolExecutor(max_workers=2, thread_name_prefix='jarvis-local-read') as pool:
                        results = list(pool.map(dispatch, batch))
                else:
                    results = [dispatch(batch[0])]
            except Refused:
                if not revoked():
                    raise
                abort = (TaskStatus.CANCELLED, 'emergency_stop', 'Stop revoked this task before dispatch.')
                break
            if revoked() and all(result['status'] != 'uncertain' for result in results):
                abort = (TaskStatus.CANCELLED, 'emergency_stop',
                         'Stop revoked remaining work. Review recorded action results before starting again.')
                break
            if any(result['status'] != 'succeeded' for result in results):
                break

        with self.repos.db.tx():
            if self.repos.get_task(task_id)['status'] == TaskStatus.CANCELLED.value:
                return self.get_task(task_id)
            assert_transition(TaskStatus.RUNNING, TaskStatus.VERIFYING)
            self.repos.update_task(task_id, ts=now(), status=TaskStatus.VERIFYING.value)
            self.audit.append(event='task_verifying', actor=self.owner_id, task_id=task_id)

        final, error_code, detail = self._verify(task_id, actions, abort)
        with self.repos.db.tx():
            if self.repos.get_task(task_id)['status'] == TaskStatus.CANCELLED.value:
                return self.get_task(task_id)
            if final != TaskStatus.NEEDS_RECONCILIATION and revoked():
                final, error_code, detail = (TaskStatus.CANCELLED, 'emergency_stop',
                                              'Stop revoked this task. Review recorded action results.')
                for row in self.repos.actions_for_task(task_id):
                    if row['status'] == ActionStatus.APPROVED.value:
                        self.repos.update_action(row['action_id'], ts=now(), status=ActionStatus.CANCELLED.value)
            assert_transition(TaskStatus.VERIFYING, final)
            self.repos.update_task(
                task_id, ts=now(), status=final.value, error_code=error_code, error_detail=detail
            )
            self.audit.append(
                event='task_finished',
                actor=self.owner_id,
                task_id=task_id,
                decision=final.value,
                reason=error_code,
                metadata={'tool_calls': tool_calls, 'detail': detail} if detail else {'tool_calls': tool_calls},
            )
        return self.get_task(task_id)

    def _verify(
        self, task_id: str, actions: list[Any], abort: tuple[TaskStatus, str, str] | None
    ) -> tuple[TaskStatus, str | None, str | None]:
        if abort is not None:
            return abort

        statuses: list[str] = []
        evidence_ok = True
        missing_action = None
        for row in actions:
            result = self.repos.get_result(row['action_id'])
            if result is None:
                missing_action = missing_action or row['action_id']
                continue
            statuses.append(result['status'])
            evidence = self.repos.evidence_for_action(row['action_id'])
            if not evidence or any(item['result'] != 'pass' for item in evidence):
                evidence_ok = False

        if 'uncertain' in statuses:
            return (
                TaskStatus.NEEDS_RECONCILIATION,
                'uncertain_effect',
                'An action may have applied an effect that could not be verified. '
                'Inspect the workspace and evidence; nothing is re-dispatched automatically.',
            )
        if 'blocked' in statuses:
            return TaskStatus.BLOCKED, 'action_blocked', 'An action was blocked at execution time'
        if 'failed' in statuses:
            return TaskStatus.FAILED, 'action_failed', 'An action failed'
        if missing_action:
            return TaskStatus.FAILED, 'missing_result', f'No result recorded for {missing_action}'
        if not evidence_ok:
            return TaskStatus.FAILED, 'verification_failed', 'Evidence did not verify'
        return TaskStatus.SUCCEEDED, None, None

    # ---------------------------------------------------------------- cancellation
    def cancel(self, task_id: str, *, actor: str | None = None) -> dict[str, Any]:
        who = actor or self.owner_id
        task_row = self.repos.get_task(task_id)
        current = TaskStatus(task_row['status'])
        cancellable = {
            TaskStatus.RECEIVED,
            TaskStatus.PLANNED,
            TaskStatus.WAITING_APPROVAL,
            TaskStatus.QUEUED,
            TaskStatus.RUNNING,
            TaskStatus.VERIFYING,
        }
        if current not in cancellable:
            raise Refused(f'Task is {current.value} and cannot be cancelled')
        ts = now()
        with self.repos.db.tx():
            assert_transition(current, TaskStatus.CANCELLED)
            self.repos.update_task(task_id, ts=ts, status=TaskStatus.CANCELLED.value, error_code='owner_cancel')
            for row in self.repos.actions_for_task(task_id):
                if row['status'] in (ActionStatus.PROPOSED.value, ActionStatus.APPROVED.value):
                    self.repos.update_action(row['action_id'], ts=ts, status=ActionStatus.CANCELLED.value)
            self.audit.append(event='task_cancelled', actor=who, task_id=task_id, reason='owner_cancel')
        return self.get_task(task_id)

    def revoke_pending_tools(self, prefix: str) -> None:
        """Cancel queued tasks for one disabled capability, not unrelated work."""
        ts = now()
        with self.repos.db.tx():
            states = tuple(state.value for state in STOP_CANCELLABLE)
            for task in self.repos.tasks_with_status(states):
                task_id = task['task_id']
                rows = self.repos.actions_for_task(task_id)
                if not any(row['tool_id'].startswith(prefix) for row in rows):
                    continue
                self.repos.update_task(task_id, ts=ts, status=TaskStatus.CANCELLED.value, error_code='plugin_disabled')
                for row in rows:
                    if row['status'] in (ActionStatus.PROPOSED.value, ActionStatus.APPROVED.value):
                        self.repos.update_action(row['action_id'], ts=ts, status=ActionStatus.CANCELLED.value)
                self.audit.append(event='task_cancelled', actor=self.owner_id, task_id=task_id, reason='plugin_disabled')

    # -------------------------------------------------------------- emergency stop
    def emergency_stop(self, *, actor: str | None = None) -> dict[str, Any]:
        """Immediate, no confirmation. Cancels eligible work and reports in-flight state."""
        who = actor or self.owner_id
        ts = now()
        cancelled: list[str] = []
        in_flight: list[str] = []
        with self.repos.db.tx():
            self.repos.set_stopped(stopped=True, actor=who, ts=ts)
            for row in self.repos.tasks_with_status(tuple(s.value for s in STOP_CANCELLABLE)):
                self.repos.update_task(
                    row['task_id'], ts=ts, status=TaskStatus.CANCELLED.value, error_code='emergency_stop'
                )
                for action in self.repos.actions_for_task(row['task_id']):
                    if action['status'] in (ActionStatus.PROPOSED.value, ActionStatus.APPROVED.value):
                        self.repos.update_action(
                            action['action_id'], ts=ts, status=ActionStatus.CANCELLED.value
                        )
                cancelled.append(row['task_id'])
            in_flight = [row['task_id'] for row in self.repos.tasks_with_status(tuple(s.value for s in IN_FLIGHT))]
            self.audit.append(
                event='emergency_stop',
                actor=who,
                decision='deny',
                reason='owner_emergency_stop',
                metadata={'cancelled': len(cancelled), 'in_flight': len(in_flight)},
            )
        report = self.status()
        report['cancelled_tasks'] = cancelled
        report['in_flight_tasks'] = in_flight
        report['audio'] = 'not_configured'
        report['note'] = (
            'Stop blocks new dispatch immediately. Work already underway is not undone; '
            'in-flight tasks are listed and must be reconciled by the owner.'
        )
        return report

    def emergency_resume(self, *, actor: str | None = None) -> dict[str, Any]:
        """Reopen planning. Never resurrects a cancelled task."""
        who = actor or self.owner_id
        ts = now()
        with self.repos.db.tx():
            self.repos.set_stopped(stopped=False, actor=who, ts=ts)
            self.audit.append(event='emergency_resume', actor=who, decision='allow', reason='owner_resume')
        report = self.status()
        report['note'] = 'Planning is reopened. Cancelled tasks stay cancelled and are never re-dispatched.'
        return report

    # -------------------------------------------------------------------- recovery
    def recover(self) -> dict[str, Any]:
        """Startup scan. In-flight work becomes NEEDS_RECONCILIATION; nothing is re-run."""
        ts = now()
        reconciled: list[str] = []
        resumable: list[str] = []
        with self.repos.db.tx():
            for row in self.repos.tasks_with_status(tuple(s.value for s in IN_FLIGHT)):
                self.repos.update_task(
                    row['task_id'],
                    ts=ts,
                    status=TaskStatus.NEEDS_RECONCILIATION.value,
                    error_code='interrupted_by_restart',
                    error_detail=(
                        'The process ended while this task was in flight. An effect may already have '
                        'been applied. Inspect evidence and the workspace; no automatic re-dispatch.'
                    ),
                )
                reconciled.append(row['task_id'])
            resumable = [row['task_id'] for row in self.repos.tasks_with_status(tuple(s.value for s in SAFE_TO_RESUME))]
            self.audit.append(
                event='recovery_scan',
                actor='system',
                metadata={'reconciled': len(reconciled), 'resumable': len(resumable)},
            )
        return {'reconciled': reconciled, 'resumable': resumable, 'resumed': []}

    # --------------------------------------------------------------------- reading
    def get_task(self, task_id: str) -> dict[str, Any]:
        task = row_to_task(self.repos.get_task(task_id))
        actions: list[dict[str, Any]] = []
        for row in self.repos.actions_for_task(task_id):
            proposal = row_to_proposal(row)
            result_row = self.repos.get_result(row['action_id'])
            specialist = specialist_for(proposal.tool_id)
            actions.append(
                {
                    'action_id': proposal.action_id,
                    'seq': proposal.seq,
                    'tool_id': proposal.tool_id,
                    'tool_version': proposal.tool_version,
                    'specialist': specialist.name if specialist else None,
                    'typed_args': proposal.typed_args,
                    'risk': proposal.risk.value,
                    'target': proposal.target,
                    'effects': list(proposal.effects),
                    'estimated_cost': proposal.estimated_cost,
                    'idempotency_key': proposal.idempotency_key,
                    'expires_at': proposal.expires_at,
                    'action_hash': proposal.action_hash,
                    'status': proposal.status.value,
                    'result': row_to_result(result_row).model_dump() if result_row else None,
                    'evidence': [
                        row_to_evidence(item).model_dump() for item in self.repos.evidence_for_action(row['action_id'])
                    ],
                    'approvals': [
                        row_to_approval(item).model_dump() for item in self.repos.approvals_for_action(row['action_id'])
                    ],
                }
            )
        return {
            'task': task.model_dump(mode='json'),
            'actions': actions,
            'audit': self.audit.for_task(task_id),
        }

    def status(self) -> dict[str, Any]:
        control = self.repos.control_state()
        tasks = [
            {
                'task_id': row['task_id'],
                'status': row['status'],
                'goal': row['goal'],
                'locale': row['locale'],
                'source': row['source'],
                'created_at': row['created_at'],
                'updated_at': row['updated_at'],
                'error_code': row['error_code'],
            }
            for row in self.repos.list_tasks(50)
        ]
        return {
            'provider': self.router.selected_id,
            'profile': self.profile,
            'providers': self.router.describe(),
            'stopped': control['stopped'],
            'stopped_at': control['stopped_at'],
            'stopped_by': control['stopped_by'],
            'tasks': tasks,
            'counts': self.repos.counts(),
            'audit': {'count': self.audit.count(), 'chain': self.audit.verify_chain()},
            'workspace': str(self.workspace),
            'audio': 'not_configured',
            'voice': 'not_configured',
            'browser': 'not_configured',
            'memory': 'not_configured',
        }

    def capabilities(self) -> dict[str, Any]:
        return {
            'phase': 1,
            'profile': self.profile,
            'tools': self.policy.registry.describe(),
            'providers': self.router.describe(),
            'risk_policy': {
                'R0': 'allow within configured scope; logged',
                'R1': 'exact single-use owner approval',
                'R2': 'exact single-use owner approval',
                'R3': 'denied; disabled by default',
            },
            'limits': self.limits.model_dump(),
            'locales': list(ALLOWED_LOCALES),
            'not_configured': ['voice', 'live_provider', 'browser', 'windows_uia', 'memory', 'mcp', 'scheduler'],
        }
