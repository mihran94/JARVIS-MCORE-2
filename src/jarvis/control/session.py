"""Control sessions and the exclusive desktop input lease.

A session is the blueprint's "narrowly scoped, time-limited owner-approved control
session" (section 8A). It narrows risk, it never grants it: every action inside a session
still passes the policy gateway and the tool broker, and the session's own scope check
(app, origin, operation category, action budget, focus, target identity) is enforced
again immediately before the effect.
"""

from __future__ import annotations

import time
from threading import Lock, RLock

from pydantic import BaseModel, ConfigDict

from ..core.errors import Refused
from ..core.ids import new_id
from ..policy.engine import ActionGrant
from .models import (
    ControlAction,
    ControlCategory,
    ControlSession,
    Observation,
    parse_scope_token,
)

#: Tool ids the control engine owns that a control session may cover.
#:
#: The R2 tools in ``CONTROL_R2_TOOL_IDS`` are deliberately absent: a session
#: narrows risk, it never grants it.
CONTROL_TOOL_IDS: frozenset[str] = frozenset(
    {
        'control.click',
        'control.double_click',
        'control.right_click',
        'control.scroll',
        'control.drag',
        'control.key_press',
        'control.key_release',
        'control.hotkey',
        'control.type_text',
        'control.clipboard_copy',
        'control.clipboard_paste',
        'control.window',
        'control.browser_navigate',
        'control.browser_click',
        'control.browser_type',
        'control.browser_scroll',
        'control.browser_read',
        'control.browser_submit',
    }
)

#: Control tools whose approval requirement is never satisfied by a session.
#:
#: The policy engine only consults grants for eligible R1 actions. These tools
#: need exact approval, and this set also excludes them explicitly.
CONTROL_R2_TOOL_IDS: frozenset[str] = frozenset(
    {
        'control.app_open',
        'control.command_run',
        'control.browser_download',
        'control.notepad_save',
    }
)

CATEGORY_BY_TOOL: dict[str, ControlCategory] = {
    'control.click': ControlCategory.POINTER,
    'control.double_click': ControlCategory.POINTER,
    'control.right_click': ControlCategory.POINTER,
    'control.scroll': ControlCategory.POINTER,
    'control.drag': ControlCategory.POINTER,
    'control.key_press': ControlCategory.KEYBOARD,
    'control.key_release': ControlCategory.KEYBOARD,
    'control.hotkey': ControlCategory.KEYBOARD,
    'control.type_text': ControlCategory.TEXT,
    'control.clipboard_copy': ControlCategory.CLIPBOARD,
    'control.clipboard_paste': ControlCategory.CLIPBOARD,
    'control.window': ControlCategory.WINDOW,
    'control.browser_navigate': ControlCategory.POINTER,
    'control.browser_click': ControlCategory.POINTER,
    'control.browser_type': ControlCategory.TEXT,
    'control.browser_scroll': ControlCategory.POINTER,
    'control.browser_read': ControlCategory.POINTER,
    'control.browser_submit': ControlCategory.POINTER,
}

#: An observation older than this is stale and may not drive an action.
DEFAULT_MAX_OBSERVATION_AGE_SECONDS = 10.0


class GrantDecision(BaseModel):
    model_config = ConfigDict(extra='forbid')

    granted: bool
    reason: str


class ControlLease:
    """One exclusive desktop input lease.

    Only one holder may drive the desktop at a time, so two workflows cannot fight over
    the mouse and keyboard.
    """

    def __init__(self) -> None:
        self._binding: tuple[str, object] | None = None
        self._lock = Lock()

    @property
    def binding(self) -> tuple[str, object] | None:
        """A new token is created on every acquisition, including after Resume."""
        return self._binding

    @property
    def holder(self) -> str | None:
        binding = self._binding
        return binding[0] if binding is not None else None

    def acquire(self, holder: str) -> None:
        with self._lock:
            current = self.holder
            if current is None:
                self._binding = (holder, object())
            elif current != holder:
                raise Refused(f'Desktop input lease is held by {current!r}; only one controller at a time')

    def release(self, holder: str | None = None) -> None:
        with self._lock:
            if holder is None or self.holder == holder:
                self._binding = None


