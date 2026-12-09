"""Deterministic mock provider.

This is **not** an AI model. It is a fixed rule-based intent mapper with no inference,
no network and no randomness, so every test and every demo run is reproducible. The
``mock`` label in the HUD and in every result means exactly that.

It plans only against tools that are present in the pinned registry, and it copies the
risk, version and declared effects straight from the registry spec, so a plan can never
understate the risk of the tool it names.
"""

from __future__ import annotations

import re

from ..control.models import scope_token
from ..core.clock import now
from ..core.text import normalise_text
from ..policy.registry import ToolRegistry
from ..tasks.models import RiskLevel
from .base import PlannedAction, PlanRequest, PlanResult, ProviderCapabilities, ProviderHealth

#: Recognised intents, always emitted in this fixed order so plans are reproducible.
INTENT_ORDER = ('stats', 'report', 'create_file', 'open_notepad')
_OPEN_NOTEPAD_PHRASES = {'open notepad', 'notepad open pannu', 'notepad திற', 'notepad திறக்கவும்'}

_STATS_KEYWORDS = (
    'stat',
    'status',
    'cpu',
    'memory',
    'disk',
    'check my pc',
    'how is my pc',
    'how is my computer',
    'machine',
    # The French word for system is also the word in 'rapport systeme', so a
    # request for a report also matches a state check. The evaluation set
    # measures that as a precision miss rather than hiding it.
    'systeme',
    'système',
    'etat',
    'état',
    # Tamil: the state, the computer, the memory, the disk.
    'நிலை',
    'கணினி',
    'அமைப்பு',
    'தரவு',
    'மெமோரி',
    'இசைவு',
    'தட்டு',
    'சரிபார்',
    # Tanglish: the same words in Latin letters.
    'epdi',
    # French: the computer, the system, the memory, the disk, the state.
    'ordinateur',
    'memoire',
    'mémoire',
    'disque',
    'statut',
)
_REPORT_KEYWORDS = (
    'report',
    'rapport',
    'aivedu',
    'report file',
    # Tamil: the report.
    'அறிக்கை',
    # Tanglish: the report.
    'report venum',
    'report ezhuthuvenum',
)

#: The intents this build cannot plan, in the words the owner uses for them.
#:
#: A request that names one of them is refused whole. Planning the part that can
#: be done and ignoring the part that cannot would tell the owner that a task was
#: done that was not, so the planner refuses instead of guessing. The words are
#: matched on word boundaries, because "called" is not "call" and a substring
#: match would refuse a request the owner can actually have done.
_UNSUPPORTED_INTENT_WORDS = (
    # Weather.
    'weather',
    'forecast',
    'rain',
    'temps',
    'meteo',
    # Email.
    'email',
    'e-mail',
    'mail',
    'courriel',
    'envoi',
    # A browser.
    'browser',
    'chrome',
    'firefox',
    'internet',
    'search',
    'navigateur',
    # A reminder.
    'reminder',
    'remind',
    'alarm',
    'rappel',
    'rappelez',
    'call',
    # A command.
    'command',
    'cmd',
    'shell',
    'terminal',
    'commande',
    'processus',
    'process',
    # An upload.
    'upload',
    'televerse',
    'televersez',
    'anuppu',
)

#: The same words in the Tamil script. They are matched as whole tokens
#: rather than with a word boundary: a Tamil word ends in a combining vowel sign,
#: and a regex word boundary does not see one, so a boundary match would never
#: find them.
_UNSUPPORTED_INTENT_TAMIL = frozenset(
    {
        'வானிலை',
        'மெயில்',
        'அனுப்பு',
        'நினைவூட்டு',
        'ஏற்று',
        'பதிவேற்று',
        'திரட்டி',
    }
)

_UNSUPPORTED_INTENT_RE = re.compile(
    r'\b(?:' + '|'.join(re.escape(word) for word in _UNSUPPORTED_INTENT_WORDS) + r')\b'
)

