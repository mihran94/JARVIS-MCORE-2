from types import SimpleNamespace

import pytest

from jarvis.control.agent import AgentStep, ComputerUseAgent
from jarvis.core.errors import Refused


class Engine:
    def __init__(self):
        self.actions = []
        self.text = ''
        self.stopped = False
        self.next_status = 'succeeded'

    def inspect_window(self, target):
        if self.stopped:
            raise Refused('stopped')
        return {'text': self.text, 'untrusted': True}

    def type_text(self, target, text):
        self.actions.append(text)
        self.text = text
        return {'status': self.next_status}

    def verify_result(self, target, *, expected_text=None, expected_title=None):
        return {'verified': expected_text == self.text}


def planner(steps, *, network=False):
    queue = iter(steps)
    calls = []

    def next_step(goal, observation):
        calls.append(observation)
        return next(queue)

    return SimpleNamespace(network=network, next_step=next_step, calls=calls)


def test_every_effect_is_verified_then_the_owner_expectation_is_checked():
    engine = Engine()
    plan = planner([AgentStep(operation='type_text', text='தமிழ்', expected_text='தமிழ்'), AgentStep(operation='done')])
    result = ComputerUseAgent(engine, plan).run({}, goal='type the supplied text', expected_text='தமிழ்')
    assert result['status'] == 'verified' and engine.actions == ['தமிழ்']


@pytest.mark.parametrize('status', ['awaiting_approval', 'uncertain', 'failed'])
def test_an_unverified_effect_is_never_retried(status):
    engine = Engine()
    engine.next_status = status
    plan = planner([AgentStep(operation='type_text', text='x', expected_text='x')])
    result = ComputerUseAgent(engine, plan).run({}, goal='type x', expected_text='x')
    assert result['status'] == 'action_not_verified' and engine.actions == ['x']
    assert len(plan.calls) == 1


def test_zero_budget_blocks_network_reasoning_before_planner_call():
    plan = planner([], network=True)
    with pytest.raises(Refused, match='budget'):
        ComputerUseAgent(Engine(), plan).run({}, goal='type x', expected_text='x')
    assert not plan.calls


def test_identical_consecutive_verified_step_is_not_dispatched_twice():
    engine = Engine()
    step = AgentStep(operation='type_text', text='example', expected_text='example')
    plan = planner([step, step])

    result = ComputerUseAgent(engine, plan).run({}, goal='type example once', expected_text='example')

    assert result['status'] == 'duplicate_step_blocked'
    assert len(result['steps']) == 1
    assert engine.actions == ['example']


def test_a_stop_during_planning_blocks_action_dispatch():
    engine = Engine()

    def stop_and_plan(goal, observation):
        engine.stopped = True
        return AgentStep(operation='type_text', text='x', expected_text='x')

    with pytest.raises(Refused):
        ComputerUseAgent(engine, SimpleNamespace(network=False, next_step=stop_and_plan)).run({}, goal='type x', expected_text='x')
    assert not engine.actions


def test_a_model_cannot_claim_success_against_a_different_owner_expectation():
    result = ComputerUseAgent(Engine(), planner([AgentStep(operation='done')])).run({}, goal='type x', expected_text='x')
    assert result['status'] == 'verification_failed'


def test_stale_observation_can_be_refreshed_once_without_replaying_input():
    engine = Engine()
    original = engine.inspect_window
    calls = []

    def inspect(target):
        calls.append(target)
        if len(calls) == 1:
            raise Refused('stale', code='stale_observation')
        return original(target)

    engine.inspect_window = inspect
    result = ComputerUseAgent(engine, planner([AgentStep(operation='done')])).run({}, goal='verify empty', expected_text='')
    assert result['status'] == 'verified' and not engine.actions and len(calls) == 3
