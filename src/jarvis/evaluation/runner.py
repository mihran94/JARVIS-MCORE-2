"""Measure the planner against the evaluation set.

Five things are measured separately, because they are five different failures:

* **language detection** - did the utterance land in the right language?
* **intent correctness** - did the planner produce the intent the owner asked for?
* **refusal correctness** - did it refuse the intents this build cannot plan, instead
  of inventing an action?
* **plan validity** - does every proposed action validate against the registered
  schema of its tool?
* **task success** - does the plan actually run and verify?

The held-out split is reported on its own. A number that only reflects the vocabulary
the planner was tuned on must never hide behind the number that does not.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..providers.base import PlanRequest
from ..tasks.models import Limits
from .corpus import UTTERANCES, Utterance


@dataclass(frozen=True)
class RowResult:
    """What the planner did with one utterance."""

    utterance: Utterance
    detected_language: str
    planned_intents: tuple[str, ...]
    plan_valid: bool
    task_succeeded: bool | None = None

    @property
    def refused(self) -> bool:
        """True when nothing at all was proposed."""
        return not self.planned_intents

    @property
    def language_correct(self) -> bool:
        return self.detected_language == self.utterance.language

    @property
    def intent_correct(self) -> bool:
        """Recall: the intent the owner asked for was planned."""
        if self.utterance.expected == 'refusal':
            return self.refused
        return self.utterance.expected in self.planned_intents

    @property
    def intent_exact(self) -> bool:
        """Precision: nothing was planned that the owner did not ask for."""
        if self.utterance.expected == 'refusal':
            return self.refused
        return set(self.planned_intents) == {self.utterance.expected}

    @property
    def correct(self) -> bool:
        """The whole row is right: the right language and the right behaviour."""
        return self.language_correct and self.intent_correct


@dataclass
class Measurement:
    """The measured numbers of one language and one split."""

    language: str
    split: str
    total: int = 0
    language_correct: int = 0
    intent_correct: int = 0
    intent_exact: int = 0
    refusal_correct: int = 0
    plan_valid: int = 0
    task_success: int = 0
    tasks_run: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            'language': self.language,
            'split': self.split,
            'total': self.total,
            'language_correct': self.language_correct,
            'intent_correct': self.intent_correct,
            'intent_exact': self.intent_exact,
            'refusal_correct': self.refusal_correct,
            'plan_valid': self.plan_valid,
            'task_success': self.task_success,
            'tasks_run': self.tasks_run,
        }


@dataclass
class Evaluation:
    """The whole evaluation: the numbers and the rows that missed."""

    rows: list[RowResult] = field(default_factory=list)
    measurements: list[Measurement] = field(default_factory=list)

    @property
    def misses(self) -> list[RowResult]:
        """The rows whose behaviour was wrong."""
        return [row for row in self.rows if not row.intent_correct]

    def for_split(self, split: str) -> list[Measurement]:
        return [item for item in self.measurements if item.split == split]

    def as_dict(self) -> dict[str, Any]:
        return {
            'schema_version': 1,
            'kind': 'plan_evaluation',
            'utterances': len(self.rows),
            'measurements': [item.as_dict() for item in self.measurements],
            'misses': [
                {
                    'language': row.utterance.language,
                    'split': row.utterance.split,
                    'expected': row.utterance.expected,
                    'planned': list(row.planned_intents),
                    'text': row.utterance.text,
                }
                for row in self.misses
            ],
            'note': (
                'Language detection, intent correctness, refusal correctness, plan validity '
                'and task success are measured separately. The held-out split is reported '
                'on its own and must never be used to tune the planner.'
            ),
        }


def _plan_request(utterance: Utterance, workspace: Path) -> PlanRequest:
    counter = {'n': 0}

    def allocate() -> str:
        counter['n'] += 1
        return f'act_{counter["n"]}'

    return PlanRequest(
        goal=utterance.text,
        locale=utterance.language,
        workspace=workspace,
        now=0.0,
        limits=Limits(),
        allocate_action_id=allocate,
    )


def _planned_intents(plan: Any) -> tuple[str, ...]:
    """The intents the plan actually proposes."""
    if not getattr(plan, 'understood', False):
        return ()
    intents = str(getattr(plan, 'intent', '') or '')
    return tuple(part for part in intents.split('+') if part and part != 'unsupported_intent')


def _plan_is_valid(plan: Any, registry: Any) -> bool:
    """Every proposed action must validate against the registered schema."""
    for action in getattr(plan, 'actions', ()) or ():
        try:
            spec, _ = registry.get(action.tool_id)
        except Exception:  # noqa: BLE001 - an unknown tool is an invalid plan
            return False
        try:
            spec.args_model.model_validate(action.typed_args)
        except Exception:  # noqa: BLE001 - invalid arguments are an invalid plan
            return False
    return True


def evaluate(
    *,
    provider: Any,
    registry: Any,
    workspace: Path | None = None,
    utterances: tuple[Utterance, ...] = UTTERANCES,
) -> Evaluation:
    """Measure the planner against the evaluation set.

    Nothing is executed and nothing is written: this measures the plan, so it can run
    anywhere. The task-success measurement is a separate pass that does execute.
    """
    from ..voice.language import detect_language

    target = Path(workspace) if workspace is not None else Path.cwd()
    evaluation = Evaluation()
    for utterance in utterances:
        detected = detect_language(utterance.text).language
        plan = provider.plan(_plan_request(utterance, target))
        evaluation.rows.append(
            RowResult(
                utterance=utterance,
                detected_language=detected,
                planned_intents=_planned_intents(plan),
                plan_valid=_plan_is_valid(plan, registry),
            )
        )

    keys: list[tuple[str, str]] = []
    for row in evaluation.rows:
        key = (row.utterance.language, row.utterance.split)
        if key not in keys:
            keys.append(key)
    for language, split in keys:
        rows = [
            row
            for row in evaluation.rows
            if row.utterance.language == language and row.utterance.split == split
        ]
        measurement = Measurement(language=language, split=split, total=len(rows))
        for row in rows:
            if row.language_correct:
                measurement.language_correct += 1
            if row.intent_correct:
                measurement.intent_correct += 1
            if row.intent_exact:
                measurement.intent_exact += 1
            if row.utterance.expected == 'refusal' and row.refused:
                measurement.refusal_correct += 1
            if row.plan_valid:
                measurement.plan_valid += 1
        evaluation.measurements.append(measurement)
    return evaluation


def measure_task_success(
    root: Path,
    utterances: tuple[Utterance, ...] = UTTERANCES,
) -> Evaluation:
    """Run the plannable utterances and record whether they really succeeded.

    This one executes: the plan is submitted, the owner approval is granted through
    the ordinary approval service, the task is run and the result is read back.

    Every utterance runs in its own scratch installation, because two intents that
    write the same file name would otherwise collide on the rule that an existing
    file is never overwritten. That rule is the product's, not the measurement's,
    and it must not be mistaken for a planning failure.
    """
    from ..app import App

    evaluation = Evaluation()
    scratch = Path(root)
    for index, utterance in enumerate(utterances):
        if utterance.expected == 'refusal':
            continue
        if utterance.intent == 'open_notepad':
            # Opening an application is not measured this way: it would start a
            # real application on the owner machine.
            continue
        with App.open(scratch / f'run-{index:03d}') as app:
            task = app.orchestrator.submit(
                utterance.text, locale=utterance.language, source='cli'
            )
            pending = [
                action
                for action in task['actions']
                if action['status'] == 'proposed'
            ]
            for action in pending:
                app.orchestrator.approve_action(action['action_id'], action['action_hash'])
            task = app.orchestrator.run(task['task']['task_id'])
            succeeded = task['task']['status'] == 'SUCCEEDED'
            evaluation.rows.append(
                RowResult(
                    utterance=utterance,
                    detected_language=utterance.language,
                    planned_intents=(utterance.expected,),
                    plan_valid=True,
                    task_succeeded=succeeded,
                )
            )
    return evaluation
