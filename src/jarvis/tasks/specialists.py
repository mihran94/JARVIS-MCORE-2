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
STATUS_TOOL = 'system.stats'
STATUS_INTENT = 'local_system_status'
AGENT_CHECK_INTENT = 'local_agent_check'
AGENT_CHECK_STEPS = (
    (STATUS_TOOL, 'read_local_system_stats'),
    ('workspace.health', 'read_workspace_directory_metadata'),
)
_AGENT_CHECK_GOALS = frozenset({
    '/agent-check', 'check my pc and workspace', 'pc and workspace check pannu',
    'கணினியையும் வேலை கோப்பகத்தையும் சரிபார்',
})
_STATUS_GOALS = frozenset({
    '/system-status',
    'show my pc status',
    'pc status sollu',
    'கணினி நிலையைச் சொல்',
})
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


def _goal_key(goal: str) -> str:
    return ' '.join(normalise_text(goal).split()).rstrip('.!?')


def snapshot_plan(request: PlanRequest, registry: ToolRegistry) -> PlanResult | None:
    """Recognise only an explicit owner utterance for this zero-network workflow."""
    if _goal_key(request.goal) not in _SNAPSHOT_GOALS:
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


def is_system_status_goal(goal: str) -> bool:
    return _goal_key(goal) in _STATUS_GOALS


def _status_plan(request: PlanRequest, registry: ToolRegistry) -> PlanResult:
    if min(request.limits.max_actions, request.limits.max_tool_calls) < 1:
        return PlanResult(SNAPSHOT_PROVIDER, False, 'plan_too_large', reason='System status requires one action.')
    if not registry.known(STATUS_TOOL):
        return PlanResult(SNAPSHOT_PROVIDER, False, 'tool_unavailable', reason='System status is unavailable.')
    spec, _ = registry.get(STATUS_TOOL)
    if spec.risk != 'R0' or spec.writes_file or spec.effects != ('read_local_system_stats',):
        return PlanResult(SNAPSHOT_PROVIDER, False, 'tool_scope_changed', reason='System status tool is no longer read-only.')
    action = PlannedAction(request.allocate_action_id(), STATUS_TOOL, spec.version, {},
                           spec.risk, None, spec.effects)
    return PlanResult(SNAPSHOT_PROVIDER, True, STATUS_INTENT, (action,),
                      'Read-only local observation; no model, file write, or network call.')


def is_agent_check_goal(goal: str) -> bool:
    return _goal_key(goal) in _AGENT_CHECK_GOALS


def _agent_check_plan(request: PlanRequest, registry: ToolRegistry) -> PlanResult:
    if min(request.limits.max_actions, request.limits.max_tool_calls) < len(AGENT_CHECK_STEPS):
        return PlanResult(SNAPSHOT_PROVIDER, False, 'plan_too_large', reason='Agent check requires two actions.')
    actions = []
    for tool_id, effect in AGENT_CHECK_STEPS:
        if not registry.known(tool_id):
            return PlanResult(SNAPSHOT_PROVIDER, False, 'tool_unavailable', reason='A local specialist is unavailable.')
        spec, _ = registry.get(tool_id)
        if spec.version != '1' or spec.risk != 'R0' or spec.writes_file or spec.effects != (effect,):
            return PlanResult(SNAPSHOT_PROVIDER, False, 'tool_scope_changed', reason='A local specialist is no longer read-only.')
        actions.append(PlannedAction(request.allocate_action_id(), tool_id, spec.version, {},
                                     spec.risk, None, spec.effects))
    return PlanResult(SNAPSHOT_PROVIDER, True, AGENT_CHECK_INTENT, tuple(actions),
                      'Two pinned local specialists; no model, report file, or desktop action.')


def local_workflow_plan(request: PlanRequest, registry: ToolRegistry) -> PlanResult | None:
    if is_agent_check_goal(request.goal):
        return _agent_check_plan(request, registry)
    if is_system_status_goal(request.goal):
        return _status_plan(request, registry)
    return snapshot_plan(request, registry)