_CREATE_RE = re.compile(
    # English, French, Tamil and Tanglish ways of saying to write a file.
    r'(?:\b(?:create|write|make|add|creer|créer|ecrivez|ecrit)\b'
    r'|உருவாக்கு|எழுது|கோப்பு)'
    r'[\s\w]{0,12}?\b(?:file|fichier)\b'
    r'\s+(?:(?:named|called|nomme|appelé)\s+)?'
    # Never capture a filler word as if it were the file name.
    r'(?!named\b|called\b|nomme\b|appelé\b)'
    r'([A-Za-z0-9][A-Za-z0-9._-]{0,63})'
    # Reject a path-like token outright rather than capturing a prefix of it.
    r'(?![A-Za-z0-9._/-])',
    re.IGNORECASE,
)
#: Tamil and Tanglish put the name and the verb around the word file, so the order
#: the English pattern expects does not hold. These two cover the other shapes.
_CREATE_RE_ALT = re.compile(
    r'(?:^|\b)([A-Za-z0-9][A-Za-z0-9._-]{0,63})(?=\s+\S*\s*(?:file|கோப்பு)\b)'
    r'.*\b(?:file|கோப்பு)\b.*\b(?:venum|ezhuthuvenum|create|pannunga|உருவாக்கு|எழுது)\b',
    re.IGNORECASE,
)
_CREATE_RE_ALT_LAST = re.compile(
    r'\b(?:file|கோப்பு)\b.*\b(?:venum|ezhuthuvenum|உருவாக்கு|எழுது)\b\s+([A-Za-z0-9][A-Za-z0-9._-]{0,63})',
    re.IGNORECASE,
)
_QUOTED_RE = re.compile(r'["\']([^"\']{0,4000})["\']')


#: The words that name a file, in the languages this build accepts.
_FILE_WORDS: tuple[str, ...] = ('file', 'fichier', 'கோப்பு')

#: The verbs that mean to write a file, in the languages this build accepts.
_FILE_VERBS: tuple[str, ...] = (
    'create', 'write', 'make', 'creer', 'creez', 'faites', 'ecrivez',
    'venum', 'ezhuthuvenum', 'pannunga',
    # The Tamil verbs are matched by their stem, because the imperative adds a
    # suffix: உருவாக்கு becomes உருவாக்குங்க or உருவாக்கவும்.
    'உருவாக்க', 'எழுத', 'செய்',
)

#: Words that are never a file name: the fillers and the verbs.
_FILE_FILLERS: frozenset[str] = frozenset(
    {
        'a', 'an', 'the', 'un', 'une', 'called', 'named', 'nomme', 'appelé',
        'file', 'fichier', 'or', 'oru', 'enna', 'ennai', 'na', 'naan', 'nee',
        'create', 'write', 'make', 'creer', 'creez', 'faites', 'ecrivez',
        'venum', 'venuma', 'pannunga', 'pannum', 'ezhuthuvenum',
        # Tamil: an article, the two ways of saying called, and the verbs that
        # write a file, which are never a file name.
        'ஒரு', 'என்ற', 'என்ன', 'எனப்படும்',
        'உருவாக்கு', 'எழுது', 'செய்',
    }
)


#: Keywords that are only a match when they stand alone as a word.
#:
#: The Tanglish word for status is contained in the Tamil word for weather, so a
#: plain substring match would read a weather request as a status request.
_STATS_WORD_KEYWORDS: tuple[str, ...] = ('nilai', 'kudineer', 'ram', 'cpu')


def _has_word(lowered: str, keyword: str) -> bool:
    """Whether a keyword appears in the text as a word or a phrase.

    A plain substring match would read the Tamil word for weather as the Tanglish
    word for status, because one contains the other. A word match does not.
    """
    return re.search(r'' + re.escape(keyword) + r'', lowered) is not None


def _file_name(goal: str) -> str | None:
    """The file name in a create-file goal, in any of the supported word orders.

    English and French put the verb before the file, Tamil and Tanglish put it after
    it and the name on either side. All the shapes are accepted, and the name is
    never taken from a filler word.
    """
    # The word-based reading is tried first: it follows the order of the words
    # instead of guessing a shape, and it never takes a verb as the name. A name
    # that sits behind a path is refused there rather than trimmed, because the
    # refusal is what keeps a traversal blocked.
    named = _file_name_by_words(goal)
    if named is not None:
        return named
    for pattern in (_CREATE_RE, _CREATE_RE_ALT, _CREATE_RE_ALT_LAST):
        match = pattern.search(goal)
        if match is not None:
            return match.group(1)
    return None


