"""Application wiring.

One object owns the data root, the database, the pinned tool registry and every service.
Opening an ``App`` is the only way to reach the orchestrator, so there is exactly one
place where the permitted workspace root, the config and the profile are decided.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .agents import build_agent_stack
from .agents.action_runner import build_action_runner
from .approvals.service import ApprovalService
from .audit.log import AuditLog
from .config import PROFILE_MODES, Config
from .control.runtime import ControlRuntime, build_default_runtime
from .core.audio_config import audio_devices
from .core.credential_file import FileCredentialStore
from .core.errors import Refused
from .core.paths import checked_directory, default_root
from .creative import build_creative_studio
from .devstudio import DeveloperStudio
from .diagnostics.system_stats import collect
from .hardware import build_hardware_manager
from .integrations.transports import build_integration_registry
from .markets import build_paper_trading
from .mcp import McpToolGateway
from .mcp.owner import SERVER_LIST_FILE, McpOwnerService, McpServerStore
from .memory import build_memory_service
from .missions import MissionTracker
from .mobile import build_mobile_companion
from .office import build_office_assistant
from .offline import build_offline_stack
from .plugins import BuiltInPlugins
from .policy.engine import PolicyEngine
from .policy.registry import ToolRegistry
from .providers.local_workflows import LOCAL_WORKFLOWS, LocalWorkflowProvider
from .providers.mock import MockProvider
from .providers.router import ProviderRouter
from .scheduler import build_scheduler
from .scheduler.quiet_hours import QuietHoursStore
from .selfdev.pipeline import SelfDevPipeline
from .setup import SetupGuide
from .storage.db import Database
from .storage.migrations import apply as apply_migrations
from .storage.repositories import Repositories
from .tasks.orchestrator import Orchestrator
from .tools.broker import ToolBroker
from .tools.builtin import build_registry
from .voice import VoiceService
from .voice.models import CostPolicy
from .voice.settings import ProviderSettingsService
from .voice.transports.gemini_live import GeminiLiveConfig, GeminiLiveTransport
from .voice.transports.openai_realtime import OpenAIRealtimeConfig, OpenAIRealtimeTransport
from .youtube import build_youtube_studio

SUPPORTED_PROVIDERS = (LOCAL_WORKFLOWS, 'mock', 'ollama-local')

#: The repository root, used by the self-development engine to read the blueprint, the
#: roadmap and the traceability map. Overridable so a packaged install can point at a
#: checkout elsewhere.
def source_root() -> Path:
    override = os.environ.get('JARVIS_PROJECT_ROOT')
    if override:
        return Path(override).resolve()
    # src/jarvis/app.py -> src/jarvis -> src -> <repository root>
    return Path(__file__).resolve().parents[2]


@dataclass
class App:
    root: Path
    workspace: Path
    db: Database
    repos: Repositories
    audit: AuditLog
    registry: ToolRegistry
    policy: PolicyEngine
    approvals: ApprovalService
    broker: ToolBroker
    router: ProviderRouter
    orchestrator: Orchestrator
    config: Config
    profile: str
    control: ControlRuntime
    selfdev: SelfDevPipeline
    #: Phase 2 voice stack. No credential and no transport are injected, so every remote
    #: provider reports ``not_authorised`` and no audio device is claimed.
    voice: VoiceService
    #: The owner's provider switches, spending caps and credential presence.
    provider_settings: Any
    #: Phase 5 creative and YouTube studios. Fixture-backed; no live provider, no upload.
    creative: Any
    youtube: Any
    #: Phase 6 hardware, offline, mobile, multi-agent, office and paper-trading services.
    hardware: Any
    offline: Any
    mobile: Any
    agents: Any
    office: Any
    markets: Any
    #: Phase 4 memory, scheduler, trusted MCP host and external integrations. Every
    #: external integration is disabled until its permissions are configured.
    memory: Any
    scheduler: Any
    #: Mission tracking: the goal above the task, with its checkpoints.
    missions: Any
    #: Developer Studio (DEV-01). No provider and no reviewer are authorised, so it can only
    #: prepare and refuse.
    devstudio: Any
    mcp_registry: Any
    #: Built immediately after construction, because it needs the registry.
    mcp_gateway: Any = None
    integrations: Any = None
    #: The guided setup, computed from the live state of this installation.
    setup: Any = None
    mission_runner: Any = None
    #: The live voice transports, so the readiness report can read their real state
    #: instead of guessing it from the wiring.
    voice_transports: Any = None
    plugins: BuiltInPlugins | None = None

    @classmethod
    def open(
        cls,
        root: Path | str | None = None,
        *,
        provider: str = 'mock',
        local_model: str | None = None,
        owner_id: str = 'local-owner',
        config: Config | None = None,
        profile: str | None = None,
    ) -> App:
        cfg = config if config is not None else Config.load()
        cfg.validate()
        # Editing config must not be able to switch on a capability that does not exist.
        cfg.assert_no_pending_feature_enabled()

        if profile is not None:
            if profile not in PROFILE_MODES:
                raise Refused(f'profile must be one of {", ".join(PROFILE_MODES)}; got {profile!r}')
            cfg = replace(cfg, profile_mode=profile)

        if provider not in SUPPORTED_PROVIDERS:
            raise Refused(
                f'Provider {provider!r} is not available in Phase 1. '
                f'Registered: {", ".join(SUPPORTED_PROVIDERS)}. Cloud planning is unavailable.'
            )

        if provider == 'ollama-local' and (
            not isinstance(local_model, str) or not local_model.strip() or len(local_model) > 128
            or any(ord(char) < 32 for char in local_model)
        ):
            raise Refused('ollama-local requires an explicitly selected valid --local-model')
        if local_model is not None and provider != 'ollama-local':
            raise Refused('--local-model requires --provider ollama-local')
        if local_model is not None:
            local_model = local_model.strip()

        data_root = checked_directory(Path(root) if root else default_root(), create=True)
        workspace = checked_directory(data_root / 'workspace', create=True)

        # "auto" measures the machine and selects conservatively; an explicit mode is a
        # manual override within safe limits.
        resolved_profile = cfg.profile_mode
        if resolved_profile == 'auto':
            resolved_profile = collect(root=data_root)['profile']

        db = Database(data_root / 'state.sqlite3')
        try:
            apply_migrations(db.conn)
        except BaseException:
            db.close()
            raise

        repos = Repositories(db)
        audit = AuditLog(db)
        control = build_default_runtime(storage=data_root / 'control', workspace=workspace)
        registry = build_registry(control)

        def guard_plugin_tool(tool_id: str) -> None:
            if tool_id.startswith('control.'):
                control.sessions.require_enabled()

        policy = PolicyEngine(registry, permitted_root=workspace)
        approvals = ApprovalService(repos, audit)
        broker = ToolBroker(
            repos=repos,
            audit=audit,
            policy=policy,
            approvals=approvals,
            registry=registry,
            workspace=workspace,
            data_root=data_root,
            actor=owner_id,
            grant=lambda: control.sessions.grant(),
            tool_guard=guard_plugin_tool,
        )
        providers = {LOCAL_WORKFLOWS: LocalWorkflowProvider()}
        if provider == 'mock':
            providers['mock'] = MockProvider(registry)
        local_runtime = None
        if provider == 'ollama-local':
            from .offline.ollama import OllamaAdapter
            from .providers.ollama import OllamaProvider

            providers['ollama-local'] = OllamaProvider(registry, model=local_model, stopped=repos.is_stopped)
            local_runtime = OllamaAdapter(enabled=True, approved_models={local_model})
        router = ProviderRouter(providers, selected=provider)
        # Memory is built before the orchestrator so the planner can consult the owner's
        # active, trusted preferences.
        memory = build_memory_service(db, audit=audit, owner_id=owner_id)
        orchestrator = Orchestrator(
            repos=repos,
            audit=audit,
            policy=policy,
            approvals=approvals,
            broker=broker,
            router=router,
            workspace=workspace,
            owner_id=owner_id,
            limits=cfg.build_limits(),
            profile=resolved_profile,
            grant=lambda: control.sessions.grant(),
            tool_guard=guard_plugin_tool,
            memory=memory,
        )
        plugins = BuiltInPlugins(data_root / 'plugins.json', control, orchestrator)
        # The voice stack and the owner's provider settings share one credential
        # store and one cost guard, so what the HUD shows is what the guard uses.
        credentials = FileCredentialStore(data_root / 'credentials.json')
        # Both live transports are wired, and neither one opens a session on its
        # own: the credential, the owner's switch and the budget are all checked
        # again at dispatch, including direct adapter calls which do not pass
        # through VoiceService.open_session.
        live_transports = {
            'gemini_live': GeminiLiveTransport(
                credentials=credentials, config=GeminiLiveConfig(live_authorised=True),
            ),
            'openai': OpenAIRealtimeTransport(
                credentials=credentials, config=OpenAIRealtimeConfig(live_authorised=True),
            ),
        }

        def open_live(provider_id: str):
            """The dispatcher for one live provider."""

            def opener(spec):
                settings = provider_settings.settings_for(provider_id)
                if not settings.owner_enabled:
                    raise Refused(f'The owner has not enabled {provider_id}')
                if settings.spending_cap <= 0:
                    raise Refused(f'{provider_id} spending cap is zero')
                voice_service.cost_guard.check(
                    provider_id, estimated_cost=settings.spending_cap,
                )
                return live_transports[provider_id].open(spec)

            return opener

        voice_service = VoiceService.create(
            recorder=audit,
            credentials=credentials,
            devices=audio_devices(data_root / 'audio.json'),
            transports={provider_id: open_live(provider_id) for provider_id in live_transports},
        )
        provider_settings = ProviderSettingsService(
            providers=voice_service.providers,
            credentials=voice_service.credentials,
            cost_guard=voice_service.cost_guard,
            # A string, because the voice package may not import pathlib.
            settings_path=str(data_root / 'providers.json'),
        )

        for provider_id in live_transports:
            voice_service.cost_guard.set_policy(CostPolicy(
                provider_id=provider_id,
                max_cost=provider_settings.settings_for(provider_id).spending_cap,
            ))

        instance = cls(
            root=data_root,
            workspace=workspace,
            db=db,
            repos=repos,
            audit=audit,
            registry=registry,
            policy=policy,
            approvals=approvals,
            broker=broker,
            router=router,
            orchestrator=orchestrator,
            config=cfg,
            profile=resolved_profile,
            control=control,
            selfdev=SelfDevPipeline(
                project_root=source_root(),
                dev_root=data_root / 'selfdev',
            ),
            voice=voice_service,
            voice_transports=live_transports,
            plugins=plugins,
            provider_settings=provider_settings,
            creative=build_creative_studio(workspace=data_root / 'creative'),
            youtube=build_youtube_studio(db=db, workspace=data_root / 'youtube'),
            # 'auto' means "measure and choose conservatively", which is the hardware
            # manager's own default; only an explicit mode is an override.
            hardware=build_hardware_manager(
                data_root,
                override=None if cfg.profile_mode == 'auto' else cfg.profile_mode,
            ),
            offline=build_offline_stack(local_models=local_runtime),
            mobile=build_mobile_companion(db, orchestrator=orchestrator, audit=audit, owner_id=owner_id),
            # An agent request becomes a normal typed action, so the policy gateway, the
            # approval service, the broker and the audit log all still apply. A consequential
            # action waits for the owner's exact approval; nothing is bypassed.
            agents=build_agent_stack(
                db,
                owner_id=owner_id,
                executor=build_action_runner(orchestrator, audit=audit),
                registry=registry,
                workspace=workspace,
                stopped=repos.is_stopped,
                stop_marker=repos.emergency_stop_marker,
                audit=audit,
            ),
            office=build_office_assistant(data_root / 'office'),
            markets=build_paper_trading(db),
            memory=memory,
            devstudio=DeveloperStudio(
                project_root=source_root(),
                dev_root=data_root / 'devstudio',
            ),
            scheduler=build_scheduler(db, audit=audit, owner_id=owner_id, quiet_hours=QuietHoursStore(data_root)),
            missions=MissionTracker(db, audit=audit, owner_id=owner_id),
            # The registry is rebuilt from the owner's own file, so a server the
            # owner allowed and enabled is still there after a restart. A server
            # that is on the list but switched off stays switched off.
            mcp_registry=McpOwnerService(
                McpServerStore(data_root / SERVER_LIST_FILE)
            ).registry(),
            # Every external integration stays disabled until the owner configures it and
            # passes an explicit authorisation flag; the registry reports that honestly.
            integrations=build_integration_registry(),
        )
        # The gateway needs the registry, so it is built once both exist.
        instance.mcp_gateway = McpToolGateway(instance.mcp_registry, db=db, audit=audit, owner_id=owner_id)
        # The guided setup reads the live state; it is built last so it sees the
        # finished application.
        from .missions.runner import MissionRunner

        instance.mission_runner = MissionRunner(instance.missions, orchestrator)
        instance.setup = SetupGuide(instance)
        return instance

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> App:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
