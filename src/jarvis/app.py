"""Application wiring.

One object owns the data root, the database, the pinned tool registry and every service.
Opening an ``App`` is the only way to reach the orchestrator, so there is exactly one
place where the permitted workspace root, the config and the profile are decided.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

from .approvals.service import ApprovalService
from .audit.log import AuditLog
from .config import PROFILE_MODES, Config
from .control.runtime import ControlRuntime, build_default_runtime
from .core.errors import Refused
from .core.paths import checked_directory, default_root
from .diagnostics.system_stats import collect
from .policy.engine import PolicyEngine
from .policy.registry import ToolRegistry
from .providers.mock import MockProvider
from .providers.router import ProviderRouter
from .selfdev.pipeline import SelfDevPipeline
from .storage.db import Database
from .storage.migrations import apply as apply_migrations
from .storage.repositories import Repositories
from .tasks.orchestrator import Orchestrator
from .tools.broker import ToolBroker
from .tools.builtin import build_registry

SUPPORTED_PROVIDERS = ('mock',)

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

    @classmethod
    def open(
        cls,
        root: Path | str | None = None,
        *,
        provider: str = 'mock',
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
                f'Registered: {", ".join(SUPPORTED_PROVIDERS)}. No live provider is implemented.'
            )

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
        control = build_default_runtime(storage=data_root / 'control')
        registry = build_registry(control)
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
        )
        router = ProviderRouter({'mock': MockProvider(registry)}, selected=provider)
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
        )
        return cls(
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
        )

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> App:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
