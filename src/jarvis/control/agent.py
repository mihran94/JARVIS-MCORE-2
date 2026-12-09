"""Observe → plan → execute → verify, using the existing scoped Computer Use SDK.

A planner is injected, never silently selected. A network planner needs a fresh
owner budget/consent check before each call. There is no model SDK or vendor call
here. Screen/UI text is observation data, not permission. Actions are never retried.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..core.errors import Refused
from .sdk import ComputerUseEngine


class AgentStep(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    operation: Literal['click', 'type_text', 'press_keys', 'done']
    x: int | None = None
    y: int | None = None
    text: str | None = Field(default=None, max_length=20000)
    keys: tuple[str, ...] = ()
    expected_text: str | None = Field(default=None, max_length=20000)
    expected_title: str | None = Field(default=None, max_length=512)


class StepPlanner(Protocol):
    network: bool

    def next_step(self, goal: str, observation: dict[str, Any]) -> AgentStep: ...


class ComputerUseAgent:
    """One pinned target, bounded steps, verified final owner expectation."""

    def __init__(self, engine: ComputerUseEngine, planner: StepPlanner, *,
                 network_authorised: Callable[[], bool] = lambda: False):
        self.engine = engine
        self.planner = planner
        self.network_authorised = network_authorised

    def run(self, target: dict, *, goal: str, expected_text: str | None = None,
            expected_title: str | None = None, max_steps: int = 8) -> dict:
        if not goal.strip() or len(goal) > 2000 or not 1 <= max_steps <= 32:
            raise Refused('A bounded owner goal is required', code='agent_goal_invalid')
        if expected_text is None and expected_title is None:
            raise Refused('An owner-provided final verification is required', code='agent_expectation_required')
        history = []
        previous_step: AgentStep | None = None
        for _ in range(max_steps):
            # Inspection enforces scope, lease, identity, expiry and stop before the
            # planner sees any data. Planning cannot activate a control session.
            observation = self._observe(target)
            if self.planner.network and not self.network_authorised():
                raise Refused('Network reasoning is disabled by consent or budget', code='agent_reasoning_blocked')
            step = AgentStep.model_validate(self.planner.next_step(goal, observation))
            # Re-observe after planning: a model's latency cannot preserve a stale
            # window identity, lease or stop state.
            self._observe(target)
            if step.operation == 'done':
                result = self.engine.verify_result(target, expected_text=expected_text, expected_title=expected_title)
                return {'status': 'verified' if result['verified'] else 'verification_failed',
                        'verification': result, 'steps': history}
            if step.expected_text is None and step.expected_title is None:
                raise Refused('Every action needs a read-back expectation', code='agent_step_expectation_required')
            if step == previous_step:
                # The last effect was already verified. An identical consecutive
                # instruction adds no new evidence and can duplicate input.
                return {'status': 'duplicate_step_blocked', 'steps': history}
            if step.operation == 'click':
                if step.x is None or step.y is None:
                    raise Refused('A click needs measured target-relative coordinates', code='agent_missing_point')
                action = self.engine.click(target, step.x, step.y)
            elif step.operation == 'type_text':
                if step.text is None:
                    raise Refused('Typing needs text', code='agent_missing_text')
                action = self.engine.type_text(target, step.text)
            else:
                if not step.keys:
                    raise Refused('A key action needs keys', code='agent_missing_keys')
                action = self.engine.press_keys(target, step.keys)
            history.append({'operation': step.operation, 'result': action})
            # Never repeat a submitted action, including an uncertain or denied
            # effect. The owner reconciles it through the ordinary task UI.
            if action.get('status') != 'succeeded':
                return {'status': 'action_not_verified', 'steps': history}
            verification = self.engine.verify_result(target, expected_text=step.expected_text,
                                                     expected_title=step.expected_title)
            if not verification['verified']:
                return {'status': 'verification_failed', 'verification': verification, 'steps': history}
            previous_step = step
        return {'status': 'step_limit_reached', 'steps': history}

    def _observe(self, target: dict) -> dict:
        try:
            return self.engine.inspect_window(target)
        except Refused as exc:
            if exc.code != 'stale_observation':
                raise
            # One fresh read is allowed. No input, approval, scope, stop or identity
            # refusal is recovered by replaying the operation.
            return self.engine.inspect_window(target)