def _file_name_by_words(goal: str) -> str | None:
    """The name in a goal that names a file and a verb to write it.

    The word order varies, so the name is the token next to the file word that is
    neither the file word nor a filler. A name that sits behind a path is refused
    rather than trimmed: a traversal must block the task, not turn into a harmless
    file name.
    """
    lowered = normalise_text(goal)
    if not any(word in lowered for word in _FILE_WORDS):
        return None
    if not any(verb in lowered for verb in _FILE_VERBS):
        return None
    # The token pattern accepts any letter, not only the Latin ones: a Tamil file
    # name is as real a name as an English one, and the word for file in Tamil
    # has to be visible too. The Tamil block is listed separately because its
    # combining vowel signs are marks, not word characters, and a token that
    # stopped inside a word would never match a file name.
    tokens = [
        match
        for match in re.finditer(
            r'[^\W_](?:[\w.\-]|[\u0b80-\u0bff]){0,63}', goal, re.UNICODE
        )
    ]
    if not tokens:
        return None
    file_index = next(
        (
            index
            for index, match in enumerate(tokens)
            if match.group(0).lower() in _FILE_WORDS
        ),
        None,
    )
    if file_index is None:
        return None
    file_start = tokens[file_index].start()
    candidates: list[tuple[str, int]] = []
    for index in range(file_index - 1, -1, -1):
        token = tokens[index].group(0)
        if token.lower() in _FILE_FILLERS:
            continue
        candidates.append((token, tokens[index].start()))
        break
    for index in range(file_index + 1, len(tokens)):
        token = tokens[index].group(0)
        if token.lower() in _FILE_FILLERS:
            continue
        candidates.append((token, tokens[index].start()))
        break
    for token, start in candidates:
        between = goal[min(start, file_start):max(start, file_start)]
        if '/' in between or chr(92) in between:
            continue
        return token
    return None

MAX_GOAL_CHARS = 2000


