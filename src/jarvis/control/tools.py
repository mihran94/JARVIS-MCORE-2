"""Typed broker tools for CTRL-01.

Every tool is a fixed capability with a declared effect list and a strict argument
schema. There is no free-form action string, so nothing a model or a document produces
can become an arbitrary operation.

Risk follows the blueprint: R0 for observation, R1 for reversible screen actions inside
an owner-approved control session, and R2 for an external submission, which always needs
an exact per-action approval and can never be satisfied by a session grant.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.clock import now
from ..core.errors import Refused
from ..core.ids import new_id
from ..tasks.models import EvidenceRecord, RiskLevel
from ..tools.base import Tool, ToolContext, ToolOutcome, ToolSpec
from .models import ControlAction, ControlActionKind, ControlTarget, scope_token
from .runtime import ControlRuntime, ControlService


class BaseControlArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')

    target: ControlTarget
    adapter_id: str | None = None


class PointerArgs(BaseControlArgs):
    x: int = Field(ge=0, le=20000)
    y: int = Field(ge=0, le=20000)


class ScrollArgs(BaseControlArgs):
    x: int | None = Field(default=None, ge=0, le=20000)
    y: int | None = Field(default=None, ge=0, le=20000)
    scroll_amount: int = Field(ge=-2000, le=2000)


class DragArgs(BaseControlArgs):
    x: int = Field(ge=0, le=20000)
    y: int = Field(ge=0, le=20000)
    dx: int = Field(ge=-20000, le=20000)
    dy: int = Field(ge=-20000, le=20000)


class KeyArgs(BaseControlArgs):
    keys: tuple[str, ...] = Field(min_length=1, max_length=8)


class TypeArgs(BaseControlArgs):
    text: str = Field(max_length=20_000)


class WindowArgs(BaseControlArgs):
    close: bool = False


class BrowserNavArgs(BaseControlArgs):
    url: str = Field(max_length=2048)


class BrowserSelectorArgs(BaseControlArgs):
    selector: str = Field(max_length=512)
    text: str = Field(default='', max_length=20_000)


class BrowserScrollArgs(BaseControlArgs):
    scroll_amount: int = Field(default=400, ge=-2000, le=2000)


class ObserveArgs(BaseControlArgs):
    pass


class _ControlTool(Tool):
    """Shared execution path for every control tool."""

    kind: ControlActionKind

    def __init__(self, runtime: ControlRuntime) -> None:
        self.runtime = runtime

    def build_action(self, args: BaseControlArgs) -> ControlAction:
        raise NotImplementedError

    def run(self, args: Any, ctx: ToolContext) -> ToolOutcome:
        action = self.build_action(args)
        service = ControlService(self.runtime)
        outcome = service.execute(action, adapter_id=getattr(args, 'adapter_id', None))
        if not outcome.ok:
            raise Refused(
                f'{outcome.error_code or "control_failed"}: {outcome.detail}',
                code=outcome.error_code or 'control_failed',
            )
        evidence = EvidenceRecord(
            evidence_id=new_id('evd'),
            action_id=ctx.action_id,
            kind='control_observation',
            source=f'control/{action.kind.value}',
            observed_at=now(),
            ref=action.target.target_id,
            checksum=None,
            verifier=f'{self.spec.tool_id}/{self.spec.version}',
            result='pass',
            detail=outcome.detail,
        )
        return ToolOutcome(
            output={'ok': True, 'detail': outcome.detail, 'evidence': outcome.evidence},
            evidence=[evidence],
            cost=0.0,
        )


class ObserveTool(_ControlTool):
    kind = ControlActionKind.OBSERVE
    spec = ToolSpec(
        tool_id='control.observe',
        version='1',
        title='Observe the current desktop or browser state',
        risk=RiskLevel.R0,
        effects=('observe_desktop_state',),
        args_model=ObserveArgs,
        idempotent=True,
    )

    def build_action(self, args: ObserveArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.OBSERVE, target=args.target)

    def run(self, args: Any, ctx: ToolContext) -> ToolOutcome:
        # Observation is scoped like every other control action: an approved session must
        # cover the application, so unrelated private content is never scanned.
        action = self.build_action(args)
        decision = self.runtime.sessions.check_action(action, require_observation=False)
        if not decision.granted:
            raise Refused(
                f'{decision.reason}: observation is outside the approved control scope',
                code=decision.reason,
            )
        adapter = self.runtime.adapter(getattr(args, 'adapter_id', None))
        observation = adapter.observe(args.target)

        return ToolOutcome(
            output={
                'observation_id': observation.observation_id,
                'target': observation.target.model_dump(mode='json'),
                'focused_control': observation.focused_control,
                'note': observation.note,
            },
            evidence=[],
            cost=0.0,
        )


class ClickTool(_ControlTool):
    kind = ControlActionKind.CLICK
    spec = ToolSpec(
        tool_id='control.click',
        version='1',
        title='Move the pointer and click inside an approved window',
        risk=RiskLevel.R1,
        effects=('move_pointer', 'click_pointer'),
        args_model=PointerArgs,
    )

    def build_action(self, args: PointerArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.CLICK, target=args.target, x=args.x, y=args.y)


class DoubleClickTool(_ControlTool):
    kind = ControlActionKind.DOUBLE_CLICK
    spec = ToolSpec(
        tool_id='control.double_click',
        version='1',
        title='Double click inside an approved window',
        risk=RiskLevel.R1,
        effects=('move_pointer', 'click_pointer'),
        args_model=PointerArgs,
    )

    def build_action(self, args: PointerArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.DOUBLE_CLICK, target=args.target, x=args.x, y=args.y)


class RightClickTool(_ControlTool):
    kind = ControlActionKind.RIGHT_CLICK
    spec = ToolSpec(
        tool_id='control.right_click',
        version='1',
        title='Right click inside an approved window',
        risk=RiskLevel.R1,
        effects=('move_pointer', 'click_pointer'),
        args_model=PointerArgs,
    )

    def build_action(self, args: PointerArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.RIGHT_CLICK, target=args.target, x=args.x, y=args.y)


class ScrollTool(_ControlTool):
    kind = ControlActionKind.SCROLL
    spec = ToolSpec(
        tool_id='control.scroll',
        version='1',
        title='Scroll an approved window',
        risk=RiskLevel.R1,
        effects=('move_pointer', 'scroll'),
        args_model=ScrollArgs,
    )

    def build_action(self, args: ScrollArgs) -> ControlAction:
        return ControlAction(
            kind=ControlActionKind.SCROLL,
            target=args.target,
            x=args.x,
            y=args.y,
            scroll_amount=args.scroll_amount,
        )


class DragTool(_ControlTool):
    kind = ControlActionKind.DRAG
    spec = ToolSpec(
        tool_id='control.drag',
        version='1',
        title='Drag inside an approved window',
        risk=RiskLevel.R1,
        effects=('move_pointer', 'drag_drop'),
        args_model=DragArgs,
    )

    def build_action(self, args: DragArgs) -> ControlAction:
        return ControlAction(
            kind=ControlActionKind.DRAG, target=args.target, x=args.x, y=args.y, dx=args.dx, dy=args.dy
        )


class KeyPressTool(_ControlTool):
    kind = ControlActionKind.KEY_PRESS
    spec = ToolSpec(
        tool_id='control.key_press',
        version='1',
        title='Press a key in an approved window',
        risk=RiskLevel.R1,
        effects=('press_key',),
        args_model=KeyArgs,
    )

    def build_action(self, args: KeyArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.KEY_PRESS, target=args.target, keys=args.keys)


class KeyReleaseTool(_ControlTool):
    kind = ControlActionKind.KEY_RELEASE
    spec = ToolSpec(
        tool_id='control.key_release',
        version='1',
        title='Release a key in an approved window',
        risk=RiskLevel.R1,
        effects=('release_key',),
        args_model=KeyArgs,
    )

    def build_action(self, args: KeyArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.KEY_RELEASE, target=args.target, keys=args.keys)


class HotkeyTool(_ControlTool):
    kind = ControlActionKind.HOTKEY
    spec = ToolSpec(
        tool_id='control.hotkey',
        version='1',
        title='Send a keyboard shortcut in an approved window',
        risk=RiskLevel.R1,
        effects=('press_key',),
        args_model=KeyArgs,
    )

    def build_action(self, args: KeyArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.HOTKEY, target=args.target, keys=args.keys)


class TypeTextTool(_ControlTool):
    kind = ControlActionKind.TYPE_TEXT
    spec = ToolSpec(
        tool_id='control.type_text',
        version='1',
        title='Type text into an approved window',
        risk=RiskLevel.R1,
        effects=('type_text',),
        args_model=TypeArgs,
    )

    def build_action(self, args: TypeArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.TYPE_TEXT, target=args.target, text=args.text)


class ClipboardCopyTool(_ControlTool):
    kind = ControlActionKind.CLIPBOARD_COPY
    spec = ToolSpec(
        tool_id='control.clipboard_copy',
        version='1',
        title='Copy the focused selection to the clipboard',
        risk=RiskLevel.R1,
        effects=('read_clipboard',),
        args_model=BaseControlArgs,
    )

    def build_action(self, args: BaseControlArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.CLIPBOARD_COPY, target=args.target)


class ClipboardPasteTool(_ControlTool):
    kind = ControlActionKind.CLIPBOARD_PASTE
    spec = ToolSpec(
        tool_id='control.clipboard_paste',
        version='1',
        title='Paste from the clipboard into an approved window',
        risk=RiskLevel.R1,
        effects=('write_clipboard',),
        args_model=BaseControlArgs,
    )

    def build_action(self, args: BaseControlArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.CLIPBOARD_PASTE, target=args.target)


class WindowTool(_ControlTool):
    kind = ControlActionKind.WINDOW_SWITCH
    spec = ToolSpec(
        tool_id='control.window',
        version='1',
        title='Switch to or close an approved window',
        risk=RiskLevel.R1,
        effects=('switch_window', 'close_window'),
        args_model=WindowArgs,
    )

    def build_action(self, args: WindowArgs) -> ControlAction:
        kind = ControlActionKind.WINDOW_CLOSE if args.close else ControlActionKind.WINDOW_SWITCH
        return ControlAction(kind=kind, target=args.target)


class BrowserNavigateTool(_ControlTool):
    kind = ControlActionKind.BROWSER_NAVIGATE
    spec = ToolSpec(
        tool_id='control.browser_navigate',
        version='1',
        title='Navigate the isolated browser to an approved origin',
        risk=RiskLevel.R1,
        effects=('navigate_browser',),
        args_model=BrowserNavArgs,
    )

    def build_action(self, args: BrowserNavArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.BROWSER_NAVIGATE, target=args.target, url=args.url)


class BrowserClickTool(_ControlTool):
    kind = ControlActionKind.BROWSER_CLICK
    spec = ToolSpec(
        tool_id='control.browser_click',
        version='1',
        title='Click an element in the isolated browser',
        risk=RiskLevel.R1,
        effects=('click_browser',),
        args_model=BrowserSelectorArgs,
    )

    def build_action(self, args: BrowserSelectorArgs) -> ControlAction:
        return ControlAction(
            kind=ControlActionKind.BROWSER_CLICK, target=args.target, selector=args.selector
        )


class BrowserTypeTool(_ControlTool):
    kind = ControlActionKind.BROWSER_TYPE
    spec = ToolSpec(
        tool_id='control.browser_type',
        version='1',
        title='Type into an element in the isolated browser',
        risk=RiskLevel.R1,
        effects=('type_in_browser',),
        args_model=BrowserSelectorArgs,
    )

    def build_action(self, args: BrowserSelectorArgs) -> ControlAction:
        return ControlAction(
            kind=ControlActionKind.BROWSER_TYPE, target=args.target, selector=args.selector, text=args.text
        )


class BrowserScrollTool(_ControlTool):
    kind = ControlActionKind.BROWSER_SCROLL
    spec = ToolSpec(
        tool_id='control.browser_scroll',
        version='1',
        title='Scroll the isolated browser',
        risk=RiskLevel.R1,
        effects=('scroll_browser',),
        args_model=BrowserScrollArgs,
    )

    def build_action(self, args: BrowserScrollArgs) -> ControlAction:
        return ControlAction(
            kind=ControlActionKind.BROWSER_SCROLL, target=args.target, scroll_amount=args.scroll_amount
        )


class BrowserReadTool(_ControlTool):
    kind = ControlActionKind.BROWSER_READ
    spec = ToolSpec(
        tool_id='control.browser_read',
        version='1',
        title='Read visible text from the isolated browser',
        risk=RiskLevel.R0,
        effects=('read_browser',),
        args_model=BrowserSelectorArgs,
    )

    def build_action(self, args: BrowserSelectorArgs) -> ControlAction:
        return ControlAction(
            kind=ControlActionKind.BROWSER_READ, target=args.target, selector=args.selector
        )


class BrowserSubmitTool(_ControlTool):
    kind = ControlActionKind.BROWSER_SUBMIT
    spec = ToolSpec(
        tool_id='control.browser_submit',
        version='1',
        title='Submit a form in the isolated browser (always needs exact approval)',
        risk=RiskLevel.R2,
        effects=('submit_browser',),
        args_model=BrowserSelectorArgs,
    )

    def build_action(self, args: BrowserSelectorArgs) -> ControlAction:
        return ControlAction(
            kind=ControlActionKind.BROWSER_SUBMIT, target=args.target, selector=args.selector
        )


CONTROL_TOOL_CLASSES: tuple[type[_ControlTool], ...] = (
    ObserveTool,
    ClickTool,
    DoubleClickTool,
    RightClickTool,
    ScrollTool,
    DragTool,
    KeyPressTool,
    KeyReleaseTool,
    HotkeyTool,
    TypeTextTool,
    ClipboardCopyTool,
    ClipboardPasteTool,
    WindowTool,
    BrowserNavigateTool,
    BrowserClickTool,
    BrowserTypeTool,
    BrowserScrollTool,
    BrowserReadTool,
    BrowserSubmitTool,
)


def build_control_tools(runtime: ControlRuntime) -> list[Tool]:
    return [tool_class(runtime) for tool_class in CONTROL_TOOL_CLASSES]


def scope_of(target: ControlTarget, url: str | None = None) -> str:
    """The scope token the policy engine checks for a control action."""
    origin = None
    if url:
        from urllib.parse import urlsplit

        parts = urlsplit(url)
        if parts.scheme and parts.netloc:
            origin = f'{parts.scheme}://{parts.netloc}'
    return scope_token(target.app_id, origin)


def scope_target_for(tool_id: str, typed_args: dict[str, Any]) -> str:
    """Derive the scope token from the action's own arguments.

    A navigation's destination origin is taken from the arguments, so an unapproved
    origin cannot be left out of the token by the caller.
    """
    target_data = typed_args.get('target') or {}
    target = ControlTarget.model_validate(target_data)
    url = typed_args.get('url')
    if url is None:
        url = target.url
    return scope_of(target, url)
