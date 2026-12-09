"""Bounded multi-agent orchestration.

The orchestrator creates named agents, gives each one a narrow scope, hands the
agents a bounded step budget and a shared lease manager, and makes sure that every
side effect an agent wants goes through the central permission gateway.

Three properties are enforced here and are covered by tests:

* **Bounded.** The number of agents is capped and an agent may never spawn
  another agent.
* **Read-only by default.** An agent is read-only unless it says otherwise, and
  even then an owner approval is still required for every effect.
* **One gateway.** There is no second path from an agent to an effect.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from ..core.clock import now
from ..core.errors import NotFound, Refused
from ..core.ids import new_id
from ..policy.registry import ToolRegistry
from ..tasks.models import RiskLevel
from .gateway import PermissionGateway
from .leases import Lease, LeaseManager
from .models import AgentRole, AgentRun, AgentSpec, AgentState, GatewayDecision, GatewayRequest
from .store import AgentStore

#: How many agents may exist at the same time.
DEFAULT_MAX_AGENTS = 4
#: How many steps one agent may take.
DEFAULT_MAX_STEPS = 4


class AgentContext:
    """What an agent may use while it runs.

    The context fills in the agent identity itself, so an agent cannot ask for a
    side effect in the name of another agent.
    """

    def __init__(
        self,
        *,
        agent_id: str,
        goal: str,
        spec: AgentSpec,
        gateway: PermissionGateway,
        leases: LeaseManager,
        max_steps: int,
    ) -> None:
        self.agent_id = agent_id
        self.goal = goal
        self.spec = spec
        self.gateway = gateway
        self.leases = leases
        self.max_steps = int(max_steps)
        self.steps_used = 0

    def step(self) -> int:
        """Consume one step of the budget.

        Raises Refused when the budget is exhausted.
        """
        if self.steps_used >= self.max_steps:
            raise Refused('the agent step budget is exhausted', code='step_budget_exceeded')
        self.steps_used += 1
        return self.steps_used

    def request_side_effect(
        self,
        *,
        tool_id: str,
        action_hash: str,
        risk: RiskLevel = RiskLevel.R1,
        summary: str = '',
        target: str | None = None,
        effects: tuple[str, ...] = (),
        approval_id: str | None = None,
    ) -> GatewayDecision:
        """Ask the central gateway to perform one side effect.

        The request always carries this agent's own identity. The decision is
        explicit: allowed or refused, with a reason.
        """
        request = GatewayRequest(
            request_id=new_id('gre'),
            agent_id=self.agent_id,
            tool_id=tool_id,
            risk=risk,
            action_hash=action_hash,
            summary=summary,
            target=target,
            effects=effects,
            approval_id=approval_id,
        )
        return self.gateway.submit(request)

    def acquire(self, resource: str) -> Lease:
        """Take an exclusive lease on a shared resource."""
        return self.leases.acquire(resource, self.agent_id)

    def release(self, lease_id: str) -> Lease:
        """Release a lease this agent holds."""
        return self.leases.release(lease_id, self.agent_id)


class AgentOrchestrator:
    """Creates and runs a bounded set of scoped agents."""

    def __init__(
        self,
        *,
        gateway: PermissionGateway,
        leases: LeaseManager,
        store: AgentStore | None = None,
        owner_id: str = 'local-owner',
        max_agents: int = DEFAULT_MAX_AGENTS,
        clock: Callable[[], float] = now,
    ) -> None:
        self.gateway = gateway
        self.leases = leases
        self.store = store
        self.owner_id = owner_id
        self.max_agents = int(max_agents)
        self.clock = clock

    # ------------------------------------------------------------------ registry
    def register(self, spec: AgentSpec) -> AgentSpec:
        """Register an agent with the gateway and with the orchestrator."""
        if len(self.gateway.agents()) >= self.max_agents and spec.agent_id not in self.gateway.agents():
            raise Refused(
                f'the agent budget of {self.max_agents} is exhausted',
                code='agent_limit_reached',
            )
        return self.gateway.register_agent(spec)

    def agents(self) -> dict[str, AgentSpec]:
        """Every registered agent."""
        return self.gateway.agents()

    def spawn(
        self,
        *,
        role: AgentRole,
        goal: str,
        agent_id: str | None = None,
        scopes: tuple[str, ...] = (),
        read_only: bool = True,
        parent: str | None = None,
        max_steps: int = DEFAULT_MAX_STEPS,
    ) -> AgentSpec:
        """Create one agent.

        An agent may not spawn another agent: the parent argument exists only so
        that the refusal is explicit and testable.
        """
        if parent is not None:
            raise Refused(
                'an agent may not spawn another agent; spawning is bounded to one level',
                code='nested_spawn_not_allowed',
            )
        if len(self.gateway.agents()) >= self.max_agents:
            raise Refused(
                f'the agent budget of {self.max_agents} is exhausted',
                code='agent_limit_reached',
            )
        spec = AgentSpec(
            agent_id=agent_id or new_id('agt'),
            role=role,
            read_only=read_only,
            allowed_scopes=tuple(scopes),
            max_steps=max(1, min(int(max_steps), DEFAULT_MAX_STEPS)),
        )
        return self.gateway.register_agent(spec)

    # ----------------------------------------------------------------------- run
    def run(
        self,
        agent_id: str,
        goal: str,
        worker: Callable[[AgentContext], dict[str, Any] | str],
    ) -> dict[str, Any]:
        """Run one agent with a bounded step budget.

        A refusal is recorded, not raised: the caller sees the state and the
        reason. The agent itself may raise, and that is reported as a failure.
        """
        spec = self.gateway.agents().get(agent_id)
        if spec is None:
            raise NotFound(f'Unknown agent: {agent_id!r}')
        stamp = self.clock()
        run = AgentRun(
            run_id=new_id('arn'),
            agent_id=agent_id,
            role=spec.role,
            goal=goal,
            state=AgentState.RUNNING,
            created_at=stamp,
        )
        if self.store is not None:
            self.store.insert_run(run)

        context = AgentContext(
            agent_id=agent_id,
            goal=goal,
            spec=spec,
            gateway=self.gateway,
            leases=self.leases,
            max_steps=spec.max_steps,
        )

        state = AgentState.SUCCEEDED
        summary = ''
        cost = 0.0
        try:
            outcome = worker(context)
        except Refused as exc:
            state = AgentState.REFUSED
            summary = f'{exc.code}: {exc.message}'
        except Exception as exc:  # noqa: BLE001 - an agent failure is reported, not swallowed
            state = AgentState.FAILED
            summary = f'{type(exc).__name__}: {exc}'
        else:
            if isinstance(outcome, dict):
                summary = str(outcome.get('summary', ''))
                cost = float(outcome.get('cost', 0.0))
            else:
                summary = str(outcome)

        finished = self.clock()
        if self.store is not None:
            self.store.finish_run(
                run.run_id,
                state=state,
                steps_used=context.steps_used,
                cost=cost,
                summary=summary,
                finished_at=finished,
            )
        return {
            'run_id': run.run_id,
            'agent_id': agent_id,
            'role': spec.role.value,
            'goal': goal,
            'state': state.value,
            'steps_used': context.steps_used,
            'cost': cost,
            'summary': summary,
            'created_at': stamp,
            'finished_at': finished,
        }

    # ------------------------------------------------------------------ comparing
    def compare(self, single: dict[str, Any], multi: dict[str, Any]) -> dict[str, Any]:
        """Compare a one-planner run with a multi-agent run.

        This is the acceptance evidence for F6-05: the numbers are reported as
        they were measured, and no claim of superiority is made.
        """
        def _counts(payload: dict[str, Any]) -> dict[str, Any]:
            return {
                'actions': int(payload.get('actions', 0)),
                'tool_calls': int(payload.get('tool_calls', 0)),
                'cost': float(payload.get('cost', 0.0)),
                'agents': int(payload.get('agents', 1)),
            }

        one = _counts(single)
        many = _counts(multi)
        return {
            'single_planner': one,
            'multi_agent': many,
            'difference': {
                'actions': many['actions'] - one['actions'],
                'tool_calls': many['tool_calls'] - one['tool_calls'],
                'cost': round(many['cost'] - one['cost'], 6),
            },
            'note': (
                'the comparison reports measured numbers only; it does not claim '
                'that the multi-agent mode is better'
            ),
        }

    # ------------------------------------------------------------------ reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest per-capability status of this engine."""
        return capability_report(self)