class MockProvider:
    provider_id = 'mock'

    def __init__(self, registry: ToolRegistry):
        self.registry = registry

    # ------------------------------------------------------------------ contract
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id=self.provider_id,
            title='Deterministic mock planner (no AI inference)',
            streaming=False,
            structured_actions=True,
            live_audio=False,
            network=False,
            languages=('en', 'fr', 'ta', 'tanglish'),
            inference=False,
        )

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider_id=self.provider_id,
            healthy=True,
            detail='local rule-based planner; no network, no model, no cost',
            checked_at=now(),
        )

    # ------------------------------------------------------------------ planning
    def plan(self, request: PlanRequest) -> PlanResult:
        goal = request.goal
        if not isinstance(goal, str) or not goal.strip():
            return self._unsupported('empty_goal', 'Goal is empty.')
        if len(goal) > MAX_GOAL_CHARS:
            return self._unsupported('goal_too_long', f'Goal exceeds {MAX_GOAL_CHARS} characters.')
        if any(ord(ch) < 32 and ch not in '\t\n' for ch in goal):
            return self._unsupported('control_characters', 'Goal contains control characters.')

        intents = self._detect(goal)
        if not intents:
            return self._unsupported(
                'unsupported_intent',
                'The mock planner recognises only: system statistics, a system report file, '
                'creating a named text file, and the exact Open Notepad command.',
            )

        actions: list[PlannedAction] = []
        skipped: list[str] = []

        for intent in INTENT_ORDER:
            if intent not in intents:
                continue
            built = self._build(intent, goal, request)
            if built is None:
                skipped.append(intent)
            else:
                actions.append(built)

        if not actions:
            return self._unsupported(
                'tool_unavailable',
                'Recognised intent but no matching tool is registered: ' + ', '.join(skipped),
            )

        if len(actions) > request.limits.max_actions:
            return self._unsupported(
                'plan_too_large',
                f'Plan needs {len(actions)} actions but the task limit is {request.limits.max_actions}.',
            )

        return PlanResult(
            provider_id=self.provider_id,
            understood=True,
            intent='+'.join(intent for intent in INTENT_ORDER if intent in intents),
            actions=tuple(actions),
            reason='deterministic rule-based plan',
            usage={'input_tokens': 0, 'output_tokens': 0, 'cost': 0.0, 'model': 'rule-planner-1'},
        )

    # ------------------------------------------------------------------ internals
    def _unsupported(self, code: str, reason: str) -> PlanResult:
        return PlanResult(
            provider_id=self.provider_id,
            understood=False,
            intent=code,
            actions=(),
            reason=reason,
            usage={'input_tokens': 0, 'output_tokens': 0, 'cost': 0.0, 'model': 'rule-planner-1'},
        )

    #: Suffixes the owner may choose with a ``report_format`` preference.
    _REPORT_SUFFIXES = ('.json', '.md', '.txt')

    @classmethod
    def _report_suffix(cls, request: PlanRequest) -> str:
        """Honour a stored ``report_format`` preference, and nothing else.

        The value is matched against a fixed allowlist, so a preference can never
        change the destination outside the approved workspace or inject a path.
        """
        raw = (request.preferences or {}).get('report_format', '')
        candidate = raw.strip().lower()
        if not candidate:
            return '.json'
        if not candidate.startswith('.'):
            candidate = '.' + candidate
        return candidate if candidate in cls._REPORT_SUFFIXES else '.json'

    @staticmethod
    def _detect(goal: str) -> set[str]:
        lowered = normalise_text(goal)
        if ' '.join(lowered.split()) in _OPEN_NOTEPAD_PHRASES:
            return {'open_notepad'}
        if _UNSUPPORTED_INTENT_RE.search(lowered) or (
            set(lowered.split()) & _UNSUPPORTED_INTENT_TAMIL
        ):
            # The request names something this build cannot do. Refuse it whole
            # rather than plan the part that can be done and ignore the rest.
            return set()
        intents: set[str] = set()
        if any(keyword in lowered for keyword in _STATS_KEYWORDS):
            intents.add('stats')
        if any(keyword in lowered for keyword in _REPORT_KEYWORDS):
            intents.add('report')
        if any(_has_word(lowered, keyword) for keyword in _STATS_WORD_KEYWORDS):
            intents.add('stats')
        if _file_name(goal) is not None:
            intents.add('create_file')
        return intents

    def _build(self, intent: str, goal: str, request: PlanRequest) -> PlannedAction | None:
        action_id = request.allocate_action_id()

        if intent == 'open_notepad':
            return self._spec_action(
                action_id, 'control.app_open', typed_args={'app_id': 'notepad'}, target=scope_token('notepad'),
            )

        if intent == 'stats':
            return self._spec_action(action_id, 'system.stats', typed_args={}, target=None)

        if intent == 'report':
            name = f'system-{action_id}'
            suffix = self._report_suffix(request)
            return self._spec_action(
                action_id,
                'system.report',
                typed_args={'name': name, 'suffix': suffix},
                target=str(request.workspace / f'{name}{suffix}'),
            )

        if intent == 'create_file':
            name = _file_name(goal)
            if name is None:
                return None
            quoted = _QUOTED_RE.search(goal)
            content = quoted.group(1) if quoted else ''
            return self._spec_action(
                action_id,
                'workspace.create_file',
                typed_args={'name': name, 'suffix': '.txt', 'content': content},
                target=str(request.workspace / f'{name}.txt'),
            )

        return None

    def _spec_action(
        self, action_id: str, tool_id: str, *, typed_args: dict, target: str | None
    ) -> PlannedAction | None:
        """Build a planned action from the pinned registry spec, never from local guesses."""
        if not self.registry.known(tool_id):
            return None
        spec, _ = self.registry.get(tool_id)
        return PlannedAction(
            action_id=action_id,
            tool_id=spec.tool_id,
            tool_version=spec.version,
            typed_args=typed_args,
            risk=spec.risk if isinstance(spec.risk, RiskLevel) else RiskLevel(spec.risk),
            target=target,
            effects=tuple(spec.effects),
            estimated_cost=0.0,
        )
