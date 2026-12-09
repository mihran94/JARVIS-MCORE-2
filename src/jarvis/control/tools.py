"""Typed broker tools for CTRL-01.

Every tool is a fixed capability with a declared effect list and a strict argument
schema. There is no free-form action string, so nothing a model or a document produces
can become an arbitrary operation.

Risk follows the blueprint: R0 for observation, R1 for reversible screen actions inside
an owner-approved control session, and R2 for an external submission, which always needs
an exact per-action approval and can never be satisfied by a session grant.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.clock import now
from ..core.errors import Refused, ToolFailed, UncertainEffect
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from ..core.redaction import redact
from ..tasks.models import EvidenceRecord, RiskLevel
from ..tools._files import create_verified_file
from ..tools.base import Tool, ToolContext, ToolOutcome, ToolSpec
from .commands import MACHINE_SCOPE_APP_ID
from .downloads import (
    MAX_DOWNLOAD_BYTES,
    content_type_matches,
    normalised_destination,
    origin_of_download,
    stage_destination,
)
from .models import ControlAction, ControlActionKind, ControlTarget, scope_token
from .notepad import MAX_TEXT_CHARACTERS, NotepadSaveFlow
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


class CaptureArgs(BaseControlArgs):
    """What to capture, and what to call the file.

    There is no path: the image goes into the owner's approved workspace, so the
    owner keeps it and the audit trail can point at it.
    """

    label: str = Field(default='capture', min_length=1, max_length=40, pattern=r'^[A-Za-z0-9][A-Za-z0-9_-]*$')


class CommandRunArgs(BaseModel):
    """The typed request for one allow-listed machine-inspection command.

    There is no command string: the program is named, and every argument is checked
    against the fixed table in :mod:`jarvis.control.commands`.
    """

    model_config = ConfigDict(extra='forbid')

    command: str = Field(min_length=1, max_length=32)
    args: tuple[str, ...] = Field(default=(), max_length=8)
    timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)


class AppOpenArgs(BaseModel):
    """Fixed native launchers with no user-supplied executable or arguments."""

    model_config = ConfigDict(extra='forbid')

    app_id: Literal['notepad', 'chrome']
    flow_url: str | None = Field(
        default=None, max_length=100,
        pattern=r'^https://flow\.google\.com/(?:project/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})?$',
    )

    @model_validator(mode='after')
    def require_reviewed_destination(self) -> AppOpenArgs:
        if (self.flow_url is not None) != (self.app_id == 'chrome'):
            raise ValueError('Chrome needs an exact Google Flow destination. Notepad takes no URL.')
        return self


class NotepadSaveArgs(BaseModel):
    """The typed request for one verified Notepad save.

    The text is the exact string to type into the verified Notepad window, and the
    destination is the absolute path of the fresh file to create inside the approved
    test workspace. No path is built from the text, and no file name is taken from a
    model: both are explicit, typed arguments.
    """

    model_config = ConfigDict(extra='forbid')

    target: ControlTarget
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARACTERS)
    destination: str = Field(min_length=1, max_length=512)
    adapter_id: str | None = None


class BrowserDownloadArgs(BaseControlArgs):
    """The typed request for one verified download.

    The destination is the absolute path the download is staged to. It must be
    directly inside the approved workspace, and it must not exist yet.
    """

    url: str = Field(min_length=1, max_length=2048)
    destination: str = Field(min_length=1, max_length=512)
    expected_content_type: str | None = Field(default=None, max_length=128)
    max_bytes: int = Field(default=MAX_DOWNLOAD_BYTES, ge=1024, le=MAX_DOWNLOAD_BYTES)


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
        if outcome.error_code == 'uncertain_effect':
            raise UncertainEffect(outcome.detail, code='uncertain_effect')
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


class CaptureTool(_ControlTool):
    """Capture one window and keep the image.

    A capture is an observation: it reads the screen and it changes nothing on the
    machine. The adapter writes the image into its own storage, because the
    adapter is what knows how to capture; the file is then moved into the
    owner's approved workspace, so the owner keeps it, the policy engine's
    permitted root covers it, and the evidence row points at it.
    """

    kind = ControlActionKind.OBSERVE
    spec = ToolSpec(
        tool_id='control.capture',
        version='1',
        title='Capture the window of one application and keep the image',
        risk=RiskLevel.R0,
        effects=('observe_desktop_state', 'write_artifact'),
        args_model=CaptureArgs,
        # The approved target is the window, not the file: the image is an output
        # of the capture, and the runtime keeps it inside the owner workspace.
        writes_file=False,
    )

    def build_action(self, args: CaptureArgs) -> ControlAction:
        return ControlAction(kind=ControlActionKind.OBSERVE, target=args.target)

    def run(self, args: Any, ctx: ToolContext) -> ToolOutcome:
        assert isinstance(args, CaptureArgs)
        action = self.build_action(args)
        # A capture is scoped like every other control action: an approved
        # session must cover the application, so no unrelated window is ever
        # photographed.
        decision = self.runtime.sessions.check_action(action, require_observation=False)
        if not decision.granted:
            raise Refused(
                f'{decision.reason}: capture is outside the approved control scope',
                code=decision.reason,
            )
        adapter = self.runtime.adapter(getattr(args, 'adapter_id', None))
        capture = getattr(adapter, 'capture_window', None)
        if capture is None:
            raise Refused(
                'This adapter cannot capture the screen; nothing was captured',
                code='capture_not_supported',
            )
        binding = self.runtime.sessions.lease.binding
        observation = adapter.observe(args.target)
        if observation.target.identity() != action.target.identity():
            raise Refused('The reviewed window changed', code='target_identity_mismatch')
        decision = self.runtime.sessions.check_action(action, require_observation=False)
        if not decision.granted or self.runtime.sessions.lease.binding is not binding:
            raise Refused('The approved capture session ended', code='control_lease_changed')
        hwnd = int(observation.target.hwnd or 0)
        if not hwnd:
            raise Refused('The target has no window to capture', code='capture_no_window')
        record = capture(hwnd, label=str(args.label or 'capture'))
        if self.runtime.sessions.lease.binding is not binding:
            raise Refused('The approved capture session ended during capture', code='uncertain_effect')
        self.runtime.sessions.consume_action(action)
        kept = self.runtime.store_capture(record)
        evidence = EvidenceRecord(
            evidence_id=new_id('evd'),
            action_id=ctx.action_id,
            kind='control_capture',
            source=f'control/{adapter.adapter_id}',
            observed_at=now(),
            ref=kept.get('name'),
            checksum=kept.get('sha256'),
            verifier=f'{self.spec.tool_id}/{self.spec.version}',
            result='pass',
            detail=(
                'the window was captured and the image was kept in the owner workspace; '
                f"{kept.get('bytes')} bytes, {kept.get('width')}x{kept.get('height')}"
            ),
        )
        return ToolOutcome(
            output={
                'ok': True,
                'path': kept.get('path'),
                'name': kept.get('name'),
                'sha256': kept.get('sha256'),
                'bytes': kept.get('bytes'),
                'width': kept.get('width'),
                'height': kept.get('height'),
                'method': kept.get('method'),
                'occluded_supported': kept.get('occluded_supported'),
                'note': kept.get('note'),
            },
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
            evidence=[EvidenceRecord(
                evidence_id=new_id('evd'), action_id=ctx.action_id,
                kind='control_observation', source='control/observe',
                observed_at=observation.observed_at, ref=observation.observation_id,
                checksum=None, verifier=f'{self.spec.tool_id}/{self.spec.version}',
                result='pass', detail='A scoped adapter observation was recorded; no input was sent.',
            )],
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


class _ControlServiceTool(Tool):
    """Shared construction for the control tools that are not desktop actions."""

    def __init__(self, runtime: ControlRuntime) -> None:
        self.runtime = runtime


class AppOpenTool(_ControlServiceTool):
    spec = ToolSpec(
        tool_id='control.app_open',
        version='1',
        title='Open a reviewed Windows application and verify its new window',
        risk=RiskLevel.R2,
        effects=('open_reviewed_windows_app',),
        args_model=AppOpenArgs,
    )

    def run(self, args: Any, ctx: ToolContext) -> ToolOutcome:
        assert isinstance(args, AppOpenArgs)
        sessions = self.runtime.sessions
        session = sessions.current()
        if session is None or session.state != 'active':
            raise Refused('No active control session', code='no_active_control_session')
        if not session.covers_app(args.app_id) or not session.covers_category('window'):
            raise Refused(f'Session needs {args.app_id} and Window scope', code='app_open_outside_scope')
        if args.flow_url and not session.covers_origin(origin_of_download(args.flow_url)):
            raise Refused('Session needs Google Flow origin scope', code='app_open_outside_scope')
        binding = sessions.lease.binding

        def check_active() -> None:
            current = sessions.current()
            if (
                current is None or current.state != 'active' or current.session_id != session.session_id
                or sessions.lease.holder != session.session_id or sessions.lease.binding is not binding
            ):
                raise Refused('The original control session is not active', code='app_open_session_changed')
            ctx.check_deadline()

        def check_dispatch() -> None:
            check_active()
            budget = sessions.check_budget()
            if not budget.granted:
                raise Refused(budget.reason, code=budget.reason)
            sessions.consume_budget('app_open')

        check_active()
        adapter = self.runtime.adapters().get('windows')
        launch = getattr(adapter, 'launch_flow' if args.flow_url else 'launch_notepad', None)
        if launch is None:
            raise Refused('Windows app launch is unavailable', code='windows_launch_unavailable')
        target = (
            launch(args.flow_url, check_dispatch, check_active)
            if args.flow_url else launch(check_dispatch, check_active)
        )
        evidence = EvidenceRecord(
            evidence_id=new_id('evd'),
            action_id=ctx.action_id,
            kind='window_open',
            source='control/windows/observed_process',
            observed_at=now(),
            ref=target.target_id,
            checksum=None,
            verifier='control.app_open/1',
            result='pass',
            detail=(
                'Observed one new Chrome window at the approved Google Flow URL.'
                if args.flow_url else 'Observed one new Notepad window belonging to the process launched for this action.'
            ),
        )
        return ToolOutcome(
            output={
                'ok': True,
                'app_id': target.app_id,
                'pid': target.pid,
                'hwnd': target.hwnd,
                # The verified window is returned whole, so a later action can be
                # scoped to exactly the window this launch produced.
                'target': target.model_dump(mode='json'),
            },
            evidence=[evidence],
        )


class CommandRunTool(_ControlServiceTool):
    """Run one allow-listed machine-inspection command.

    The command is R2, so it always needs an exact, single-use approval and a
    control session can never satisfy that approval. The session only says which
    machine scope may be inspected: it must declare the reserved machine scope id.
    """

    spec = ToolSpec(
        tool_id='control.command_run',
        version='1',
        title='Run one allow-listed read-only machine inspection command',
        risk=RiskLevel.R2,
        effects=('run_allowlisted_command',),
        args_model=CommandRunArgs,
    )

    def run(self, args: Any, ctx: ToolContext) -> ToolOutcome:
        assert isinstance(args, CommandRunArgs)
        session = self.runtime.sessions.current()
        if session is None or session.state != 'active':
            raise Refused('No active control session', code='no_active_control_session')
        if not session.covers_app(MACHINE_SCOPE_APP_ID):
            raise Refused(
                f'The control session does not cover {MACHINE_SCOPE_APP_ID}',
                code='machine_scope_not_in_session_scope',
            )
        # The allow-list is checked before anything is started: a rejected command
        # has no effect at all.
        argv = self.runtime.commands.validate(
            program=args.command,
            args=tuple(args.args),
            workspace=ctx.workspace,
        )
        budget = self.runtime.sessions.check_budget()
        if not budget.granted:
            raise Refused(budget.reason, code=budget.reason)
        ctx.check_deadline()
        result = self.runtime.commands.execute(
            argv=argv,
            workspace=ctx.workspace,
            timeout_seconds=args.timeout_seconds,
        )
        self.runtime.sessions.consume_budget('command_run')
        summary = redact(result.stdout)
        evidence = EvidenceRecord(
            evidence_id=new_id('evd'),
            action_id=ctx.action_id,
            kind='command_execution',
            source=f'control/{result.runner_id}',
            observed_at=now(),
            ref=argv[0],
            checksum=digest_bytes(result.stdout.encode('utf-8')),
            verifier=f'{self.spec.tool_id}/{self.spec.version}',
            result='fail' if result.timed_out else 'pass',
            detail=json.dumps(
                {
                    'argv': list(argv),
                    'exit_code': result.exit_code,
                    'timed_out': result.timed_out,
                    'truncated': result.truncated,
                    'output_summary': summary,
                },
                sort_keys=True,
            ),
        )
        return ToolOutcome(
            output={
                'ok': not result.timed_out,
                'argv': list(argv),
                'exit_code': result.exit_code,
                'timed_out': result.timed_out,
                'truncated': result.truncated,
                'output_summary': summary,
                'duration_seconds': round(result.duration_seconds, 3),
            },
            evidence=[evidence],
            cost=0.0,
        )


class BrowserDownloadTool(_ControlServiceTool):
    """Download a file from an approved origin into the approved workspace.

    The download is R2: untrusted external content enters the owner's workspace, so
    it always needs an exact, single-use approval and a control session can never
    satisfy that approval. The session still decides which origins may be fetched
    from and which application may fetch them.

    The staged file is verified before the action may be reported as successful: the
    content type, the byte ceiling, a read-back byte comparison and a SHA-256
    checksum. A download whose verification fails is reported as uncertain and the
    staged file is left in place for the owner to inspect.
    """

    spec = ToolSpec(
        tool_id='control.browser_download',
        version='1',
        title='Download a file from an approved origin into the approved workspace',
        risk=RiskLevel.R2,
        effects=('download_file_to_workspace',),
        args_model=BrowserDownloadArgs,
        writes_file=True,
        max_output_bytes=MAX_DOWNLOAD_BYTES,
    )

    def run(self, args: Any, ctx: ToolContext) -> ToolOutcome:
        assert isinstance(args, BrowserDownloadArgs)
        session = self.runtime.sessions.current()
        if session is None or session.state != 'active':
            raise Refused('No active control session', code='no_active_control_session')
        origin = origin_of_download(args.url)
        if origin is None:
            raise Refused('A download needs an absolute http(s) URL', code='invalid_download_url')
        if not session.covers_app(args.target.app_id):
            raise Refused(
                'The browser application is outside the approved control scope',
                code='app_not_in_session_scope',
            )
        if not session.covers_origin(origin):
            raise Refused(
                f'The origin {origin} is outside the approved control scope',
                code='origin_not_in_session_scope',
            )
        raw_destination = Path(args.destination)
        if not raw_destination.is_absolute():
            raise Refused(
                'The destination must be an absolute path inside the approved workspace',
                code='invalid_download_destination',
            )
        destination = normalised_destination(args.destination)
        # The destination is resolved before anything is fetched, so a download that
        # could never be staged never reaches the transport.
        path = stage_destination(ctx.workspace, destination)
        budget = self.runtime.sessions.check_budget()
        if not budget.granted:
            raise Refused(budget.reason, code=budget.reason)
        ctx.check_deadline()
        response = self.runtime.downloads.fetch(args.url, max_bytes=args.max_bytes)
        if response.status != 200:
            raise Refused(
                f'The download returned HTTP {response.status}',
                code='download_failed',
            )
        if args.expected_content_type and not content_type_matches(
            response.content_type, args.expected_content_type
        ):
            raise Refused(
                f'The download returned content type {response.content_type!r}, '
                f'not {args.expected_content_type!r}',
                code='download_content_type_mismatch',
            )
        if len(response.body) > args.max_bytes:
            raise ToolFailed(
                f'The download is {len(response.body)} bytes, over the {args.max_bytes} byte ceiling'
            )
        output, evidence = create_verified_file(
            path=path,
            payload=response.body,
            ctx=ctx,
            verifier=f'{self.spec.tool_id}/{self.spec.version}',
            max_bytes=args.max_bytes,
        )
        self.runtime.sessions.consume_budget('browser_download')
        output.update(
            {
                'url': args.url,
                'origin': origin,
                'content_type': response.content_type,
            }
        )
        return ToolOutcome(
            output=output,
            evidence=[evidence],
            cost=0.0,
            uncertain=evidence.result != 'pass',
        )


class NotepadSaveTool(_ControlServiceTool):
    """Type a UTF-8 string into a verified Notepad window, save it fresh, verify it.

    This is R2: it drives the owner's own desktop and it writes a file, so it always
    needs an exact, single-use approval and a control session can never satisfy that
    approval. The session still decides which application may be driven.

    The flow behind the tool refuses rather than guesses: a stopped session, an
    unavailable input runtime, a window that is not the foreground window, a name that
    is already taken and a save that cannot be verified all end the run with a reason.
    Nothing is installed and no keystroke is sent blind.
    """

    spec = ToolSpec(
        tool_id='control.notepad_save',
        version='1',
        title='Type text into a verified Notepad window, save it fresh, and verify the bytes',
        risk=RiskLevel.R2,
        effects=('type_into_notepad', 'save_notepad_document'),
        args_model=NotepadSaveArgs,
        writes_file=True,
    )

    def run(self, args: Any, ctx: ToolContext) -> ToolOutcome:
        assert isinstance(args, NotepadSaveArgs)
        destination = Path(normalised_destination(args.destination))
        # The resolved path must be exactly the path the owner approved.
        if ctx.approved_target is not None and str(destination) != ctx.approved_target:
            raise Refused(
                'Resolved path differs from the owner-approved path',
                code='path_differs_from_approval',
            )
        flow = NotepadSaveFlow(
            self.runtime,
            workspace=ctx.workspace,
            text=args.text,
            destination=destination,
            target=args.target,
            adapter_id=args.adapter_id or 'windows',
        )
        outcome = flow.run(action_id=ctx.action_id)
        return ToolOutcome(
            output={
                'ok': outcome.ok,
                'path': outcome.path,
                'adapter_id': outcome.adapter_id,
                'evidence_kind': outcome.evidence_kind,
                'typed_characters': outcome.typed_characters,
                'comparison': outcome.comparison.as_dict(),
                'save': outcome.save_detail,
            },
            evidence=[outcome.evidence],
            cost=0.0,
            uncertain=not outcome.ok,
        )


CONTROL_TOOL_CLASSES: tuple[type[_ControlTool], ...] = (
    ObserveTool,
    CaptureTool,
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

#: The tools that are not desktop actions, and therefore not built on the shared
#: control-tool execution path.
CONTROL_SERVICE_TOOL_CLASSES: tuple[type[_ControlServiceTool], ...] = (
    AppOpenTool,
    CommandRunTool,
    BrowserDownloadTool,
    NotepadSaveTool,
)


def build_control_tools(runtime: ControlRuntime) -> list[Tool]:
    tools: list[Tool] = [tool_class(runtime) for tool_class in CONTROL_TOOL_CLASSES]
    tools.extend(tool_class(runtime) for tool_class in CONTROL_SERVICE_TOOL_CLASSES)
    return tools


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

    Two control tools are deliberately different:

    * ``control.command_run`` acts on the machine, not on a window, so it is scoped
      to the reserved machine scope id a session has to declare explicitly.
    * ``control.browser_download`` has a file as its effect, so the target is the
      staged path. The policy layer then checks that path against the permitted
      root, exactly as it does for every other file effect.
    * ``control.notepad_save`` also has a file as its effect, so its target is the
      fresh file the save will create, and the same permitted-root check applies.
    """
    if tool_id == 'control.app_open':
        launch = AppOpenArgs.model_validate(typed_args)
        return scope_token(launch.app_id, origin_of_download(launch.flow_url) if launch.flow_url else None)
    if tool_id == 'control.command_run':
        return scope_token(MACHINE_SCOPE_APP_ID)
    if tool_id == 'control.browser_download':
        destination = typed_args.get('destination')
        if not isinstance(destination, str) or not destination.strip():
            raise Refused(
                'control.browser_download needs an absolute destination path',
                code='invalid_download_destination',
            )
        return str(normalised_destination(destination))
    if tool_id == 'control.notepad_save':
        destination = typed_args.get('destination')
        if not isinstance(destination, str) or not destination.strip():
            raise Refused(
                'control.notepad_save needs an absolute destination path',
                code='invalid_destination',
            )
        return str(normalised_destination(destination))
    target_data = typed_args.get('target') or {}
    target = ControlTarget.model_validate(target_data)
    url = typed_args.get('url')
    if url is None:
        url = target.url
    return scope_of(target, url)
