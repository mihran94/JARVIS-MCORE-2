"""The deterministic planner in the four acceptance languages.

The planner is a keyword mapper, so it has to know the words the owner actually
uses. These tests pin the Tamil, Tanglish, English and French phrasings, the word
orders that differ between them, and the refusal of a name that carries a path.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.providers.base import PlanRequest
from jarvis.providers.mock import MockProvider, _file_name
from jarvis.tasks.models import Limits
from jarvis.tools.builtin import build_registry


@pytest.fixture
def provider():
    return MockProvider(build_registry())


def plan(provider, goal: str, workspace: Path):
    counter = {'n': 0}

    def allocate() -> str:
        counter['n'] += 1
        return f'act_{counter["n"]}'

    request = PlanRequest(
        goal=goal,
        locale='en',
        workspace=workspace,
        now=0.0,
        limits=Limits(),
        allocate_action_id=allocate,
    )
    return provider.plan(request)


def test_english_finds_the_three_intents(provider, tmp_path: Path):
    assert plan(provider, 'check my pc status', tmp_path).intent == 'stats'
    assert plan(provider, 'create a system report', tmp_path).intent == 'report'
    assert plan(provider, 'create a file named notes', tmp_path).intent == 'create_file'


def test_tamil_finds_the_three_intents(provider, tmp_path: Path):
    assert plan(provider, 'எனது கணினியின் நிலையை சரிபார்க்கவும்', tmp_path).intent == 'stats'
    assert plan(provider, 'ஒரு system report உருவாக்கவும்', tmp_path).intent == 'report'
    assert plan(provider, 'notes என்ற ஒரு file உருவாக்கவும்', tmp_path).intent == 'create_file'


def test_tanglish_finds_the_three_intents(provider, tmp_path: Path):
    assert plan(provider, 'computer status check pannunga', tmp_path).intent == 'stats'
    assert plan(provider, 'oru system report venum', tmp_path).intent == 'report'
    assert plan(provider, 'notes enna oru file venum', tmp_path).intent == 'create_file'


def test_french_finds_the_three_intents(provider, tmp_path: Path):
    assert plan(provider, 'verifiez mon ordinateur', tmp_path).intent == 'stats'
    # A French report about the system carries both intents, and both are correct.
    assert 'report' in plan(provider, 'creez un rapport systeme', tmp_path).intent.split('+')
    assert plan(provider, 'creez un fichier notes', tmp_path).intent == 'create_file'


@pytest.mark.parametrize(
    'goal',
    [
        'create a file named notes',
        'ecrivez un fichier notes',
        'ஒரு file உருவாக்கு notes',
        'notes file create pannunga',
        'notes enna oru file venum',
        'notes எனப்படும் file எழுதவும்',
    ],
)
def test_the_file_name_is_the_same_in_every_word_order(goal: str):
    assert _file_name(goal) == 'notes'


def test_a_name_with_a_path_is_refused_and_never_trimmed():
    # The refusal is the security property: a traversal must block the task, not
    # turn into a harmless file name.
    assert _file_name('create a file named ../../escape with content "x"') is None


def test_a_path_elsewhere_in_the_goal_is_not_taken_as_the_name():
    # The name is still read, and the path is not mistaken for it. The workspace
    # tool guards the target it is given.
    assert _file_name('notes file create ../../escape') == 'notes'


def test_a_weather_request_is_not_a_status_request(provider, tmp_path: Path):
    # The Tanglish word for weather contains the word for status, so a plain
    # substring match would answer a weather request with the statistics.
    assert plan(provider, 'vaanilai internet la paattunga', tmp_path).intent == 'unsupported_intent'
