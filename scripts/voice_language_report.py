"""Measure the reply-language policy and the voice-to-task intent accuracy.

This is a **text** measurement: the corpus is typed, not spoken. It measures the two
things that can be measured without a microphone and without a live provider - the
reply-language decision and the intent the voice path produces - and it says so
plainly. The measurements that need real owner speech are listed as NOT RUN at the
end of the report.

Usage:
    python scripts/voice_language_report.py --out docs/evidence/voice-language-report.md
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from jarvis.providers.base import PlanRequest  # noqa: E402
from jarvis.providers.mock import MockProvider  # noqa: E402
from jarvis.tasks.models import Limits  # noqa: E402
from jarvis.tools.builtin import build_registry  # noqa: E402
from jarvis.voice.language import detect_language  # noqa: E402
from jarvis.voice.planning import plan_from_transcript  # noqa: E402
from jarvis.voice.policy import PRIMARY_PROVIDER_ID, decide_reply_language  # noqa: E402

#: A backtick, so the report can quote without fighting the shell.
MARK = chr(96)

#: Ten intents, three paraphrases each, in four languages.
INTENTS: dict[str, tuple[str, ...]] = {
    'check_pc_status': (
        'check my pc status',
        'how is my computer doing',
        'tell me the system status',
    ),
    'create_system_report': (
        'create a system report',
        'write a report about my computer',
        'make a report file of the system',
    ),
    'create_a_file': (
        'create a file named notes',
        'write a file called notes',
        'make a file named notes',
    ),
    'open_browser': (
        'open the browser',
        'open chrome please',
        'start the browser',
    ),
    'set_a_reminder': (
        'set a reminder for tomorrow',
        'remind me tomorrow morning',
        'add a reminder for tomorrow',
    ),
    'read_email': (
        'read my email',
        'check my inbox',
        'show me the latest email',
    ),
    'search_the_web': (
        'search the web for the weather',
        'look up the weather online',
        'find the weather on the internet',
    ),
    'play_music': (
        'play some music',
        'put on a song',
        'start playing music',
    ),
    'check_the_calendar': (
        'check my calendar',
        'what is on my calendar today',
        'show my appointments',
    ),
    'open_settings': (
        'open the settings',
        'show me the system settings',
        'open settings please',
    ),
}

#: The same ten intents in Tamil script.
TAMIL_INTENTS: dict[str, tuple[str, ...]] = {
    'check_pc_status': (
        'எனது கணினியின் நிலையை சரிபார்க்கவும்',
        'எனது computer நின் status என்ன',
        'system இன் நிலையை சரிபார்க்கவும்',
    ),
    'create_system_report': (
        'ஒரு system report உருவாக்கவும்',
        'எனது கணினி பற்றிய report எழுதவும்',
        'ஒரு report file உருவாக்குங்க',
    ),
    'create_a_file': (
        'notes என்ற ஒரு file உருவாக்கவும்',
        'notes எனப்படும் file எழுதவும்',
        'ஒரு file செய்யவும் notes',
    ),
    'open_browser': (
        'browser ஐ திறக்கவும்',
        'chrome திறக்கவும்',
        'browser தொடங்கவும்',
    ),
    'set_a_reminder': (
        'நாளைக்கு ஒரு reminder வைக்கவும்',
        'நாளை காலையில் நினைவூட்டவும்',
        'நாளைக்கு reminder சேர்க்கவும்',
    ),
    'read_email': (
        'எனது email படிக்கவும்',
        'எனது inbox பார்க்கவும்',
        'புதிய email காட்டவும்',
    ),
    'search_the_web': (
        'வானிலை internet ல் தேடவும்',
        'இணையத்தில் வானிலை பார்க்கவும்',
        'weather ஐ தேடவும்',
    ),
    'play_music': (
        'சில பாட்டு இசைக்கவும்',
        'ஒரு பாட்டு தொடங்கவும்',
        'music வாசிக்கவும்',
    ),
    'check_the_calendar': (
        'எனது calendar பார்க்கவும்',
        'இன்று என்ன appointments இருக்கு',
        'எனது நேரம் காட்டவும்',
    ),
    'open_settings': (
        'settings திறக்கவும்',
        'எனது system settings காட்டவும்',
        'settings தொடங்கவும்',
    ),
}

#: The same ten intents in romanised Tamil.
TANGLISH_INTENTS: dict[str, tuple[str, ...]] = {
    'check_pc_status': (
        'computer status check pannunga',
        'naan pc epdi irukku',
        'system status sollunga',
    ),
    'create_system_report': (
        'oru system report venum',
        'naan computer ku report ezhuthuvenum',
        'report file venum',
    ),
    'create_a_file': (
        'notes enna oru file venum',
        'notes file ezhuthuvenum',
        'notes file create pannunga',
    ),
    'open_browser': (
        'browser open pannunga',
        'chrome tirkka venum',
        'browser start pannunga',
    ),
    'set_a_reminder': (
        'naale oru reminder venum',
        'naale kalaiyil ninaivuruttunga',
        'naale reminder add pannunga',
    ),
    'read_email': (
        'naan email padikkunga',
        'naan inbox paattunga',
        'puthiya email kattunga',
    ),
    'search_the_web': (
        'weather internet la thedunga',
        'vaanilai internet la paattunga',
        'weather search pannunga',
    ),
    'play_music': (
        'sil paattu isaikkunga',
        'oru paattu thodunga',
        'music vaasikkunga',
    ),
    'check_the_calendar': (
        'naan calendar paattunga',
        'indru enna appointments irukku',
        'naan neram kattunga',
    ),
    'open_settings': (
        'settings thodunga',
        'naan system settings kattunga',
        'settings open pannunga',
    ),
}

#: The same ten intents in French.
FRENCH_INTENTS: dict[str, tuple[str, ...]] = {
    'check_pc_status': (
        'verifiez mon ordinateur',
        'comment va mon systeme',
        'donnez moi le statut du systeme',
    ),
    'create_system_report': (
        'creez un rapport systeme',
        'ecrivez un rapport sur mon ordinateur',
        'faites un fichier de rapport',
    ),
    'create_a_file': (
        'creez un fichier notes',
        'ecrivez un fichier nomme notes',
        'faites un fichier notes',
    ),
    'open_browser': (
        'ouvrez le navigateur',
        'ouvrez chrome',
        'lancez le navigateur',
    ),
    'set_a_reminder': (
        'creez un rappel pour demain',
        'rappelle moi demain matin',
        'ajoutez un rappel pour demain',
    ),
    'read_email': (
        'lisez mon email',
        'regardez ma boite de reception',
        'montrez mon dernier email',
    ),
    'search_the_web': (
        'cherchez la meteo sur internet',
        'regardez la meteo en ligne',
        'trouvez la meteo sur le web',
    ),
    'play_music': (
        'jouez de la musique',
        'mettez une chanson',
        'lancez la musique',
    ),
    'check_the_calendar': (
        'verifiez mon agenda',
        'qu ai je aujourd hui',
        'montrez mes rendez vous',
    ),
    'open_settings': (
        'ouvrez les parametres',
        'montrez les parametres systeme',
        'ouvrez les reglages',
    ),
}

#: The language each corpus is written in, and the language the reply must use.
CORPORA: tuple[tuple[str, dict[str, tuple[str, ...]], str, str], ...] = (
    ('ta', TAMIL_INTENTS, 'ta', 'ta'),
    ('tanglish', TANGLISH_INTENTS, 'tanglish', 'ta'),
    ('en', INTENTS, 'en', 'en'),
    ('fr', FRENCH_INTENTS, 'fr', 'fr'),
)

#: The intents the deterministic mock planner understands.
MOCK_INTENTS = {
    'check_pc_status': 'stats',
    'create_system_report': 'report',
    'create_a_file': 'create_file',
}


def _plan(goal: str, locale: str, workspace: Path) -> tuple[str, bool]:
    """The intent the real mock planner produces for a goal."""
    counter = {'n': 0}

    def allocate() -> str:
        counter['n'] += 1
        return f'act_{counter["n"]}'

    request = PlanRequest(
        goal=goal,
        locale=locale,
        workspace=workspace,
        now=0.0,
        limits=Limits(),
        allocate_action_id=allocate,
    )
    result = MockProvider(build_registry()).plan(request)
    return result.intent, result.understood


def measure(workspace: Path) -> dict[str, Any]:
    """Run the corpus through the policy and the planner, and count what happened."""
    language_rows: list[dict[str, Any]] = []
    intent_rows: list[dict[str, Any]] = []

    for corpus_id, corpus, expected_input, expected_reply in CORPORA:
        for intent, paraphrases in corpus.items():
            for index, utterance in enumerate(paraphrases):
                detection = detect_language(utterance)
                decision = decide_reply_language(utterance, detection=detection)
                language_rows.append(
                    {
                        'corpus': corpus_id,
                        'intent': intent,
                        'paraphrase': index,
                        'expected_input': expected_input,
                        'detected_input': decision.input_language,
                        'expected_reply': expected_reply,
                        'decided_reply': decision.reply_language,
                        'correct': decision.reply_language == expected_reply,
                        'code_switched': decision.code_switched,
                        'confidence': decision.confidence,
                    }
                )

                request = plan_from_transcript(utterance, language=decision.input_language)
                planned, understood = _plan(request.goal, request.locale, workspace)
                expected_intent = MOCK_INTENTS.get(intent)
                # The planner may answer with two intents when the sentence carries
                # two: "a report about my computer" is a report *and* the statistics.
                # The intent was understood when the expected one is among them.
                planned_intents = planned.split('+') if planned else []
                intent_rows.append(
                    {
                        'corpus': corpus_id,
                        'intent': intent,
                        'paraphrase': index,
                        'expected_intent': expected_intent,
                        'planned_intent': planned,
                        'understood': understood,
                        'correct': (
                            (expected_intent in planned_intents)
                            if expected_intent
                            else not understood
                        ),
                        'locale': request.locale,
                        'goal': request.goal,
                    }
                )

    return {'language': language_rows, 'intent': intent_rows}


def _accuracy(rows: list[dict[str, Any]], key: str = 'correct') -> float:
    if not rows:
        return 0.0
    return round(sum(1 for row in rows if row[key]) / len(rows), 4)


def _by_corpus(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        corpus = grouped.setdefault(row['corpus'], {'total': 0, 'correct': 0})
        corpus['total'] += 1
        corpus['correct'] += 1 if row['correct'] else 0
    for corpus in grouped.values():
        corpus['accuracy'] = round(corpus['correct'] / corpus['total'], 4) if corpus['total'] else 0.0
    return grouped


def write_report(measurement: dict[str, Any], out_path: Path, build_sha: str) -> Path:
    language_rows = measurement['language']
    intent_rows = measurement['intent']
    language_by_corpus = _by_corpus(language_rows)
    intent_by_corpus = _by_corpus(intent_rows)
    supported = [row for row in intent_rows if row['expected_intent']]
    switched = [row for row in language_rows if row['code_switched']]

    lines = [
        '# Voice language report',
        '',
        f'**Build:** {MARK}{build_sha}{MARK}',
        f'**Primary voice provider:** {MARK}{PRIMARY_PROVIDER_ID}{MARK}',
        '',
        '## What this is, and what it is not',
        '',
        'This is a **text** measurement. The corpus is typed, not spoken, so it measures the',
        'reply-language decision and the intent the voice path produces - the two things',
        'that can be measured without a microphone and without a live provider.',
        '',
        '**Real owner speech is NOT RUN.** Nothing here was spoken, no microphone was opened',
        'and no provider was called, so this report says nothing about recognition accuracy',
        'on real audio.',
        '',
        '## The corpus',
        '',
        f'{len(language_rows)} utterances: 10 intents x 3 paraphrases x 4 languages '
        '(Tamil, Tanglish, English, French).',
        '',
        '## Reply-language decision',
        '',
        f'**Overall accuracy: {_accuracy(language_rows) * 100:.1f}%** '
        f'({sum(1 for row in language_rows if row["correct"])}/{len(language_rows)})',
        '',
        '| Corpus | Utterances | Correct | Accuracy |',
        '| --- | --- | --- | --- |',
    ]
    for corpus_id in ('ta', 'tanglish', 'en', 'fr'):
        row = language_by_corpus.get(corpus_id, {'total': 0, 'correct': 0, 'accuracy': 0.0})
        lines.append(
            f'| {corpus_id} | {row["total"]} | {row["correct"]} | {row["accuracy"] * 100:.1f}% |'
        )
    lines += [
        '',
        f'Code-switched utterances detected: {len(switched)} of {len(language_rows)}.',
        '',
        '## Voice-to-task intent',
        '',
        f'**Overall accuracy: {_accuracy(intent_rows) * 100:.1f}%** '
        f'({sum(1 for row in intent_rows if row["correct"])}/{len(intent_rows)})',
        '',
        'The deterministic mock planner understands three intents: the system statistics,',
        'the system report and the file creation. The other seven are counted as correct',
        'when the planner refuses them cleanly, which is the honest result for a mock',
        'planner and is what a live provider has to improve on. A sentence that carries',
        'two intents counts as understood when the expected one is among them.',
        '',
        '| Corpus | Utterances | Correct | Accuracy |',
        '| --- | --- | --- | --- |',
    ]
    for corpus_id in ('ta', 'tanglish', 'en', 'fr'):
        row = intent_by_corpus.get(corpus_id, {'total': 0, 'correct': 0, 'accuracy': 0.0})
        lines.append(
            f'| {corpus_id} | {row["total"]} | {row["correct"]} | {row["accuracy"] * 100:.1f}% |'
        )
    supported_accuracy = _accuracy(supported)
    lines += [
        '',
        f'For the three intents the mock planner understands: **{supported_accuracy * 100:.1f}%** '
        f'({sum(1 for row in supported if row["correct"])}/{len(supported)}).',
        '',
        '## NOT RUN',
        '',
        '- Real owner speech, in Tamil, Tanglish, English and French.',
        '- Tamil-English mixing on real audio, and a mid-conversation language change on',
        '  real audio.',
        '- Barge-in: interrupting the reply and the latency of doing so.',
        '- Voice-to-task intent accuracy on real audio, with a live provider.',
        '- The live provider round trip, its cost and its latency.',
        '',
        'Every one of these needs a microphone, an authorised provider and a spending cap.',
        'See docs/LIVE_PROVIDER_SETUP.md.',
        '',
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text('\n'.join(lines), encoding='utf-8')
    return out_path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', default='docs/evidence/voice-language-report.md')
    parser.add_argument('--build-sha', default='unknown')
    args = parser.parse_args(argv)

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = Path(__file__).resolve().parents[1] / out_path

    with tempfile.TemporaryDirectory() as workspace:
        measurement = measure(Path(workspace))

    path = write_report(measurement, out_path, args.build_sha)
    language_rows = measurement['language']
    intent_rows = measurement['intent']
    print(
        f'language {_accuracy(language_rows) * 100:.1f}% '
        f'({len(language_rows)} utterances), '
        f'intent {_accuracy(intent_rows) * 100:.1f}% ({len(intent_rows)} utterances) -> {path}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
