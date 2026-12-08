"""A read-only look at exactly one window the owner chose.

The reference pairs an exact per-window observation with a **separately approved**
action. This module is the observation half, and nothing else:

* it reads **one** window the owner named, never a list, never the desktop;
* it reads **structure only** - the window's identity, its focused control and its
  accessibility tree - and never captures the screen, never runs OCR over pixels and
  never performs an action;
* it reports **empty** and **unreadable** differently, so "there is nothing in this
  window" is never mistaken for "this window could not be read";
* it goes through the ordinary control session, so the existing consent, scope,
  expiry, lease and budget guards all apply, and it stops when Emergency Stop is on.

Every value that comes back from the desktop is treated as untrusted content: it is
reported as data, never as an instruction.
"""

from __future__ import annotations

from typing import Any

from ..core.errors import Refused

#: The largest number of tree nodes the pilot will look at.
MAX_PILOT_NODES = 200

#: The largest number of tree levels the pilot will walk.
MAX_PILOT_DEPTH = 5

#: Refusals that mean "you may not look" rather than "the look did not work".
#:
#: A consent or scope refusal must never be softened into "the window was unreadable":
#: that would tell the owner the window was empty when the truth is that the read was
#: not permitted. These refusals are raised, not reported.
CONSENT_REFUSALS = frozenset(
    {
        'emergency_stopped',
        'no_active_control_session',
        'app_not_in_session_scope',
        'category_not_in_session_scope',
        'observation_lease_changed',
        'control_lease_changed',
        'sdk_no_orchestrator',
    }
)


def _count_nodes(node: Any) -> int:
    """How many nodes the tree actually holds, so empty can be told from unreadable."""
    if not isinstance(node, dict):
        return 0
    children = node.get('children')
    if not isinstance(children, list):
        return 1
    return 1 + sum(_count_nodes(child) for child in children)


def _meaningful_children(node: Any) -> list[Any]:
    """The children that carry something, ignoring the placeholders."""
    if not isinstance(node, dict):
        return []
    children = node.get('children')
    if not isinstance(children, list):
        return []
    return [
        child
        for child in children
        if isinstance(child, dict)
        and (str(child.get('name') or '').strip() or str(child.get('automation_id') or '').strip())
    ]


def describe_tree(tree: Any) -> dict[str, Any]:
    """Summarise one window's tree without handing the whole structure back.

    A window that has no elements is reported as ``empty``. A tree that could not be
    read is never reported as empty, because "nothing there" and "could not look" are
    different facts and the owner must be able to tell them apart.
    """
    if not isinstance(tree, dict):
        return {'readable': False, 'empty': None, 'elements': 0, 'detail': 'the tree was not recognised'}

    nodes = _count_nodes(tree)
    children = _meaningful_children(tree)
    if nodes <= 1 and not children:
        return {
            'readable': True,
            'empty': True,
            'elements': 0,
            'detail': 'the window is open and readable, and it holds no named elements',
        }
    return {
        'readable': True,
        'empty': False,
        'elements': len(children),
        'nodes': nodes,
        'detail': 'the window is open and readable',
    }


def observe_one(engine: Any, target: Any) -> dict[str, Any]:
    """Observe exactly one window, read-only.

    ``engine`` is a :class:`jarvis.control.sdk.ComputerUseEngine`, so the ordinary
    consent, scope, expiry, lease and budget guards apply to this read as well.
    """
    try:
        observation = engine.inspect_window(target)
    except Refused as exc:
        if exc.code in CONSENT_REFUSALS:
            # "You may not look" is not "the look did not work". It is raised.
            raise
        # Unreadable is its own answer. It is never reported as an empty window.
        return {
            'readable': False,
            'empty': None,
            'elements': 0,
            'detail': exc.message,
            'error_code': exc.code,
        }

    tree_summary: dict[str, Any] = {'readable': False, 'empty': None, 'elements': 0}
    tree_detail = ''
    try:
        tree = engine.get_ui_tree(target, max_depth=MAX_PILOT_DEPTH, max_nodes=MAX_PILOT_NODES)
        tree_summary = describe_tree(tree)
    except Refused as exc:
        tree_detail = exc.message

    target_row = observation.get('target') if isinstance(observation, dict) else {}
    return {
        'readable': bool(tree_summary.get('readable')),
        'empty': tree_summary.get('empty'),
        'elements': tree_summary.get('elements', 0),
        'detail': tree_detail or tree_summary.get('detail', ''),
        'window': {
            'title': (target_row or {}).get('window_title'),
            'app_id': (target_row or {}).get('app_id'),
            'foreground': bool((target_row or {}).get('foreground')),
        },
        'focused_control': observation.get('focused_control') if isinstance(observation, dict) else None,
        'note': observation.get('note') if isinstance(observation, dict) else None,
        'source': 'local window observation; untrusted content, no action taken',
    }