def capability_report(orchestrator: AgentOrchestrator | None = None) -> dict[str, Any]:
    """The honest per-capability status of the multi-agent engine.

    Without an instance the static facts are reported and the agent counter is
    zero, because no engine is attached.
    """
    agents = orchestrator.gateway.agents() if orchestrator is not None else {}
    return {
        'phase': 6,
        'status': 'available',
        'max_agents': orchestrator.max_agents if orchestrator is not None else DEFAULT_MAX_AGENTS,
        'agents_registered': len(agents),
        'agents': {
            agent_id: {
                'role': spec.role.value,
                'read_only': spec.read_only,
                'allowed_scopes': list(spec.allowed_scopes),
                'max_steps': spec.max_steps,
            }
            for agent_id, spec in agents.items()
        },
        'features': {
            'bounded_spawning': 'available',
            'shared_leases': 'available',
            'central_gateway': 'available',
            'agent_to_agent_approval': 'not_implemented',
            'unbounded_spawning': 'not_implemented',
        },
        'notes': [
            'Every side effect goes through the central permission gateway.',
            'An agent can never approve its own action, and no agent can approve another.',
            'Agents are read-only unless explicitly created otherwise.',
            'Spawning is bounded and one level deep.',
        ],
    }


class AgentStack(BaseModel):
    """The assembled multi-agent engine, for the integrator."""

    model_config = ConfigDict(extra='forbid', arbitrary_types_allowed=True)

    store: AgentStore
    gateway: PermissionGateway
    leases: LeaseManager
    orchestrator: AgentOrchestrator


