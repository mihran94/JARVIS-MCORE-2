"""Typed records for CTRL-01.

Every control action is a structured value. There is no free-form command string, so a
model or a document cannot smuggle an arbitrary action past the broker.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ControlActionKind(StrEnum):
    OBSERVE = 'observe'
    CLICK = 'click'
    DOUBLE_CLICK = 'double_click'
    RIGHT_CLICK = 'right_click'
    SCROLL = 'scroll'
    DRAG = 'drag'
    KEY_PRESS = 'key_press'
    KEY_RELEASE = 'key_release'
    HOTKEY = 'hotkey'
    TYPE_TEXT = 'type_text'
    CLIPBOARD_COPY = 'clipboard_copy'
    CLIPBOARD_PASTE = 'clipboard_paste'
    WINDOW_SWITCH = 'window_switch'
    WINDOW_CLOSE = 'window_close'
    BROWSER_NAVIGATE = 'browser_navigate'
    BROWSER_CLICK = 'browser_click'
    BROWSER_TYPE = 'browser_type'
    BROWSER_SCROLL = 'browser_scroll'
    BROWSER_READ = 'browser_read'
    BROWSER_SUBMIT = 'browser_submit'


#: Which operation category each action belongs to. A session grants whole categories.
CATEGORY_BY_KIND: dict[ControlActionKind, ControlCategory] = {
    ControlActionKind.OBSERVE: 'window',
    ControlActionKind.CLICK: 'pointer',
    ControlActionKind.DOUBLE_CLICK: 'pointer',
    ControlActionKind.RIGHT_CLICK: 'pointer',
    ControlActionKind.SCROLL: 'pointer',
    ControlActionKind.DRAG: 'pointer',
    ControlActionKind.KEY_PRESS: 'keyboard',
    ControlActionKind.KEY_RELEASE: 'keyboard',
    ControlActionKind.HOTKEY: 'keyboard',
    ControlActionKind.TYPE_TEXT: 'text',
    ControlActionKind.CLIPBOARD_COPY: 'clipboard',
    ControlActionKind.CLIPBOARD_PASTE: 'clipboard',
    ControlActionKind.WINDOW_SWITCH: 'window',
    ControlActionKind.WINDOW_CLOSE: 'window',
    ControlActionKind.BROWSER_NAVIGATE: 'pointer',
    ControlActionKind.BROWSER_CLICK: 'pointer',
    ControlActionKind.BROWSER_TYPE: 'text',
    ControlActionKind.BROWSER_SCROLL: 'pointer',
    ControlActionKind.BROWSER_READ: 'pointer',
    ControlActionKind.BROWSER_SUBMIT: 'pointer',
}


class ControlCategory(StrEnum):
    POINTER = 'pointer'
    KEYBOARD = 'keyboard'
    TEXT = 'text'
    CLIPBOARD = 'clipboard'
    WINDOW = 'window'


class Geometry(BaseModel):
    model_config = ConfigDict(extra='forbid')

    left: int
    top: int
    width: int
    height: int

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.left + self.width and self.top <= y < self.top + self.height

    def center(self) -> tuple[int, int]:
        return (self.left + self.width // 2, self.top + self.height // 2)


class ControlTarget(BaseModel):
    """Identifies what an action may act on. Every field is verified before dispatch."""

    model_config = ConfigDict(extra='forbid')

    target_id: str
    app_id: str
    #: 'window' for a desktop window, 'tab' for a browser tab, 'element' for a DOM node.
    kind: str = 'window'
    pid: int | None = None
    hwnd: int | None = None
    window_title: str | None = None
    process_name: str | None = None
    geometry: Geometry | None = None
    dpi_scale: float = 1.0
    foreground: bool = False
    #: CSS selector or accessibility id, for DOM and UIA targets.
    selector: str | None = None
    url: str | None = None

    def identity(self) -> tuple[Any, ...]:
        """The fields that must still match when an action is dispatched."""
        return (self.app_id, self.pid, self.hwnd, self.target_id)


class Observation(BaseModel):
    """A fresh look at a target. An action may only use an observation that is still fresh."""

    model_config = ConfigDict(extra='forbid')

    observation_id: str
    target: ControlTarget
    observed_at: float
    generation: int
    dpi_scale: float = 1.0
    focused_control: str | None = None
    tree_digest: str | None = None
    screenshot_ref: str | None = None
    screen_digest: str | None = None
    note: str | None = None


class ControlAction(BaseModel):
    """One typed control operation."""

    model_config = ConfigDict(extra='forbid')

    kind: ControlActionKind
    target: ControlTarget
    x: int | None = None
    y: int | None = None
    button: str = 'left'
    clicks: int = Field(default=1, ge=1, le=3)
    scroll_amount: int | None = Field(default=None, ge=-2000, le=2000)
    dx: int | None = None
    dy: int | None = None
    text: str | None = Field(default=None, max_length=20_000)
    keys: tuple[str, ...] = ()
    selector: str | None = None
    url: str | None = None

    @property
    def category(self) -> ControlCategory:
        return CATEGORY_BY_KIND[self.kind]


def origin_of(url: str | None) -> str | None:
    """The origin an URL belongs to, or ``None`` when it has none.

    The origin is what a control session approves, so it is derived the same way
    everywhere: scheme plus authority, never the path, never the query.
    """
    if not url:
        return None
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.scheme and parts.netloc:
        return f'{parts.scheme}://{parts.netloc}'
    return None


def scope_token(app_id: str, origin: str | None = None) -> str:
    """Encode the scope an action touches, so the policy layer can check it.

    The broker only carries a single target string, so the app and the origin are packed
    into it and unpacked again by the grant. An origin that is present but not approved
    must fail here, not later.
    """
    token = f'app={app_id}'
    if origin:
        token += f'|origin={origin}'
    return token


def parse_scope_token(token: str | None) -> tuple[str | None, str | None]:
    if not token:
        return None, None
    app_id: str | None = None
    origin: str | None = None
    for part in token.split('|'):
        key, _, value = part.partition('=')
        if key == 'app':
            app_id = value
        elif key == 'origin':
            origin = value
    return app_id, origin


class ActionOutcome(BaseModel):
    model_config = ConfigDict(extra='forbid')

    ok: bool
    detail: str = ''
    observation_id: str | None = None
    released: bool = False
    #: Redacted, safe-to-log summary. Never contains typed text or clipboard content.
    evidence: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None


class ControlSession(BaseModel):
    """A time-limited, owner-approved control session.

    A session narrows risk; it never grants it. Actions still pass the policy gateway and
    the broker, and an action outside the session scope is refused rather than escalated.
    """

    model_config = ConfigDict(extra='forbid')

    session_id: str
    owner_id: str
    created_at: float
    expires_at: float
    max_actions: int
    actions_used: int = 0
    allowed_apps: tuple[str, ...] = ()
    allowed_origins: tuple[str, ...] = ()
    allowed_categories: tuple[ControlCategory, ...] = ()
    state: str = 'active'  # active | paused | expired | revoked | stopped
    lease_holder: str | None = None
    last_action: str | None = None
    last_error: str | None = None

    def covers_app(self, app_id: str) -> bool:
        """An empty allow-list allows nothing.

        A session with no declared applications must never widen control to every
        application on the machine.
        """
        return bool(self.allowed_apps) and app_id in self.allowed_apps

    def covers_origin(self, origin: str) -> bool:
        return bool(self.allowed_origins) and origin in self.allowed_origins

    def covers_category(self, category: ControlCategory) -> bool:
        return bool(self.allowed_categories) and category in self.allowed_categories
