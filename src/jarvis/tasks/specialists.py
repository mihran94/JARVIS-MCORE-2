"""Server-owned capability routing for typed actions, not a second execution path."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

from ..core.text import normalise_text
from ..policy.registry import ToolRegistry
from ..providers.base import PlannedAction, PlanRequest, PlanResult

SNAPSHOT_TOOL = 'system.snapshot_report'
SNAPSHOT_PROVIDER = 'local-workflow'
SNAPSHOT_READS = ('system.stats', 'workspace.health')
_SNAPSHOT_GOALS = frozenset({
    '/snapshot',
    'check my pc and save a verified system snapshot',
    'pc check panni verified system snapshot save pannu',
    'கணினியைச் சரிபார்த்து உறுதிசெய்த கணினி நிலையைச் சேமி',
})

@dataclass(frozen=True)
class Specialist:
    name: str
    task: str


_DIAGNOSTICS = Specialist('Local diagnostics', 'Observe system statistics')
_FILES = Specialist('File management', 'Create and verify a local file')
_DESKTOP = Specialist('Windows control', 'Perform a scoped desktop action')
_VISION = Specialist('Screen observation', 'Read a scoped screen observation')
_BROWSER = Specialist('Browser control', 'Perform a scoped browser action')
# Only tools with actual broker implementations are mapped. A role is neither a
# permission nor a provider choice, and the planner cannot specify a role.
_SPECIALISTS = MappingProxyType({
    'system.stats': _DIAGNOSTICS,
    'system.report': _FILES,
    SNAPSHOT_TOOL: _FILES,
    'workspace.create_file': _FILES,
    'workspace.health': Specialist('Workspace inspection', 'Check the local workspace'),
    'control.observe': _VISION,
    'control.capture': _VISION,
    'control.browser_navigate': _BROWSER,
    'control.browser_read': _BROWSER,
    'control.browser_submit': _BROWSER,
    'control.browser_download': _BROWSER,
    'control.notepad_save': _DESKTOP,
    'control.app_open': _DESKTOP,
})


def specialist_for(tool_id: str) -> Specialist | None:
    return _SPECIALISTS.get(tool_id)


def snapshot_plan(request: PlanRequest, registry: ToolRegistry) -> PlanResult | None:
    """Recognise only an explicit owner utterance for this zero-network workflow."""
    if ' '.join(normalise_text(request.goal).split()).rstrip('.!?') not in _SNAPSHOT_GOALS:
        return None
    if min(request.limits.max_actions, request.limits.max_tool_calls) < 3:
        return PlanResult(SNAPSHOT_PROVIDER, False, 'plan_too_large', reason='System snapshot requires three actions.')
    if not all(registry.known(tool) for tool in (*SNAPSHOT_READS, SNAPSHOT_TOOL)):
        return PlanResult(SNAPSHOT_PROVIDER, False, 'tool_unavailable', reason='Snapshot tools are unavailable.')
    observe, inspect, save = (request.allocate_action_id() for _ in range(3))
    name = f'system-{save}'
    actions = []
    for action_id, tool_id, args, target in (
        (observe, 'system.stats', {}, None),
        (inspect, 'workspace.health', {}, None),
        (save, SNAPSHOT_TOOL, {'name': name, 'observation_id': observe, 'workspace_observation_id': inspect},
         str(request.workspace / f'{name}.json')),
    ):
        spec, _ = registry.get(tool_id)
        actions.append(PlannedAction(action_id, tool_id, spec.version, args, spec.risk, target, spec.effects))
    return PlanResult(SNAPSHOT_PROVIDER, True, 'verified_system_snapshot', tuple(actions),
                      'Pinned local capability workflow; no model or network call.')