class ControlSessionManager:
    """Owns the active control session and answers scope questions about it."""

    def __init__(
        self,
        *,
        owner_id: str = 'local-owner',
        lease: ControlLease | None = None,
        max_ttl_seconds: float = 1800.0,
        default_max_actions: int = 200,
        max_observation_age: float = DEFAULT_MAX_OBSERVATION_AGE_SECONDS,
    ):
        self.owner_id = owner_id
        self.lease = lease or ControlLease()
        self.max_ttl_seconds = max_ttl_seconds
        self.default_max_actions = default_max_actions
        self.max_observation_age = max_observation_age
        self._session: ControlSession | None = None
        self._enabled = True
        self._lifecycle = RLock()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        with self._lifecycle:
            self._enabled = enabled
            if not enabled:
                self.stop(reason='plugin_disabled')

    def require_enabled(self) -> None:
        if not self._enabled:
            raise Refused('Computer Use is disabled in Plugins.', code='plugin_disabled')

    # ------------------------------------------------------------------ lifecycle
    def start(
        self,
        *,
        allowed_apps: tuple[str, ...] = (),
        allowed_origins: tuple[str, ...] = (),
        allowed_categories: tuple[ControlCategory, ...] = (),
        ttl_seconds: float = 300.0,
        max_actions: int | None = None,
        acquire_lease: bool = True,
    ) -> ControlSession:
        with self._lifecycle:
            self.require_enabled()
            if not allowed_apps:
                raise Refused('A control session must declare at least one approved application')
            if not allowed_categories:
                raise Refused('A control session must declare at least one approved operation category')
            now = time.time()
            ttl = max(1.0, min(float(ttl_seconds), self.max_ttl_seconds))
            session = ControlSession(
                session_id=new_id('ctl'),
                owner_id=self.owner_id,
                created_at=now,
                expires_at=now + ttl,
                max_actions=int(max_actions or self.default_max_actions),
                allowed_apps=tuple(allowed_apps),
                allowed_origins=tuple(allowed_origins),
                allowed_categories=tuple(allowed_categories),
                state='active',
            )
            if acquire_lease:
                self.lease.acquire(session.session_id)
                session = session.model_copy(update={'lease_holder': session.session_id})
            self._session = session
            return session

    def current(self) -> ControlSession | None:
        with self._lifecycle:
            session = self._session
            if session is None:
                return None
            if session.state == 'active' and session.expires_at <= time.time():
                self.expire()
                return self._session
            return self._session

    def stop(self, *, reason: str = 'owner_stopped') -> ControlSession | None:
        with self._lifecycle:
            session = self._session
            if session is None:
                return None
            session = session.model_copy(update={'state': 'stopped', 'last_error': reason})
            self.lease.release(session.session_id)
            self._session = session
            return session

    def pause(self, *, reason: str = 'paused') -> ControlSession | None:
        with self._lifecycle:
            session = self._session
            if session is None:
                return None
            session = session.model_copy(update={'state': 'paused', 'last_error': reason})
            self.lease.release(session.session_id)
            self._session = session
            return session

    def resume(self) -> ControlSession | None:
        with self._lifecycle:
            self.require_enabled()
            session = self._session
            if session is None or session.state != 'paused':
                return session
            if session.expires_at <= time.time():
                self.expire()
                return self._session
            self.lease.acquire(session.session_id)
            session = session.model_copy(update={'state': 'active', 'lease_holder': session.session_id})
            self._session = session
            return session

    def expire(self) -> ControlSession | None:
        with self._lifecycle:
            session = self._session
            if session is None:
                return None
            session = session.model_copy(update={'state': 'expired'})
            self.lease.release(session.session_id)
            self._session = session
            return session

    # ------------------------------------------------------------------- scoping
    def check_action(
        self,
        action: ControlAction,
        *,
        observation: Observation | None = None,
        now: float | None = None,
        require_observation: bool = True,
    ) -> GrantDecision:
        """Full scope check for one action. Returns a decision; raises nothing.

        With ``require_observation=False`` only the session scope is checked, which is the
        first pass before a fresh observation is taken.
        """
        if not self._enabled:
            return GrantDecision(granted=False, reason='plugin_disabled')
        stamp = time.time() if now is None else now
        session = self.current()
        if session is None:
            return GrantDecision(granted=False, reason='no_active_control_session')
        if session.state != 'active':
            return GrantDecision(granted=False, reason=f'session_{session.state}')
        if session.expires_at <= stamp:
            return GrantDecision(granted=False, reason='session_expired')
        if self.lease.holder != session.session_id:
            return GrantDecision(granted=False, reason='desktop_lease_not_held')
        if session.actions_used >= session.max_actions:
            return GrantDecision(granted=False, reason='session_action_budget_exhausted')
        if not session.covers_app(action.target.app_id):
            return GrantDecision(granted=False, reason='app_not_in_session_scope')
        if not session.covers_category(action.category):
            return GrantDecision(granted=False, reason='category_not_in_session_scope')
        origin = _origin_of(action)
        if origin and not session.covers_origin(origin):
            return GrantDecision(granted=False, reason='origin_not_in_session_scope')
        if not require_observation:
            return GrantDecision(granted=True, reason='within_control_session_scope')

        # The observation must be present, fresh, and still describe the same window.
        if observation is None:
            return GrantDecision(granted=False, reason='no_fresh_observation')
        if stamp - observation.observed_at > self.max_observation_age:
            return GrantDecision(granted=False, reason='stale_observation')
        # The specific mismatches are reported before the combined identity check, so the
        # reason names the thing that actually changed.
        if observation.target.pid != action.target.pid:
            return GrantDecision(granted=False, reason='process_mismatch')
        if observation.target.hwnd != action.target.hwnd:
            return GrantDecision(granted=False, reason='window_handle_mismatch')
        if abs(observation.dpi_scale - action.target.dpi_scale) > 0.01:
            return GrantDecision(granted=False, reason='dpi_mismatch')
        if not observation.target.foreground:
            return GrantDecision(granted=False, reason='target_not_foreground')
        if observation.target.identity() != action.target.identity():
            return GrantDecision(granted=False, reason='target_identity_mismatch')
        return GrantDecision(granted=True, reason='within_control_session_scope')

    def consume_action(self, action: ControlAction) -> None:
        with self._lifecycle:
            session = self.current()
            if session is None:
                raise Refused('No active control session')
            self._session = session.model_copy(update={'actions_used': session.actions_used + 1, 'last_action': action.kind.value})

    def check_budget(self) -> GrantDecision:
        """Whether the session may still be used for one more action.

        The control tools that are not desktop actions check this before they act,
        so an exhausted budget refuses the request instead of applying the effect
        and reporting a failure afterwards.
        """
        session = self.current()
        if session is None:
            return GrantDecision(granted=False, reason='no_active_control_session')
        if session.state != 'active':
            return GrantDecision(granted=False, reason=f'session_{session.state}')
        if session.expires_at <= time.time():
            return GrantDecision(granted=False, reason='session_expired')
        if session.actions_used >= session.max_actions:
            return GrantDecision(granted=False, reason='session_action_budget_exhausted')
        return GrantDecision(granted=True, reason='within_session_budget')

    def consume_budget(self, kind: str) -> None:
        """Count one action against the session's budget.

        Used by the control tools that are not desktop actions, so a session cannot
        be used to run an unbounded number of commands or downloads.
        """
        with self._lifecycle:
            session = self.current()
            if session is None:
                raise Refused('No active control session')
            self._session = session.model_copy(
                update={'actions_used': session.actions_used + 1, 'last_action': kind}
            )

    def note_error(self, reason: str) -> None:
        with self._lifecycle:
            session = self._session
            if session is not None:
                self._session = session.model_copy(update={'last_error': reason})

    def note_success(self, action: ControlAction) -> None:
        with self._lifecycle:
            session = self._session
            if session is not None:
                self._session = session.model_copy(update={'last_action': action.kind.value, 'last_error': None})

    # ------------------------------------------------------------ policy bridging
    def grant(self) -> ActionGrant:
        return _SessionGrant(self)


