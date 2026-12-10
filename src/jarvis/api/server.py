"""Loopback-only FastAPI application hosting the local API and the HUD.

Every ``/api/*`` request must carry a valid session cookie, and every state change must
also carry the CSRF header. ``Host`` and ``Origin`` are checked on every request. There
is no code path that binds a non-loopback address.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from threading import Event, Lock
from typing import Any
from unicodedata import normalize
from urllib.parse import parse_qsl, urlsplit

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from .. import __version__
from ..adapters import build_adapter_registry
from ..app import App
from ..control.models import ControlCategory
from ..core.clock import now
from ..core.errors import InvalidState, JarvisError, NotFound, Refused, UnsafePath, ValidationFailed
from ..core.json_file import read_json_object, write_json_object
from ..diagnostics.system_stats import collect, network_totals
from ..integrations.news import NewsClient
from ..integrations.transports import NewsHttpTransport
from ..memory.models import MemoryCategory, MemoryItem, MemoryStatus
from ..offline.local_speech import local_speech_status, transcribe_local_wav
from ..offline.wake_session import WakeSession
from ..providers.coding_draft import CODING_PROVIDERS, CodingDraft, CodingDraftGate
from ..scheduler.models import Recurrence, ScheduleItem, ScheduleKind, ScheduleStatus
from ..scheduler.timezones import resolve_timezone
from ..studio_episode import check_studio_episode, load_studio_recipe, prepare_studio_episode
from ..tasks.specialists import (
    AGENT_CHECK_STEPS,
    SNAPSHOT_PROVIDER,
    STATUS_TOOL,
    is_agent_check_goal,
    is_system_status_goal,
)
from ..voice.language import detect_language
from ..voice_console import voice_doctor
from ..voice_console import voice_turn as run_voice_turn
from ..workbench import MediaHandoff, ProjectName, SavedProject, export_media_handoff
from .auth import CSRF_HEADER, SESSION_COOKIE, SESSION_TTL_SECONDS, SessionAuth, assert_loopback
from .events import EventHub
from .schemas import (
    ApproveActionRequest,
    ControlActionRequest,
    ControlSessionRequest,
    DotFallbackRequest,
    DotOpenRequest,
    DotPreviewRequest,
    DotReplyRequest,
    EngineObserveRequest,
    GeminiCancelRequest,
    GeminiTurnRequest,
    LocalAudioPreferenceRequest,
    LocalQuietHoursRequest,
    LocalReminderRequest,
    LocalReminderSeenRequest,
    LocalSpeechRequest,
    MemoryNoteRequest,
    MemoryNoteSearchRequest,
    MicrophoneCheckRequest,
    MissionAdvanceRequest,
    MissionCheckpointRequest,
    MissionReasonRequest,
    MissionRequest,
    MobileBindAuthorisationRequest,
    MobileBindRevokeRequest,
    MobilePairReviewRequest,
    PluginStateRequest,
    ProviderSettingsRequest,
    SelfDevRunRequest,
    SubmitTaskRequest,
    VoiceTurnRequest,
    WorkflowOwnerRequest,
    WorkflowRequest,
    WorkflowVersionRequest,
)

#: ``src/jarvis/api/server.py`` -> project root -> ``apps/hud``.
HUD_ROOT = Path(__file__).resolve().parents[3] / 'apps' / 'hud'
WORLD_NEWS_FEED = 'https://feeds.bbci.co.uk/news/world/rss.xml'

STATE_CHANGING_METHODS = frozenset({'POST', 'PUT', 'PATCH', 'DELETE'})

#: FastAPI's native OpenTelemetry integration is switched off in every respect. See the
#: comment in :func:`create_app` for why.
TELEMETRY_DISABLED: dict[str, bool] = {
    'tracing': False,
    'metrics': False,
    'logs': False,
    'operation_spans': False,
    'auto_configure': False,
}

#: Most specific first.
ERROR_STATUS: tuple[tuple[type[JarvisError], int], ...] = (
    (NotFound, 404),
    (UnsafePath, 403),
    (InvalidState, 409),
    (ValidationFailed, 400),
    (Refused, 403),
)


def _status_for(exc: JarvisError) -> int:
    for error_type, status in ERROR_STATUS:
        if isinstance(exc, error_type):
            return status
    return 400


def _error(error_code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse({'error_code': error_code, 'message': message}, status_code=status)


def hud_dist_path() -> Path:
    """Locate the dashboard built alongside the imported backend, not a development checkout."""
    return HUD_ROOT / 'dist'


def create_app(app: App, *, port: int = 8765, serve_hud: bool = True) -> FastAPI:
    auth = SessionAuth(app.repos, port=port, owner_id=app.orchestrator.owner_id)
    hub = EventHub()
    closing = Event()

    api = FastAPI(
        title='JARVIS M-CORE 2.0 local API',
        version=__version__,
        docs_url=None,  # no unauthenticated HTML explorer
        redoc_url=None,
        openapi_url='/api/openapi.json',  # still generated, still session-protected
        # Telemetry is deliberately off. This is a loopback-only local API that exports
        # nothing, and FastAPI's optional OpenTelemetry hooks would otherwise make the
        # runtime depend on whichever opentelemetry version happens to be installed: a
        # freshly resolved SDK with a different `get_logger` signature breaks every
        # request. Turning it off removes an unused dependency surface and makes the
        # server deterministic.
        telemetry=TELEMETRY_DISABLED,
    )
    api.state.auth = auth
    api.state.hub = hub
    api.state.jarvis = app

    # ------------------------------------------------------------------ mobile
    # Mounted beside the API and deliberately **not** under /api/: a phone holds a device
    # credential, never the owner's session cookie, and the two are never interchangeable.
    # The routes are loopback-only unless an owner records an explicit bind authorisation.
    from ..mobile import SessionOwnerAuthoriser
    from ..mobile import mount as mount_mobile

    api.state.mobile_router = mount_mobile(
        api,
        app.mobile,
        prefix='/mobile',
        owner_auth=SessionOwnerAuthoriser(auth),
    )

    # ------------------------------------------------------------------ guard
    @api.middleware('http')
    async def guard(request: Request, call_next: Any) -> Any:
        if not auth.host_ok(request.headers.get('host')):
            return _error('host_not_allowed', 'Host header is not an allowed loopback name.', 403)
        if not auth.origin_ok(request.headers.get('origin')):
            return _error('origin_not_allowed', 'Origin is not allowed.', 403)

        if closing.is_set() and (request.url.path.startswith('/api/') or request.url.path == '/auth/bootstrap'):
            return _error('desktop_closing', 'JARVIS is closing. Open it again to start a new session.', 503)
        if request.url.path.startswith('/api/'):
            session = auth.lookup(request.cookies.get(SESSION_COOKIE))
            if session is None:
                return _error('unauthenticated', 'A valid owner session is required.', 401)
            if request.method in STATE_CHANGING_METHODS and not auth.csrf_matches(
                session, request.headers.get(CSRF_HEADER)
            ):
                return _error('csrf_failed', f'Missing or invalid {CSRF_HEADER} header.', 403)
            request.state.session = session

        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    # --------------------------------------------------------------- handlers
    @api.exception_handler(JarvisError)
    async def on_jarvis_error(request: Request, exc: JarvisError) -> JSONResponse:
        return _error(exc.code, exc.message, _status_for(exc))

    @api.exception_handler(RequestValidationError)
    async def on_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error('request_invalid', 'Request body or parameters failed validation.', 422)

    # ----------------------------------------------------------------- public
    @api.get('/health')
    def health() -> dict[str, Any]:
        return {
            'status': 'ok',
            'version': __version__,
            'phase': 1,
            'provider': 'mock',
            'network_requests': False,
            'stopped': app.repos.is_stopped(),
            'time': now(),
        }

    @api.get('/auth/bootstrap')
    def bootstrap(token: str = Query(..., min_length=16, max_length=256)) -> Any:
        redeemed = auth.redeem_bootstrap(token)
        if redeemed is None:
            raise Refused('Bootstrap token is invalid, expired or already used')
        session_token, _csrf = redeemed
        response = RedirectResponse('/', status_code=303)
        # HttpOnly + SameSite=Strict. `secure` stays false because the transport is plain
        # HTTP on loopback; there is no non-loopback listener to protect.
        response.set_cookie(
            SESSION_COOKIE,
            session_token,
            httponly=True,
            samesite='strict',
            secure=False,
            max_age=int(SESSION_TTL_SECONDS),
            path='/',
        )
        return response

    # ---------------------------------------------------------------- session
    @api.get('/api/session')
    def session_info(request: Request) -> dict[str, Any]:
        row = request.state.session
        return {'owner_id': row['owner_id'], 'csrf_token': row['csrf_token'], 'expires_at': row['expires_at']}

    @api.post('/api/auth/logout')
    def logout(request: Request) -> Any:
        session_id = request.state.session['session_id']
        auth.revoke(session_id)
        coding_drafts.cancel(owner_session=session_id)
        response = JSONResponse({'ok': True})
        response.delete_cookie(SESSION_COOKIE, path='/')
        return response

    def send_coding_draft(draft: CodingDraft) -> dict[str, Any]:
        if closing.is_set() or app.repos.is_stopped():
            raise Refused('Execution has stopped. Prepare a new draft after resuming.', code='stopped')
        return app.provider_settings.request_coding_draft(draft.provider_id, draft.text)

    coding_drafts = CodingDraftGate(send=send_coding_draft)

    # ------------------------------------------------------------------ reads
    @api.get('/api/capabilities')
    def capabilities() -> dict[str, Any]:
        return app.orchestrator.capabilities()

    @api.get('/api/system')
    def system() -> dict[str, Any]:
        return {**collect(root=app.workspace), 'network_totals': network_totals()}

    @api.get('/api/status')
    def status() -> dict[str, Any]:
        report = app.orchestrator.status()
        # The HUD's dock shows the protocol it is talking, so the version has to
        # come from the running build rather than from the page.
        report['version'] = __version__
        return report

    # ------------------------------------------------------------- providers
    from ..providers.gemini_free_tier import FreeTierGemini
    free_gemini = FreeTierGemini(app)
    local_wake = WakeSession()
    local_dictation = WakeSession()

    def begin_shutdown() -> None:
        # Seal intake before closing the live microphone, websocket and audio queue.
        closing.set()
        coding_drafts.cancel()
        local_wake.cancel()
        local_dictation.cancel()
        free_gemini.close()

    api.state.begin_shutdown = begin_shutdown

    @api.get('/api/gemini/status')
    def gemini_status(
        audio_turn: str | None = Query(default=None, min_length=1, max_length=64),
        offset: int = Query(default=0, ge=0, le=2880000, multiple_of=2),
    ) -> dict:
        return free_gemini.status(audio_turn, offset)

    @api.post('/api/gemini/turn')
    def gemini_turn(body: GeminiTurnRequest) -> dict:
        if not body.text.strip() and body.device_id is None:
            raise ValidationFailed('Enter a message or select a microphone.')
        if body.hold:
            if not body.device_id or not body.turn_id or body.live or body.text.strip() or body.attachments:
                raise ValidationFailed('Hold to talk needs one microphone turn ID without text or attachments.')
            return free_gemini.turn('', body.device_id, body.turn_id, hold=True)
        if body.attachments:
            if body.live or body.hold or body.device_id is not None or not body.text.strip():
                raise ValidationFailed('Attachments require an explicit typed Gemini Chat message.')
            if sum(len(item.text) for item in body.attachments) > 8000:
                raise ValidationFailed('Attachment text exceeds the 8,000-character limit.')
            return free_gemini.turn(body.text.strip(), attachments=[item.model_dump() for item in body.attachments])
        if body.hold:
            return free_gemini.turn(body.text.strip(), body.device_id, body.turn_id, live=body.live, hold=True)
        return free_gemini.turn(body.text.strip(), body.device_id, body.turn_id, live=body.live)

    @api.post('/api/gemini/finish-hold')
    def gemini_finish_hold(body: GeminiCancelRequest) -> dict[str, bool]:
        return {'accepted': free_gemini.finish_hold(body.turn_id)}

    @api.post('/api/gemini/cancel')
    def gemini_cancel(body: GeminiCancelRequest) -> dict:
        free_gemini.cancel(body.turn_id)
        return {'closed': True}

    def provider_view(row: Any) -> dict[str, Any]:
        view = row.as_dict()
        if view['provider_id'] == 'gemini_live':
            status = free_gemini.status()
            view['free_tier_verified'] = status['ready']
            view['gemini_readiness'] = status['readiness']
            view['gemini_readiness_message'] = status.get('reason')
        return view

    @api.get('/api/providers')
    def providers() -> dict[str, Any]:
        """The masked provider view: presence, switches, ceilings, reasons.

        No credential value is ever part of this answer, and the check is local, so
        looking at it can never cost anything.
        """
        rows = [provider_view(row) for row in app.provider_settings.all()]
        return {
            'providers': rows,
            'live_requests_possible': any(
                row['owner_enabled'] and not row['blocked_reason'] for row in rows
            ),
            'spending_cap_total': round(sum(row['spending_cap'] for row in rows), 6),
        }

    @api.post('/api/providers/{provider_id}/coding-preview')
    def request_coding_preview(provider_id: str, body: dict[str, Any], request: Request) -> Any:
        """Record the exact coding request and show it. Nothing is sent.

        The server owns the pending draft, so the text the owner reads is the text that
        will be sent - and only that text. The approval id is what authorises the send.
        """
        if app.repos.is_stopped():
            return _error('stopped', 'Emergency stop is engaged.', 409)
        if provider_id not in CODING_PROVIDERS:
            return _error('unsupported_provider', 'Select a supported coding provider.', 400)
        if set(body) != {'message'} or not isinstance(body['message'], str) or not body['message'].strip() or len(body['message']) > 3000:
            return _error('request_invalid', 'Enter a coding request of 1 to 3000 characters.', 422)
        draft = coding_drafts.preview(
            provider_id=provider_id, text=body['message'], owner_session=request.state.session['session_id']
        )
        return {
            'approval_id': draft.approval_id,
            'provider_id': draft.provider_id,
            'destination': draft.destination,
            'text': draft.text,
            'redactions': list(draft.redactions),
            'sent': False,
            'note': 'This is the exact text that will be sent. Nothing was sent.',
        }

    @api.post('/api/providers/{provider_id}/coding-draft')
    def request_coding_draft(provider_id: str, body: dict[str, Any], request: Request) -> Any:
        """Send a recorded coding request once, with the owner's approval.

        The request body carries the approval id, not the text: the server sends what it
        recorded, so a caller cannot send a message the owner never saw.
        """
        if app.repos.is_stopped():
            return _error('stopped', 'Emergency stop is engaged.', 409)
        if provider_id not in CODING_PROVIDERS:
            return _error('unsupported_provider', 'Select a supported coding provider.', 400)
        if set(body) != {'approval_id'} or not isinstance(body['approval_id'], str) or not body['approval_id']:
            return _error('request_invalid', 'Send the approval id of a prepared draft.', 422)
        try:
            result = coding_drafts.send(
                body['approval_id'], owner_session=request.state.session['session_id'], provider_id=provider_id
            )
        except Refused as exc:
            return _error(exc.code, exc.message, 403)
        return result

    @api.post('/api/providers/{provider_id}')
    def update_provider(provider_id: str, body: ProviderSettingsRequest) -> dict[str, Any]:
        """The owner's change to one provider.

        A credential is written and never answered back. The response is the same
        masked view the read returns, so the HUD cannot learn the value either.
        """
        try:
            if body.clear_credential:
                row = app.provider_settings.clear_credential(provider_id)
            elif body.credential is not None:
                row = app.provider_settings.store_credential(provider_id, body.credential)
            elif body.owner_enabled is not None:
                row = app.provider_settings.set_authorised(provider_id, body.owner_enabled)
            elif body.spending_cap is not None:
                row = app.provider_settings.set_cap(provider_id, body.spending_cap)
            else:
                return _error('nothing_to_change', 'No change was requested.', 400)
        except JarvisError as exc:
            return _error(exc.code, exc.message, 400)
        coding_drafts.cancel(provider_id=provider_id)
        return {'provider': provider_view(row)}

    @api.get('/api/adapters')
    def adapters() -> dict[str, Any]:
        """Every adapter this build has, through one versioned contract.

        The report names the contract version, the family, the capabilities, the
        honest health and the usage. Nothing here performs an effect.
        """
        return build_adapter_registry(app).describe()

    @api.get('/api/setup')
    def setup_guide() -> dict[str, Any]:
        """The guided setup, measured on this installation right now."""
        return app.setup.report()

    # ----------------------------------------------------------------- missions
    @api.get('/api/missions')
    def list_missions() -> dict[str, Any]:
        return {
            'missions': [mission.as_dict() | {'execution': app.mission_runner.info(mission.mission_id)}
                         for mission in app.missions.list_missions()],
            'counts': app.missions.counts(),
        }

    @api.post('/api/missions', status_code=201)
    def create_mission(body: MissionRequest) -> dict[str, Any]:
        mission = app.missions.create(
            goal=body.goal,
            checkpoints=body.checkpoints,
            notes=body.notes,
        )
        hub.publish({'type': 'mission_changed', 'mission_id': mission.mission_id, 'time': now()})
        return mission.as_dict()

    @api.get('/api/missions/{mission_id}')
    def get_mission(mission_id: str) -> dict[str, Any]:
        return app.missions.get(mission_id).as_dict() | {'execution': app.mission_runner.info(mission_id)}

    @api.post('/api/missions/{mission_id}/advance')
    def advance_mission(mission_id: str, body: MissionAdvanceRequest) -> dict[str, Any]:
        result = app.mission_runner.advance(mission_id, expected_version=body.expected_plan_version,
                                             checkpoint_id=body.checkpoint_id)
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return result

    @api.post('/api/missions/{mission_id}/recover')
    def recover_mission_execution(mission_id: str) -> dict[str, Any]:
        result = app.mission_runner.recover(mission_id)
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return result

    @api.post('/api/missions/{mission_id}/checkpoints', status_code=201)
    def add_mission_checkpoint(mission_id: str, body: MissionCheckpointRequest) -> dict[str, Any]:
        if not body.title:
            raise ValidationFailed('A checkpoint needs a title')
        mission = app.missions.add_checkpoint(mission_id, title=body.title)
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return mission.as_dict()

    @api.post('/api/missions/{mission_id}/checkpoints/{checkpoint_id}')
    def update_mission_checkpoint(
        mission_id: str, checkpoint_id: str, body: MissionCheckpointRequest
    ) -> dict[str, Any]:
        if body.status is None:
            raise ValidationFailed('A checkpoint update needs a status')
        mission = app.missions.set_checkpoint(
            mission_id,
            checkpoint_id,
            status=body.status,
            detail=body.detail,
            task_id=body.task_id,
            evidence_count=body.evidence_count,
        )
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return mission.as_dict()

    @api.post('/api/missions/{mission_id}/tasks/{task_id}')
    def link_mission_task(mission_id: str, task_id: str) -> dict[str, Any]:
        mission = app.missions.link_task(mission_id, task_id)
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return mission.as_dict()

    @api.post('/api/missions/{mission_id}/complete')
    def complete_mission(mission_id: str) -> dict[str, Any]:
        """Complete a mission. Refused while a checkpoint is still open."""
        mission = (app.mission_runner.complete(mission_id) if app.mission_runner.info(mission_id)
                   else app.missions.complete(mission_id))
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return mission.as_dict()

    @api.post('/api/missions/{mission_id}/block')
    def block_mission(mission_id: str, body: MissionReasonRequest) -> dict[str, Any]:
        mission = app.missions.block(mission_id, reason=body.reason)
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return mission.as_dict()

    @api.post('/api/missions/{mission_id}/resume')
    def resume_mission(mission_id: str) -> dict[str, Any]:
        mission = app.missions.resume(mission_id)
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return mission.as_dict()

    @api.post('/api/missions/{mission_id}/cancel')
    def cancel_mission(mission_id: str, body: MissionReasonRequest) -> dict[str, Any]:
        mission = app.missions.cancel(mission_id, reason=body.reason)
        hub.publish({'type': 'mission_changed', 'mission_id': mission_id, 'time': now()})
        return mission.as_dict()

    # ---------------------------------------------------------------- workflows
    def assert_workflow_revision(workflow_id: str, expected_version: int | None) -> None:
        if expected_version is not None and app.memory.workflows.get(workflow_id).version != expected_version:
            raise Refused('Workflow changed. Refresh before deciding.', code='workflow_changed')

    @api.get('/api/workflows')
    def list_workflows() -> dict[str, Any]:
        """The review surface: every workflow, what it does and what changed."""
        workflows = app.memory.workflows
        return {
            'workflows': workflows.review(),
            'counts': workflows.counts(),
        }

    @api.post('/api/workflows', status_code=201)
    def propose_workflow(body: WorkflowRequest) -> dict[str, Any]:
        workflow = app.memory.workflows.propose(
            name=body.name,
            steps=body.steps,
            source=body.source,
            notes=body.notes,
        )
        hub.publish({'type': 'workflow_changed', 'workflow_id': workflow.workflow_id, 'time': now()})
        return workflow.as_dict()

    @api.post('/api/workflows/{workflow_id}/approve')
    def approve_workflow(workflow_id: str, body: WorkflowOwnerRequest) -> dict[str, Any]:
        workflow = app.memory.workflows.approve(
            workflow_id, owner_id=body.owner_id, notes=body.reason,
            expected_version=body.expected_version,
        )
        hub.publish({'type': 'workflow_changed', 'workflow_id': workflow_id, 'time': now()})
        return workflow.as_dict()

    @api.post('/api/workflows/{workflow_id}/reject')
    def reject_workflow(workflow_id: str, body: WorkflowOwnerRequest) -> dict[str, Any]:
        with app.db.tx():
            assert_workflow_revision(workflow_id, body.expected_version)
            workflow = app.memory.workflows.reject(
                workflow_id, owner_id=body.owner_id, reason=body.reason
            )
        hub.publish({'type': 'workflow_changed', 'workflow_id': workflow_id, 'time': now()})
        return workflow.as_dict()

    @api.post('/api/workflows/{workflow_id}/versions')
    def publish_workflow_version(workflow_id: str, body: WorkflowVersionRequest) -> dict[str, Any]:
        with app.db.tx():
            assert_workflow_revision(workflow_id, body.expected_version)
            workflow = app.memory.workflows.publish_version(
                workflow_id,
                steps=body.steps,
                name=body.name,
                notes=body.notes,
                owner_id=app.orchestrator.owner_id,
            )
        hub.publish({'type': 'workflow_changed', 'workflow_id': workflow_id, 'time': now()})
        return workflow.as_dict()

    @api.get('/api/workflows/{workflow_id}/versions')
    def workflow_versions(workflow_id: str) -> dict[str, Any]:
        versions = app.memory.workflows.versions(workflow_id)
        return {'workflow_id': workflow_id, 'versions': [item.as_dict() for item in versions]}

    @api.post('/api/workflows/{workflow_id}/disable')
    def disable_workflow(workflow_id: str) -> dict[str, Any]:
        workflow = app.memory.workflows.disable(workflow_id)
        hub.publish({'type': 'workflow_changed', 'workflow_id': workflow_id, 'time': now()})
        return workflow.as_dict()

    @api.post('/api/workflows/{workflow_id}/enable')
    def enable_workflow(workflow_id: str) -> dict[str, Any]:
        workflow = app.memory.workflows.enable(workflow_id)
        hub.publish({'type': 'workflow_changed', 'workflow_id': workflow_id, 'time': now()})
        return workflow.as_dict()

    @api.delete('/api/workflows/{workflow_id}')
    def delete_workflow(workflow_id: str, body: WorkflowOwnerRequest) -> dict[str, Any]:
        with app.db.tx():
            assert_workflow_revision(workflow_id, body.expected_version)
            app.memory.workflows.delete(workflow_id, owner_id=body.owner_id)
        hub.publish({'type': 'workflow_changed', 'workflow_id': workflow_id, 'time': now()})
        return {'deleted': workflow_id}

    @api.get('/api/tasks')
    def list_tasks(limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
        return {'tasks': app.orchestrator.status()['tasks'][:limit]}

    @api.get('/api/tasks/{task_id}')
    def get_task(task_id: str) -> dict[str, Any]:
        return app.orchestrator.get_task(task_id)

    @api.get('/api/audit')
    def audit(limit: int = Query(50, ge=1, le=500)) -> dict[str, Any]:
        return {
            'chain': app.audit.verify_chain(),
            'count': app.audit.count(),
            'events': app.audit.recent(limit),
        }

    # ------------------------------------------------------------------ memory
    # Owner-controlled memory. Listing, review, correction, deletion and export are all
    # the owner's; deletion removes the record and its index entries.
    @api.get('/api/memory')
    def memory_list(limit: int = Query(100, ge=1, le=500)) -> dict[str, Any]:
        items = app.memory.store.list_items(limit=limit)
        return {
            'items': [item.model_dump(mode='json') for item in items],
            'counts': app.memory.store.counts(),
        }

    def private_note_view(item: MemoryItem) -> dict[str, Any]:
        return item.model_dump(mode='json', include={'memory_id', 'content', 'updated_at'})

    def private_notes(query: str = '') -> dict[str, Any]:
        notes = app.memory.store.list_items(
            category=MemoryCategory.PRIVATE_NOTE, status=MemoryStatus.ACTIVE,
            text_contains=normalize('NFC', query.strip()), limit=100,
        )
        return {'items': [private_note_view(item) for item in notes]}

    @api.get('/api/memory/notes')
    def private_notes_list() -> dict[str, Any]:
        return private_notes()

    @api.post('/api/memory/notes/search')
    def private_notes_search(body: MemoryNoteSearchRequest) -> dict[str, Any]:
        return private_notes(body.query)

    @api.post('/api/memory/notes', status_code=201)
    def private_note_create(body: MemoryNoteRequest) -> dict[str, Any]:
        note = app.memory.remember(normalize('NFC', body.content), category=MemoryCategory.PRIVATE_NOTE)
        return private_note_view(note)

    def require_private_note(memory_id: str) -> None:
        note = app.memory.store.get(memory_id)
        if note.category is not MemoryCategory.PRIVATE_NOTE:
            raise NotFound('Unknown private note.')

    @api.put('/api/memory/notes/{memory_id}')
    def private_note_update(memory_id: str, body: MemoryNoteRequest) -> dict[str, Any]:
        require_private_note(memory_id)
        return private_note_view(app.memory.store.correct(memory_id, normalize('NFC', body.content)))

    @api.delete('/api/memory/notes/{memory_id}')
    def private_note_delete(memory_id: str) -> dict[str, str]:
        require_private_note(memory_id)
        app.memory.store.delete(memory_id)
        return {'deleted': memory_id}

    @api.get('/api/memory/capabilities')
    def memory_capabilities() -> dict[str, Any]:
        return app.memory.capability_report()

    @api.get('/api/memory/export')
    def memory_export() -> dict[str, Any]:
        return app.memory.store.export()

    @api.delete('/api/memory/{memory_id}')
    def memory_delete(memory_id: str) -> dict[str, Any]:
        app.memory.store.delete(memory_id)
        hub.publish({'type': 'memory_changed', 'memory_id': memory_id, 'time': now()})
        return {'deleted': memory_id, 'counts': app.memory.store.counts()}

    @api.get('/api/mcp/capabilities')
    def mcp_capabilities() -> dict[str, Any]:
        return app.mcp_registry.capability_report()

    @api.get('/api/scheduler/capabilities')
    def scheduler_capabilities() -> dict[str, Any]:
        return app.scheduler.capability_report()

    local_routine_lock = Lock()
    quiet_hours = app.scheduler.quiet_hours

    def local_routine_summary(item: ScheduleItem) -> dict[str, Any]:
        return {'schedule_id': item.schedule_id, 'kind': item.kind.value, 'title': item.title,
                'due_at': item.due_at, 'recurrence': item.recurrence.value,
                'timezone': item.timezone,
                'can_mark_seen': item.metadata.get('hud_only') is True and item.source == 'owner'
                                 and item.kind is ScheduleKind.REMINDER,
                'can_cancel': item.kind is ScheduleKind.REMINDER and item.source == 'owner'
                              and item.status is ScheduleStatus.SCHEDULED}

    @api.get('/api/scheduler/local-routines')
    def scheduler_local_routines() -> dict[str, Any]:
        # A local read of the owner's saved schedule, not a notification pump.
        items = app.scheduler.items(status=ScheduleStatus.SCHEDULED, limit=30)
        return {'items': [local_routine_summary(item) for item in items]}

    @api.get('/api/scheduler/local-quiet-hours')
    def local_quiet_hours() -> dict[str, Any]:
        return quiet_hours.view(now())

    @api.put('/api/scheduler/local-quiet-hours')
    def save_local_quiet_hours(body: LocalQuietHoursRequest) -> dict[str, Any]:
        if app.repos.is_stopped():
            raise Refused('Emergency Stop is active; quiet hours were not changed.')
        quiet_hours.save(body.enabled, body.start, body.end)
        return quiet_hours.view(now())

    @api.get('/api/scheduler/due-local-reminders')
    def due_local_reminders() -> dict[str, Any]:
        # A visible-HUD inbox, not OS delivery. A repeated read never consumes
        # a reminder, fires an alarm, or calls the scheduler's notifier.
        if app.repos.is_stopped():
            return {'items': []}
        stamp = now()
        rows = app.scheduler.items(kind=ScheduleKind.REMINDER, status=ScheduleStatus.SCHEDULED, limit=30)
        owner_due = [local_routine_summary(item) for item in rows
                     if item.source == 'owner' and item.due_at <= stamp]
        return {'items': owner_due[:5]}

    @api.post('/api/scheduler/local-routines', status_code=201)
    def create_local_reminder(body: LocalReminderRequest) -> dict[str, Any]:
        with local_routine_lock, app.db.tx():
            if app.repos.is_stopped():
                raise Refused('Emergency stop is active; a reminder was not scheduled.')
            stamp = now()
            if not stamp < body.due_at <= stamp + 366 * 86400:
                raise ValidationFailed('Choose a future reminder time within one year.')
            repeat = Recurrence(body.recurrence)
            timezone = body.timezone or 'UTC'
            if repeat is not Recurrence.NONE:
                if body.timezone is None:
                    raise ValidationFailed('Choose the timezone for this repeating reminder.')
                resolve_timezone(timezone)
            else:
                timezone = 'UTC'
            item = app.scheduler.schedule(
                kind=ScheduleKind.REMINDER, title=body.title, due_at=body.due_at,
                timezone=timezone, recurrence=repeat,
                metadata={'hud_only': True, 'anchor_at': body.due_at} if repeat is not Recurrence.NONE else None,
            )
            return local_routine_summary(item)

    @api.post('/api/scheduler/local-routines/{schedule_id}/seen')
    def mark_local_reminder_seen(schedule_id: str, body: LocalReminderSeenRequest) -> dict[str, Any]:
        with local_routine_lock, app.db.tx():
            if app.repos.is_stopped():
                raise Refused('Emergency stop is active; the reminder was not changed.')
            item = app.scheduler.store.find(schedule_id)
            if item is None or item.kind is not ScheduleKind.REMINDER or item.source != 'owner':
                raise NotFound('Owner reminder not found.')
            moved = app.scheduler.mark_local_occurrence_seen(item, expected_due=body.due_at, ts=now())
            return local_routine_summary(moved)

    @api.post('/api/scheduler/local-routines/{schedule_id}/cancel')
    def cancel_local_reminder(schedule_id: str) -> dict[str, Any]:
        with local_routine_lock:
            item = app.scheduler.store.find(schedule_id)
            if item is None or item.kind is not ScheduleKind.REMINDER or item.source != 'owner':
                raise NotFound('Owner reminder not found.')
            if item.status is not ScheduleStatus.SCHEDULED:
                raise InvalidState('This reminder is not scheduled.')
            return local_routine_summary(app.scheduler.cancel(schedule_id))

    @api.get('/api/integrations/capabilities')
    def integrations_capabilities() -> dict[str, Any]:
        return app.integrations.capability_report()

    project_bookmarks = Path(app.root) / 'saved-projects.json'
    project_bookmarks_lock = Lock()

    @api.get('/api/workbench/projects')
    def saved_projects() -> dict[str, Any]:
        return {'projects': list(read_json_object(project_bookmarks).values())}

    @api.put('/api/workbench/projects')
    def save_project(body: SavedProject) -> dict[str, Any]:
        with project_bookmarks_lock:
            projects = read_json_object(project_bookmarks)
            key = body.name.casefold()
            if key not in projects and len(projects) >= 100:
                raise ValidationFailed('Remove a bookmark before saving another one. The limit is 100.')
            projects[key] = body.model_dump(mode='json')
            write_json_object(project_bookmarks, projects)
        return {'projects': list(projects.values())}

    @api.delete('/api/workbench/projects')
    def remove_project(name: ProjectName) -> dict[str, Any]:
        with project_bookmarks_lock:
            projects = read_json_object(project_bookmarks)
            if name.casefold() in projects:
                del projects[name.casefold()]
                write_json_object(project_bookmarks, projects)
        return {'projects': list(projects.values())}

    @api.post('/api/workbench/media', status_code=201)
    def media_handoff(body: MediaHandoff) -> dict[str, str]:
        if app.repos.is_stopped():
            raise Refused('Resume execution before writing an editor handoff.')
        return {'path': str(export_media_handoff(app.workspace, body))}

    studio_lock = Lock()

    @api.get('/api/workbench/episode/check')
    def check_episode() -> dict[str, Any]:
        with studio_lock:
            if app.repos.is_stopped():
                raise Refused('Resume execution before checking the episode.', code='emergency_stopped')
            recipe = load_studio_recipe(Path(app.root) / 'studio-episode.json')
            return check_studio_episode(recipe)

    @api.post('/api/workbench/episode/prepare')
    def prepare_episode() -> dict[str, Any]:
        def check_active() -> None:
            if app.repos.is_stopped():
                raise Refused('Resume execution before preparing the episode.', code='emergency_stopped')

        with studio_lock:
            check_active()
            recipe = load_studio_recipe(Path(app.root) / 'studio-episode.json')
            return prepare_studio_episode(recipe, check_active)

    news_cache = Path(app.root) / 'public-headlines.json'
    news_refresh_lock = Lock()

    @api.get('/api/news')
    def news_headlines() -> dict[str, Any]:
        return read_json_object(news_cache) or {'items': [], 'updated_at': None}

    @api.post('/api/news/refresh')
    def refresh_news() -> dict[str, Any]:
        # An owner click authorizes this single public read. Startup reads the local cache only.
        with news_refresh_lock:
            if app.repos.is_stopped():
                raise Refused('Resume execution before refreshing news.')
            transport = NewsHttpTransport(feed_url=WORLD_NEWS_FEED, timeout=7)
            try:
                result = NewsClient(transport=transport, enabled=True).headlines(limit=8)
                items = [item.model_dump(include={'headline', 'source', 'published_at', 'url'}) for item in result.items()]
                if not items:
                    raise Refused('BBC World News returned no headlines. The prior update was kept.')
                payload = {'items': items, 'updated_at': now()}
                write_json_object(news_cache, payload)
                return payload
            finally:
                transport.close()

    # ----------------------------------------------------------------- writes
    @api.post('/api/tasks', status_code=201)
    def create_task(body: SubmitTaskRequest) -> dict[str, Any]:
        locale = body.locale
        if locale == 'auto':
            locale = detect_language(body.goal).language or 'en'
        result = app.orchestrator.submit(body.goal, locale=locale, source=body.source)
        task = result['task']
        actions = result['actions']
        # Only exact server-pinned R0 observations can auto-run. File reports,
        # provider plans and mixed requests retain the existing review flow.
        if (is_system_status_goal(body.goal) and task['provider_id'] == SNAPSHOT_PROVIDER
                and task['status'] == 'QUEUED' and len(actions) == 1
                and actions[0]['tool_id'] == STATUS_TOOL and actions[0]['risk'] == 'R0'
                and actions[0]['effects'] == ['read_local_system_stats']) or (is_agent_check_goal(body.goal) and task['provider_id'] == SNAPSHOT_PROVIDER
                and task['status'] == 'QUEUED' and len(actions) == len(AGENT_CHECK_STEPS)
                and all(action['tool_id'] == tool and action['tool_version'] == '1'
                        and action['effects'] == [effect] and action['risk'] == 'R0'
                        and action['typed_args'] == {}
                        for action, (tool, effect) in zip(actions, AGENT_CHECK_STEPS, strict=True))):
            result = app.orchestrator.run(task['task_id'])
        hub.publish({'type': 'task_updated', 'task_id': result['task']['task_id'], 'time': now()})
        return result

    @api.post('/api/tasks/{task_id}/run')
    def run_task(task_id: str) -> dict[str, Any]:
        result = app.orchestrator.run(task_id)
        hub.publish({'type': 'task_updated', 'task_id': task_id, 'time': now()})
        return result

    @api.post('/api/tasks/{task_id}/cancel')
    def cancel_task(task_id: str) -> dict[str, Any]:
        result = app.orchestrator.cancel(task_id)
        hub.publish({'type': 'task_updated', 'task_id': task_id, 'time': now()})
        return result

    @api.post('/api/actions/{action_id}/approve')
    def approve_action(action_id: str, body: ApproveActionRequest) -> dict[str, Any]:
        result = app.orchestrator.approve_action(action_id, body.action_hash)
        hub.publish({'type': 'task_updated', 'task_id': result['task']['task_id'], 'time': now()})
        return result

    @api.post('/api/actions/{action_id}/deny')
    def deny_action(action_id: str) -> dict[str, Any]:
        result = app.orchestrator.deny_action(action_id)
        hub.publish({'type': 'task_updated', 'task_id': result['task']['task_id'], 'time': now()})
        return result

    @api.post('/api/emergency-stop')
    def emergency_stop() -> dict[str, Any]:
        report = app.orchestrator.emergency_stop()
        local_wake.cancel()
        local_dictation.cancel()
        coding_drafts.cancel()
        app.control.emergency_stop(actor='owner')
        free_gemini.cancel()
        hub.publish({'type': 'status_changed', 'stopped': True, 'time': now()})
        return report

    @api.post('/api/emergency-resume')
    def emergency_resume() -> dict[str, Any]:
        report = app.orchestrator.emergency_resume()
        hub.publish({'type': 'status_changed', 'stopped': False, 'time': now()})
        return report

    # -------------------------------------------------------------- event stream
    @api.websocket('/ws/events')
    async def ws_events(websocket: WebSocket) -> None:
        if closing.is_set():
            await websocket.close(code=1012)
            return
        if not auth.host_ok(websocket.headers.get('host')) or not auth.origin_ok(websocket.headers.get('origin')):
            await websocket.close(code=1008)
            return
        if auth.lookup(websocket.cookies.get(SESSION_COOKIE)) is None:
            await websocket.close(code=1008)
            return
        await websocket.accept()
        entry = hub.subscribe()
        _, queue = entry
        try:
            await websocket.send_json({'type': 'connected', 'time': now()})
            while True:
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                except TimeoutError:
                    await websocket.send_json({'type': 'heartbeat', 'time': now()})
                    continue
                await websocket.send_json(payload)
        except (WebSocketDisconnect, RuntimeError):
            pass
        except asyncio.CancelledError:
            # The server is shutting down and cancelled this wait. That is a
            # normal end to the connection, not an error to report.
            pass
        finally:
            hub.unsubscribe(entry)

    @api.get('/api/plugins')
    def built_in_plugins() -> dict[str, Any]:
        assert app.plugins is not None
        return app.plugins.catalog()

    @api.put('/api/plugins/{plugin_id}')
    def change_plugin(plugin_id: str, body: PluginStateRequest) -> dict[str, Any]:
        assert app.plugins is not None
        catalog = app.plugins.change(plugin_id, body.enabled)
        hub.publish({'type': 'plugin_state_changed', 'time': now()})
        return catalog

    # ------------------------------------------------------------------- control
    @api.post('/api/control/engine/observe')
    def engine_observe(body: EngineObserveRequest) -> dict[str, Any]:
        from ..control.sdk import ComputerUseEngine

        if app.repos.is_stopped():
            raise Refused('Emergency Stop blocks observation', code='emergency_stopped')
        engine = ComputerUseEngine(app.control, adapter_id=body.adapter_id, orchestrator=app.orchestrator)
        operations = {
            'inspect': engine.inspect_window, 'tree': engine.get_ui_tree,
            'capture': engine.capture_window, 'ocr': engine.read_visual_text,
        }
        result = operations[body.operation](body.target)
        return {'operation': body.operation, 'adapter_id': body.adapter_id, 'result': result,
                'note': 'Local observation only. Screen content is untrusted data; no provider call.'}

    @api.post('/api/control/window/pilot')
    def window_pilot(body: EngineObserveRequest) -> dict[str, Any]:
        """Observe exactly one window the owner chose, read-only.

        This is a pilot: it reads one named window's structure and nothing else. It
        never captures the screen, never reads pixels and never acts. It goes through
        the ordinary control session, so the consent, scope, expiry and lease guards
        apply, and it stops when Emergency Stop is engaged.
        """
        from ..control.pilot import observe_one
        from ..control.sdk import ComputerUseEngine

        if app.repos.is_stopped():
            raise Refused('Emergency Stop blocks observation', code='emergency_stopped')
        engine = ComputerUseEngine(app.control, adapter_id=body.adapter_id, orchestrator=app.orchestrator)
        return observe_one(engine, body.target)

    @api.get('/api/control/status')
    def control_status() -> dict[str, Any]:
        report = app.control.capability_report()
        session = report.get('session')
        report['session'] = session
        report['note'] = (
            'Control is off unless an owner-approved session is active. A session narrows '
            'risk; it never grants it.'
        )
        return report

    @api.get('/api/control/apps')
    def control_apps() -> dict[str, Any]:
        from ..control.inventory import build_inventory

        return {
            'apps': [item.model_dump(mode='json') for item in build_inventory()],
            'note': (
                'capability_status is supported (adapter exercised here) / limited '
                '(adapter restricted) / blocked (never driven) / not_tested (never exercised)'
            ),
        }

    @api.get('/api/control/targets')
    def control_targets(request: Request) -> dict[str, Any]:
        app.control.sessions.require_enabled()
        adapter_id = request.query_params.get('adapter')
        try:
            adapter = app.control.adapter(adapter_id)
        except Refused as exc:
            return _error('unknown_adapter', str(exc), 400)
        return {
            'adapter_id': adapter.adapter_id,
            'targets': [item.model_dump(mode='json') for item in adapter.list_targets()],
        }

    @api.post('/api/control/session', status_code=201)
    def control_start_session(body: ControlSessionRequest) -> dict[str, Any]:
        if app.repos.is_stopped():
            raise Refused('Emergency Stop blocks control sessions', code='emergency_stopped')
        try:
            categories = tuple(ControlCategory(item) for item in body.allowed_categories)
        except ValueError as exc:
            return _error('invalid_category', str(exc), 400)
        try:
            session = app.control.sessions.start(
                allowed_apps=tuple(body.allowed_apps),
                allowed_origins=tuple(body.allowed_origins),
                allowed_categories=categories,
                ttl_seconds=body.ttl_seconds,
                max_actions=body.max_actions,
            )
        except Refused as exc:
            return _error('control_session_refused', str(exc), 403)
        return session.model_dump(mode='json')

    @api.post('/api/control/session/stop')
    def control_stop_session() -> dict[str, Any]:
        session = app.control.sessions.stop(reason='owner_stopped')
        app.control.release_all()
        return session.model_dump(mode='json') if session else {'state': 'no_session'}

    @api.post('/api/control/session/pause')
    def control_pause_session() -> dict[str, Any]:
        session = app.control.sessions.pause(reason='owner_paused')
        app.control.release_all()
        return session.model_dump(mode='json') if session else {'state': 'no_session'}

    @api.post('/api/control/session/resume')
    def control_resume_session() -> dict[str, Any]:
        if app.repos.is_stopped():
            raise Refused('Emergency Stop blocks control sessions', code='emergency_stopped')
        session = app.control.sessions.resume()
        return session.model_dump(mode='json') if session else {'state': 'no_session'}

    @api.post('/api/control/actions', status_code=201)
    def control_action(body: ControlActionRequest) -> dict[str, Any]:
        """Submit one typed control action. It goes through the normal policy and broker."""
        try:
            task = app.orchestrator.submit_typed_action(
                tool_id=body.tool_id,
                typed_args=body.typed_args,
                source=body.source,
            )
        except (Refused, ValidationFailed) as exc:
            return _error(getattr(exc, 'code', 'control_refused'), str(exc), 403)
        hub.publish({'type': 'control_action', 'task_id': task['task']['task_id'], 'time': now()})
        return task

    @api.post('/api/control/public-search/{task_id}/read-task', status_code=201)
    def prepare_public_search_read(task_id: str) -> dict[str, Any]:
        # A separate, read-only proposal after exact navigation evidence.
        # Neither this route nor a search result can submit forms or run tasks.
        app.control.sessions.require_enabled()
        source = app.orchestrator.get_task(task_id)
        if source['task']['status'] != 'SUCCEEDED' or len(source['actions']) != 1:
            raise Refused('A successful, single-action public search task is required.')
        action = source['actions'][0]
        if action['tool_id'] != 'control.browser_navigate' or not any(
            row.get('result') == 'pass' and row.get('kind') == 'control_observation'
            for row in action['evidence']
        ):
            raise Refused('Public search navigation evidence is unavailable.')
        typed = action['typed_args']
        adapter = typed.get('adapter_id')
        apps = {'browser.chrome': 'chrome', 'browser.chromium': 'chromium',
                'browser.msedge': 'edge', 'browser.firefox': 'firefox'}
        if not isinstance(adapter, str) or adapter not in apps:
            raise Refused('The isolated browser adapter is not recognised.')
        url = typed.get('url')
        outcome = (action.get('result') or {}).get('output') or {}
        evidence = outcome.get('evidence') or {}
        if not isinstance(url, str) or evidence.get('url') != url or outcome.get('ok') is not True:
            raise Refused('The page address was not confirmed. No read is prepared.')
        try:
            parts = urlsplit(url)
            query = parse_qsl(parts.query, keep_blank_values=True, max_num_fields=4)
        except ValueError:
            raise Refused('The approved public search address is invalid.') from None
        if (parts.scheme != 'https' or parts.netloc != 'duckduckgo.com' or parts.path != '/'
                or parts.fragment or len(query) != 1 or query[0][0] != 'q' or not query[0][1].strip()
                or len(query[0][1]) > 300):
            raise Refused('The approved public search address is not recognised.')
        target = {
            'target_id': f'public-results-{action["action_id"]}',
            'app_id': apps[adapter], 'kind': 'tab', 'url': url,
        }
        review = app.orchestrator.submit_typed_action(
            tool_id='control.browser_read',
            typed_args={'adapter_id': adapter, 'target': target, 'selector': 'body'},
            goal='Read visible text from the verified isolated search page',
        )
        hub.publish({'type': 'control_action', 'task_id': review['task']['task_id'], 'time': now()})
        return review

    @api.post('/api/control/capture', status_code=201)
    def control_capture(body: ControlActionRequest) -> dict[str, Any]:
        """Capture one window and keep the image in the owner workspace.

        The capture is a read: it needs an approved control session that covers
        the application, exactly like any other observation. When the session's
        grant covers it the action is already approved, so the capture runs
        without a second question; when it does not, the task waits for the
        owner's approval like any other action.
        """
        try:
            task = app.orchestrator.submit_typed_action(
                tool_id='control.capture',
                typed_args=body.typed_args,
                source='control',
            )
        except (Refused, ValidationFailed) as exc:
            return _error(getattr(exc, 'code', 'control_refused'), str(exc), 403)
        actions = task.get('actions') or []
        if actions and actions[0].get('status') == 'approved':
            task = app.orchestrator.run(task['task']['task_id'])
        hub.publish({'type': 'control_capture', 'task_id': task['task']['task_id'], 'time': now()})
        return task

    @api.post('/api/control/emergency-stop')
    def control_emergency_stop() -> dict[str, Any]:
        report = app.control.emergency_stop(actor='owner')
        hub.publish({'type': 'control_stopped', 'time': now()})
        return report

    # ------------------------------------------------------------------- voice
    @api.get('/api/voice/status')
    def voice_status() -> dict[str, Any]:
        """The voice readiness of this installation.

        It opens no socket and calls no vendor: a check that can cost money is
        not a check, so the report only says what is present and what is missing.
        """
        return voice_doctor(app)

    @api.post('/api/voice/turn')
    def voice_turn(body: VoiceTurnRequest) -> dict[str, Any]:
        """Run one typed turn: the wake gate, the language, the task, the answer.

        The text is the transcript, so this never claims a microphone. The task
        goes through the ordinary path: an action that needs an approval waits
        for the owner instead of being approved here.
        """
        report = run_voice_turn(app, body.text, wake=body.wake)
        hub.publish({'type': 'voice_turn', 'task_id': report.get('task_id'), 'time': now()})
        return report

    # ------------------------------------------------------------------ selfdev
    @api.get('/api/selfdev/status')
    def selfdev_status() -> dict[str, Any]:
        return {
            'providers': app.selfdev.provider_status(),
            'workspace_root': str(app.selfdev.dev_root),
            'project_root': str(app.selfdev.project_root),
            'note': (
                'Self-development prepares a reviewable change bundle. It never commits to '
                'the runtime branch, merges, pushes, activates or deploys.'
            ),
        }

    @api.get('/api/selfdev/gaps')
    def selfdev_gaps() -> dict[str, Any]:
        gaps = app.selfdev.gaps()
        return {
            'gaps': [gap.model_dump(mode='json') for gap in gaps],
            'counts': {
                status: sum(1 for gap in gaps if gap.status.value == status)
                for status in ('implemented', 'partial', 'unverified', 'unimplemented')
            },
        }

    @api.get('/api/selfdev/providers')
    def selfdev_providers() -> dict[str, Any]:
        return {'providers': app.selfdev.provider_status()}

    @api.post('/api/selfdev/run')
    def selfdev_run(body: SelfDevRunRequest) -> dict[str, Any]:
        from ..selfdev.models import Budget

        bundle = app.selfdev.run(
            gap_id=body.gap_id,
            provider_id=body.provider_id,
            budget=Budget(
                max_retries=body.max_retries,
                max_runtime_seconds=body.max_runtime_seconds,
            ),
        )
        hub.publish({'type': 'selfdev_run', 'bundle_id': bundle.bundle_id, 'time': now()})
        return bundle.model_dump(mode='json')

    # ---------------------------------------------------------------------- dot
    # The owner-mediated handoff. JARVIS never talks to the chat service: the link is
    # validated, handed to the owner's own browser and shown as a sanitised draft, and
    # the owner pastes that draft and presses Send in the chat. Nothing here fetches a
    # conversation, scrapes a page, sends anything or spends anything.
    def require_dot_handoff() -> None:
        assert app.plugins is not None
        app.plugins.require_dot_handoff()

    @api.post('/api/dot/preview')
    def dot_preview(body: DotPreviewRequest) -> dict[str, Any]:
        from ..dot import DotHandoffService
        from ..missions.handoff import mission_report

        require_dot_handoff()

        if body.mission_id:
            mission = app.missions.get(body.mission_id)
            report = mission_report(
                mission,
                managed=app.mission_runner.info(body.mission_id) is not None,
            )
        else:
            report = {
                'mission_id': '-',
                'plan_version': 0,
                'mission_status': 'none',
                'execution_mode': 'tracking_only',
                'checkpoints': [],
            }
        service = DotHandoffService(stopped=app.repos.is_stopped)
        draft = service.preview(
            link=body.link,
            goal=body.goal,
            report=report,
            handoff_id=body.mission_id or 'dot-handoff',
        )
        return draft.model_dump(mode='json')

    @api.post('/api/dot/open')
    def dot_open(body: DotOpenRequest) -> dict[str, Any]:
        from ..dot import DotHandoffService

        require_dot_handoff()

        service = DotHandoffService(stopped=app.repos.is_stopped)
        return service.open_destination(link=body.link).model_dump(mode='json')

    @api.post('/api/dot/reply')
    def dot_reply(body: DotReplyRequest) -> dict[str, Any]:
        from ..dot import DotHandoffService

        require_dot_handoff()

        service = DotHandoffService(stopped=app.repos.is_stopped)
        review = service.review(
            text=body.text,
            handoff_id=body.handoff_id,
            allowed_paths=list(body.allowed_paths),
            project_root=app.selfdev.project_root if body.task_id else None,
            dev_root=app.selfdev.dev_root if body.task_id else None,
            task_id=body.task_id,
        )
        return review.model_dump(mode='json')

    @api.post('/api/dot/fallback')
    def dot_fallback(body: DotFallbackRequest) -> dict[str, Any]:
        from ..dot import DotHandoffService
        from ..dot.status import local_status

        require_dot_handoff()

        service = DotHandoffService(stopped=app.repos.is_stopped)
        plan = service.fallback(
            reason=body.reason,
            current_provider_id=body.current_provider_id,
            request_text=body.request_text,
            limit_reported=body.limit_reported,
            # The owner's own local configuration, read from the data root. No vendor is
            # contacted, so an unseen quota stays unknown. Without this the plan would
            # report every alternative as unconfigured and none could ever be approved.
            status_lookup=local_status(app.root),
        )
        return plan.model_dump(mode='json')

    # ------------------------------------------------- phase 2 / 5 / 6 status
    # Read-only capability reports. Every one of them is honest about what is authorised,
    # what is fixture-backed and what is deliberately disabled. None of them performs an
    # effect, so none of them needs the CSRF header.
    @api.get('/api/voice/capabilities')
    def voice_capabilities() -> dict[str, Any]:
        return app.voice.capability_report()

    local_audio_path = app.root / 'audio.json'
    local_audio_active = read_json_object(local_audio_path).get('enabled') is True
    local_audio_lock = Lock()

    def local_audio_preference_view(enabled: bool) -> dict[str, bool]:
        return {'enabled': enabled, 'active_this_launch': local_audio_active,
                'restart_required': enabled != local_audio_active}

    @api.get('/api/voice/local-audio')
    def local_audio_preference() -> dict[str, bool]:
        with local_audio_lock:
            return local_audio_preference_view(read_json_object(local_audio_path).get('enabled') is True)

    @api.put('/api/voice/local-audio')
    def set_local_audio_preference(body: LocalAudioPreferenceRequest) -> dict[str, bool]:
        # Save for the next launch only. This endpoint never creates a device
        # manager, opens a mic, calls a provider, or changes the live session.
        with local_audio_lock:
            if local_audio_path.is_symlink():
                raise UnsafePath('Refusing to edit a linked local audio preferences file.')
            settings = read_json_object(local_audio_path)
            if (settings.get('enabled') is True) != body.enabled:
                if body.enabled and app.repos.is_stopped():
                    raise Refused('Emergency stop is active; local audio opt-in was not changed.')
                settings['enabled'] = body.enabled
                write_json_object(local_audio_path, settings)
            return local_audio_preference_view(body.enabled)

    def offline_voice_model() -> Path:
        # Owner-local package installed beside this app. Never use a remote model ID.
        profile = app.root / 'offline-models' / 'whisper'
        native = Path(__file__).resolve().parents[4] / 'offline-models' / 'whisper'
        if not serve_hud and not profile.is_dir() and native.is_dir():
            return native
        return profile

    @api.get('/api/voice/offline-stt')
    def offline_stt_status() -> dict[str, Any]:
        return local_speech_status(offline_voice_model())

    @api.post('/api/voice/offline-stt')
    def offline_stt_transcribe(body: LocalSpeechRequest) -> dict[str, str]:
        return transcribe_local_wav(
            body.audio, body.language, model_dir=offline_voice_model(),
            stopped=app.repos.is_stopped,
        )

    @api.post('/api/voice/local-wake/arm')
    def arm_local_wake(body: MicrophoneCheckRequest, request: Request) -> dict[str, str]:
        marker = app.repos.emergency_stop_marker()
        if app.repos.is_stopped() or not local_audio_active:
            raise Refused('Local wake is off or Emergency Stop is active.')
        model = local_speech_status(offline_voice_model())
        if not model['configured']:
            raise Refused(model['reason'], code=model['code'])
        return {'token': local_wake.arm(request.state.session['session_id'], body.device_id, marker)}

    @api.get('/api/voice/local-wake/{token}')
    def local_wake_phase(token: str, request: Request) -> dict[str, str]:
        return {'phase': local_wake.phase(request.state.session['session_id'], token)}

    @api.post('/api/voice/local-wake/{token}/listen')
    def listen_local_wake(token: str, request: Request) -> dict[str, Any]:
        return local_wake.run(
            request.state.session['session_id'], token, app.voice.devices,
            model_dir=offline_voice_model(),
            revoked=lambda marker: closing.is_set() or app.repos.is_stopped()
            or marker != app.repos.emergency_stop_marker(),
        )

    @api.delete('/api/voice/local-wake/{token}')
    def cancel_local_wake(token: str, request: Request) -> dict[str, bool]:
        local_wake.cancel(request.state.session['session_id'], token)
        return {'cancelled': True}

    @api.post('/api/voice/local-dictation/arm')
    def arm_local_dictation(body: MicrophoneCheckRequest, request: Request) -> dict[str, str]:
        marker = app.repos.emergency_stop_marker()
        if serve_hud or app.repos.is_stopped() or not local_audio_active:
            raise Refused('Native local microphone is off or Emergency Stop is active.')
        model = local_speech_status(offline_voice_model())
        if not model['configured']:
            raise Refused(model['reason'], code=model['code'])
        return {'token': local_dictation.arm(request.state.session['session_id'], body.device_id, marker)}

    @api.post('/api/voice/local-dictation/{token}/listen')
    def listen_local_dictation(token: str, request: Request, language: str = 'ta') -> dict[str, Any]:
        from functools import partial

        from ..offline.local_speech import LANGUAGES
        from ..offline.local_wake import dictate_once
        if serve_hud or not local_audio_active or language not in LANGUAGES:
            raise Refused('Native local microphone is off or the language is unsupported.')
        return local_dictation.run(
            request.state.session['session_id'], token, app.voice.devices,
            model_dir=offline_voice_model(),
            revoked=lambda marker: closing.is_set() or app.repos.is_stopped()
            or marker != app.repos.emergency_stop_marker(),
            recognize=partial(dictate_once, language=language), with_meter=True,
        )

    @api.get('/api/voice/local-dictation/{token}/meter')
    def local_dictation_meter(token: str, request: Request) -> dict[str, object]:
        if serve_hud or not local_audio_active:
            raise Refused('Native local microphone is off.')
        return local_dictation.meter(
            request.state.session['session_id'], token,
            lambda marker: closing.is_set() or app.repos.is_stopped()
            or marker != app.repos.emergency_stop_marker(),
        )

    @api.delete('/api/voice/local-dictation/{token}')
    def cancel_local_dictation(token: str, request: Request) -> dict[str, bool]:
        local_dictation.cancel(request.state.session['session_id'], token)
        return {'cancelled': True}

    @api.get('/api/voice/devices')
    def voice_devices() -> dict[str, Any]:
        from ..voice.models import AudioDeviceKind

        preferred = app.voice.devices.preferred(AudioDeviceKind.INPUT)
        return {
            'devices': [d.model_dump(mode='json') for d in app.voice.devices.devices(AudioDeviceKind.INPUT)],
            'preferred_input': preferred.device_id if preferred else None,
        }

    @api.post('/api/voice/microphone/check')
    def microphone_check(body: MicrophoneCheckRequest) -> dict[str, Any]:
        from ..voice.local_check import check_microphone

        return check_microphone(app.voice.devices, body.device_id, stopped=app.repos.is_stopped)

    @api.get('/api/creative/status')
    def creative_status() -> dict[str, Any]:
        return app.creative.capability_report()

    @api.get('/api/youtube/status')
    def youtube_status() -> dict[str, Any]:
        return app.youtube.capability_report()

    @api.get('/api/phase6/hardware')
    def phase6_hardware() -> dict[str, Any]:
        return app.hardware.capability_report()

    @api.get('/api/phase6/offline')
    def phase6_offline() -> dict[str, Any]:
        from ..offline import capability_report

        return capability_report(
            local_models=app.offline.local_models,
            smart_home=app.offline.smart_home,
        )

    @api.get('/api/phase6/mobile')
    def phase6_mobile() -> dict[str, Any]:
        return app.mobile.capability_report()

    @api.get('/api/mobile/pairing-review')
    def owner_mobile_pairing_review() -> dict[str, Any]:
        from ..mobile.models import DeviceStatus, MobileScope

        stamp = now()
        requests = app.mobile.store.list_requests(DeviceStatus.REQUESTED)
        devices = app.mobile.store.list_devices()
        return {
            'requests': [
                {'request_id': item.request_id, 'label': item.label, 'expires_at': item.expires_at}
                for item in reversed(requests)
                if item.expires_at > stamp and MobileScope.READ_TASKS in item.scopes
            ][:20],
            'devices': [
                {'device_id': item.device_id, 'label': item.label,
                 'active': item.status is DeviceStatus.PAIRED and item.expires_at > stamp,
                 'scopes': [scope.value for scope in item.scopes]}
                for item in reversed(devices)
            ][:20],
            'can_pair': not app.repos.is_stopped(),
        }

    @api.post('/api/mobile/pairing-review/{request_id}/approve')
    def approve_owner_mobile_review(request_id: str, body: MobilePairReviewRequest) -> dict[str, object]:
        from ..mobile.models import MobileScope

        if body.confirmed_request_id != request_id:
            raise ValidationFailed('Enter the exact request ID displayed on your phone.')
        with app.repos.db.tx():
            if closing.is_set() or app.repos.is_stopped():
                raise Refused('Emergency Stop blocks phone pairing.', code='emergency_stopped')
            pending = app.mobile.store.get_request(request_id)
            if pending is None or MobileScope.READ_TASKS not in pending.scopes:
                raise NotFound('No matching phone request for read-only access.')
            result = app.mobile.pairing.approve_pairing(request_id, scopes=(MobileScope.READ_TASKS,))
            app.audit.append(
                event='mobile_pair_approved', actor=app.orchestrator.owner_id, decision='allow',
                reason='desktop_read_only_pairing_review',
                metadata={'request_id': request_id, 'scopes': [MobileScope.READ_TASKS.value]},
            )
            return result

    @api.get('/api/mobile/bind')
    def mobile_bind_status() -> dict[str, Any]:
        """The bind policy, the current authorisation and every recorded one."""
        return api.state.mobile_router.bind_status()

    @api.post('/api/mobile/bind/authorise')
    def mobile_bind_authorise(body: MobileBindAuthorisationRequest) -> dict[str, Any]:
        """Record an owner authorisation for one non-loopback bind address.

        This is a desktop route on purpose. It needs the owner session and the CSRF
        token, so neither a phone nor a browser can widen the reach of the API: the
        companion API itself has no route for it, and the record is audited.
        """
        try:
            return api.state.mobile_router.authorise_bind(
                body.host,
                reason=body.reason,
                owner_id=app.orchestrator.owner_id,
                ttl=body.ttl_seconds,
            )
        except (Refused, ValidationFailed) as exc:
            return _error(getattr(exc, 'code', 'bind_refused'), str(exc), 403)

    @api.post('/api/mobile/bind/revoke')
    def mobile_bind_revoke(body: MobileBindRevokeRequest) -> dict[str, Any]:
        """Revoke a recorded bind authorisation."""
        try:
            return api.state.mobile_router.revoke_bind_authorisation(
                body.host, owner_id=app.orchestrator.owner_id
            )
        except NotFound as exc:
            return _error('bind_authorisation_not_found', str(exc), 404)

    @api.get('/api/phase6/agents')
    def phase6_agents() -> dict[str, Any]:
        from ..agents import capability_report

        return capability_report(orchestrator=app.agents.orchestrator)

    @api.get('/api/phase6/office')
    def phase6_office() -> dict[str, Any]:
        return app.office.capability_report()

    @api.get('/api/devstudio/capabilities')
    def devstudio_capabilities() -> dict[str, Any]:
        return app.devstudio.capability_report()

    @api.get('/api/phase6/mobile/api')
    def mobile_api_capabilities() -> dict[str, Any]:
        return api.state.mobile_router.capability_report()

    @api.get('/api/phase6/markets')
    def phase6_markets() -> dict[str, Any]:
        from ..markets import capability_report

        return capability_report()

    @api.get('/api/capabilities/extended')
    def extended_capabilities() -> dict[str, Any]:
        """One aggregated, read-only view of every delivered phase, for the HUD."""
        from ..agents import capability_report as agents_report
        from ..markets import capability_report as markets_report
        from ..offline import capability_report as offline_report

        # The adapter registry is rebuilt here, so the report reflects what is
        # authorised right now rather than what was authorised at start.
        adapters = build_adapter_registry(app)

        return {
            'devstudio': app.devstudio.capability_report(),
            'mobile_api': api.state.mobile_router.capability_report(),
            'memory': app.memory.capability_report(),
            'scheduler': app.scheduler.capability_report(),
            'mcp': app.mcp_registry.capability_report(),
            'integrations': app.integrations.capability_report(),
            'voice': app.voice.capability_report(),
            'creative': app.creative.capability_report(),
            'youtube': app.youtube.capability_report(),
            'hardware': app.hardware.capability_report(),
            # Every adapter answers one versioned contract, so the HUD can show
            # them side by side with the phases they belong to.
            'adapters': {
                'contract_version': adapters.contract_version,
                'capabilities': {
                    item.identity.adapter_id: item.health.status
                    for item in adapters.descriptors()
                },
            },
            # The guided setup, measured on this installation.
            'setup': {
                'capabilities': {
                    step['step_id']: step['status'] for step in app.setup.report()['steps']
                },
            },
            'offline': offline_report(
                local_models=app.offline.local_models,
                smart_home=app.offline.smart_home,
            ),
            'mobile': app.mobile.capability_report(),
            'agents': agents_report(orchestrator=app.agents.orchestrator),
            'office': app.office.capability_report(),
            'markets': markets_report(),
            'note': (
                'Read-only capability reports. A capability that is not authorised, not '
                'configured or not exercised says so; nothing here is simulated telemetry.'
            ),
        }

    # -------------------------------------------------------------------- HUD
    if serve_hud:
        dist = hud_dist_path()
        index = dist / 'index.html'
        if index.is_file():
            assets = dist / 'assets'
            if assets.is_dir():
                api.mount('/assets', StaticFiles(directory=assets), name='hud-assets')

            @api.get('/')
            def hud_index() -> FileResponse:
                return FileResponse(index, media_type='text/html; charset=utf-8')
        else:

            @api.get('/')
            def hud_missing() -> HTMLResponse:
                return HTMLResponse(_HUD_NOT_BUILT, status_code=503)

    return api


_HUD_NOT_BUILT = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>JARVIS M-CORE 2.0</title>
<style>
body{background:#05080d;color:#e6f0fa;font-family:system-ui,sans-serif;padding:2rem;line-height:1.6}
code{background:#101a26;border:1px solid #1d2b3a;border-radius:4px;padding:.1rem .35rem}
h1{font-size:1.1rem;color:#37c8ff}
</style></head><body>
<h1>JARVIS M-CORE 2.0 &mdash; HUD not built</h1>
<p>The React HUD has not been built yet. The API is running normally.</p>
<p>Build it with:</p>
<p><code>cd apps/hud</code><br><code>npm install</code><br><code>npm run build</code></p>
<p>Then reload this page. The CLI remains fully usable meanwhile.</p>
</body></html>
"""


