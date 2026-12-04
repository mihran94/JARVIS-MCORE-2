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

from ..core.clock import now
from ..policy.registry import ToolRegistry
from ..tasks.models import RiskLevel
from .base import PlannedAction, PlanRequest, PlanResult, ProviderCapabilities, ProviderHealth

#: Recognised intents, always emitted in this fixed order so plans are reproducible.
INTENT_ORDER = ('stats', 'report', 'create_file')

_STATS_KEYWORDS = (
    'stat',
    'status',
    'cpu',
    'ram',
    'memory',
    'disk',
    'check my pc',
    'how is my pc',
    'machine',
    'systeme',
    'système',
    'etat',
    'état',
    'nilai',
    'kudineer',
)
_REPORT_KEYWORDS = ('report', 'rapport', 'aivedu', 'report file')

_CREATE_RE = re.compile(
    r'\b(?:create|write|make|add|creer|créer)\b[\s\w]{0,12}?\b(?:file|fichier)\b'
    r'\s+(?:(?:named|called|nomme|appelé)\s+)?'
    # Never capture a filler word as if it were the file name.
    r'(?!named\b|called\b|nomme\b|appelé\b)'
    r'([A-Za-z0-9][A-Za-z0-9._-]{0,63})'
    # Reject a path-like token outright rather than capturing a prefix of it.
    r'(?![A-Za-z0-9._/-])',
    re.IGNORECASE,
)
_QUOTED_RE = re.compile(r'["\']([^"\']{0,4000})["\']')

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
                'and creating a named text file in the approved workspace.',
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
        lowered = goal.lower()
        intents: set[str] = set()
        if any(keyword in lowered for keyword in _STATS_KEYWORDS):
            intents.add('stats')
        if any(keyword in lowered for keyword in _REPORT_KEYWORDS):
            intents.add('report')
        if _CREATE_RE.search(goal):
            intents.add('create_file')
        return intents

    def _build(self, intent: str, goal: str, request: PlanRequest) -> PlannedAction | None:
        action_id = request.allocate_action_id()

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
            match = _CREATE_RE.search(goal)
            if match is None:
                return None
            name = match.group(1)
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