class _SessionGrant:
    """Adapts a control session to the policy engine's grant protocol.

    The grant must be scope-correct on its own: the policy decision is what decides
    whether an action may skip per-action approval, so app, origin and category are
    checked here rather than deferred to a later dispatch.
    """

    def __init__(self, manager: ControlSessionManager):
        self._manager = manager

    def covers(self, *, tool_id: str, target: str | None, effects: tuple[str, ...]) -> bool:
        if tool_id in CONTROL_R2_TOOL_IDS:
            # An R2 consequence is never satisfied by a session grant, whatever the
            # session covers.
            return False
        if tool_id not in CONTROL_TOOL_IDS:
            return False
        if not self._manager.enabled:
            return False
        session = self._manager.current()
        if session is None or session.state != 'active':
            return False
        if session.expires_at <= time.time():
            return False
        if self._manager.lease.holder != session.session_id:
            return False
        category = CATEGORY_BY_TOOL.get(tool_id)
        if category is None or not session.covers_category(category):
            return False
        app_id, origin = parse_scope_token(target)
        if app_id is None or not session.covers_app(app_id):
            return False
        return origin is None or session.covers_origin(origin)


def _origin_of(action: ControlAction) -> str | None:
    """The origin an action would reach.

    A navigation's destination lives on the action, not on the target, so both are
    checked; an unapproved destination must not slip through by leaving it on the target.
    """
    for candidate in (action.url, action.target.url):
        if not candidate:
            continue
        from urllib.parse import urlsplit

        parts = urlsplit(candidate)
        if parts.scheme and parts.netloc:
            return f'{parts.scheme}://{parts.netloc}'
    return None