def build_agent_stack(
    db: Any,
    *,
    owner_id: str = 'local-owner',
    executor: Callable[[GatewayRequest], dict[str, Any]] | None = None,
    registry: ToolRegistry | None = None,
    workspace: Path | None = None,
    stopped: Callable[[], bool] | None = None,
    stop_marker: Callable[[], int] | None = None,
    audit: Any = None,
    max_agents: int = DEFAULT_MAX_AGENTS,
    clock: Callable[[], float] = now,
) -> AgentStack:
    """Factory for the integrator: one store, one gateway, one lease manager.

    The gateway is the only object that can execute an agent side effect, and
    the executor it is given is expected to be the ordinary tool broker.
    """
    store = AgentStore(db)
    gateway = PermissionGateway(
        owner_id=owner_id,
        executor=executor,
        registry=registry,
        workspace=workspace,
        stopped=stopped,
        stop_marker=stop_marker,
        audit=audit,
        clock=clock,
    )
    leases = LeaseManager(store, clock=clock)
    orchestrator = AgentOrchestrator(
        gateway=gateway,
        leases=leases,
        store=store,
        owner_id=owner_id,
        max_agents=max_agents,
        clock=clock,
    )
    return AgentStack(store=store, gateway=gateway, leases=leases, orchestrator=orchestrator)


__all__ = [
    'DEFAULT_MAX_AGENTS',
    'DEFAULT_MAX_STEPS',
    'AgentContext',
    'AgentOrchestrator',
    'AgentStack',
    'build_agent_stack',
]