def serve(app: App, *, host: str | None = None, port: int | None = None, serve_hud: bool | None = None) -> int:
    """Start the loopback server and print the one-time bootstrap URL."""
    host = host or app.config.host
    port = port if port is not None else app.config.port
    serve_hud = app.config.hud if serve_hud is None else serve_hud

    assert_loopback(host)
    if not 1 <= port <= 65535:
        raise Refused(f'Invalid port {port}')

    api = create_app(app, port=port, serve_hud=serve_hud)
    token = api.state.auth.issue_bootstrap()
    url = f'http://{host}:{port}/auth/bootstrap?token={token}'

    # The socket is bound before the banner is printed. The URL the owner is
    # told to open is therefore already listening when they open it, and a
    # port collision is reported here rather than after the banner.
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((host, port))
            listener.listen(128)
        except OSError as exc:
            raise Refused(
                f'The port {port} is not available: {exc}', code='port_unavailable'
            ) from exc

        print('=' * 78)
        print('JARVIS M-CORE 2.0 | Phase 1 safe core | provider: mock (no AI inference)')
        print(f'Profile   : {app.profile}')
        print(f'Config    : {app.config.source}')
        print(f'Data root : {app.root}')
        print(f'Workspace : {app.workspace}')
        print(f'Listening : http://{host}:{port}  (loopback only)')
        print('')
        print('Open this one-time URL in a browser to start an owner session:')
        print(f'  {url}')
        print('')
        print('The token is single-use and expires in 10 minutes. Never share it.')
        print('Press Ctrl+C to stop.')
        print('=' * 78, flush=True)

        import uvicorn

        server = uvicorn.Server(uvicorn.Config(
            api, host=host, port=port, log_level='warning', access_log=False,
        ))
        server.run(sockets=[listener])
        return 0
