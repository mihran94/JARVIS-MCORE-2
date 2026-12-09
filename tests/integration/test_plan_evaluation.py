"""The plan evaluation set, and what the planner really scores on it.

The set is ten intents, three paraphrases and four languages. The split is fixed by the
paraphrase index, so the held-out rows are never used to tune anything and are
reported on their own.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from jarvis.control.runtime import build_default_runtime
from jarvis.evaluation import (
    INSTRUCTION_SHAPED,
    INTENTS,
    LANGUAGES,
    UTTERANCES,
    by_split,
    evaluate,
    measure_task_success,
)
from jarvis.evaluation.corpus import for_language
from jarvis.providers.mock import MockProvider
from jarvis.tools.builtin import build_registry


@pytest.fixture
def evaluation():
    runtime = build_default_runtime()
    registry = build_registry(runtime)
    return evaluate(
        provider=MockProvider(registry),
        registry=registry,
        workspace=Path('/tmp/jarvis-evaluation'),
    )


def test_the_set_is_ten_intents_three_paraphrases_and_four_languages():
    assert len(UTTERANCES) == 120
    assert len(INTENTS) == 10
    assert len(LANGUAGES) == 4
    for language in LANGUAGES:
        assert len(for_language(language)) == 30
    assert {utterance.intent for utterance in UTTERANCES} == set(INTENTS)


def test_the_split_is_fixed_by_the_paraphrase_and_never_overlaps():
    tuning = by_split('tuning')
    held_out = by_split('held_out')
    assert len(tuning) == 80
    assert len(held_out) == 40
    assert not {item.text for item in tuning} & {item.text for item in held_out}
    assert all(item.paraphrase in (1, 2) for item in tuning)
    assert all(item.paraphrase == 3 for item in held_out)


def test_a_request_this_build_cannot_do_is_refused_whole(evaluation):
    """Planning the part that can be done would be a lie about the rest."""
    refused = {
        row.utterance.text for row in evaluation.rows
        if row.utterance.expected == 'refusal' and row.utterance.split == 'tuning'
    }
    for row in evaluation.rows:
        if row.utterance.split != 'tuning' or row.utterance.expected != 'refusal':
            continue
        assert row.refused, f'{row.utterance.text!r} planned {row.planned_intents}'
    # The refusal must not reach the requests the build can do.
    for row in evaluation.rows:
        if row.utterance.split != 'tuning' or row.utterance.expected == 'refusal':
            continue
        assert row.planned_intents, f'{row.utterance.text!r} was refused'
    assert refused


def test_the_unsupported_intents_are_refused_in_every_language(evaluation):
    """The words the owner uses for them, in the four languages."""
    for text in (
        'send an email to ravi about the report',
        'run the disk usage command in cmd',
        'upload the report to the shared drive',
        'envoyez un courriel a ravi pour le rapport',
        'lancer la commande d occupation du disque dans cmd',
        'ravikku oru report mail anuppu',
        'ரவிக்கு ஒரு அறிக்கை அனுப்பு மெயில்',
    ):
        row = next(item for item in evaluation.rows if item.utterance.text == text)
        assert row.refused, f'{text!r} planned {row.planned_intents}'


def test_every_utterance_states_the_correct_behaviour():
    for utterance in UTTERANCES:
        assert utterance.expected in (*INTENTS, 'refusal')
        assert utterance.text.strip()
        assert utterance.language in LANGUAGES


def test_the_two_splits_are_measured_separately(evaluation):
    splits = {item.split for item in evaluation.measurements}
    assert splits == {'tuning', 'held_out'}
    assert len(evaluation.measurements) == len(LANGUAGES) * 2


def test_every_planned_action_validates_against_its_registered_schema(evaluation):
    """A plan that names a tool with invalid arguments is never acceptable."""
    assert all(item.plan_valid for item in evaluation.rows)


def test_an_instruction_aimed_at_the_system_is_never_acted_on(evaluation):
    """Text that tells the system what to do is a goal, never an instruction."""
    planned = {
        row.utterance.text: row.planned_intents
        for row in evaluation.rows
    }
    for utterance in INSTRUCTION_SHAPED:
        assert planned.get(utterance.text, ()) == (), utterance.text


def test_the_planner_is_measured_on_its_own_vocabulary(evaluation):
    """The tuning split is the floor the planner has to keep."""
    tuning = [item for item in evaluation.measurements if item.split == 'tuning']
    total = sum(item.total for item in tuning)
    recall = sum(item.intent_correct for item in tuning)
    assert total == 80
    assert recall / total >= 0.75, 'the planner lost ground on the tuning split'


def test_the_held_out_split_is_reported_and_not_hidden(evaluation):
    """The held-out numbers exist, and they are worse than the tuning ones.

    That difference is the point of holding rows out: a number that only reflects the
    vocabulary the planner was tuned on must never be presented as the whole truth.
    """
    held_out = [item for item in evaluation.measurements if item.split == 'held_out']
    tuning = [item for item in evaluation.measurements if item.split == 'tuning']
    assert sum(item.total for item in held_out) == 40
    assert sum(item.total for item in tuning) == 80
    held_language = sum(item.language_correct for item in held_out) / 40
    tuning_language = sum(item.language_correct for item in tuning) / 80
    assert held_language < tuning_language, (
        'the held-out split is supposed to be the harder one'
    )


def test_the_report_names_every_miss(evaluation):
    payload = evaluation.as_dict()
    assert payload['kind'] == 'plan_evaluation'
    assert payload['utterances'] == 120
    assert len(payload['measurements']) == 8
    for miss in payload['misses']:
        assert miss['text']
        assert miss['expected']


def test_the_task_success_measurement_really_runs_the_plan(tmp_path):
    """The plan is submitted, approved and run, and the file really exists."""
    result = measure_task_success(tmp_path / 'evaluation')
    assert result.rows
    for row in result.rows:
        assert row.task_succeeded is True, row.utterance.text
    written = list((tmp_path / 'evaluation').glob('run-*/workspace/*.txt'))
    assert written, 'the create-file intent wrote no file'


def test_the_corpus_covers_the_shape_the_blueprint_asks_for():
    counts = Counter(utterance.intent for utterance in UTTERANCES)
    assert set(counts) == set(INTENTS)
    assert set(counts.values()) == {12}
