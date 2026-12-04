"""Autonomous Self-Development Engine (DEV-SELF-01, Blueprint section 8B).

JARVIS may find a small missing capability, ask an authorised AI provider for code,
apply it in an isolated workspace, run tests, and prepare a reviewable change bundle.

It may **not** modify the running runtime, its own approval mechanism, its execution
policy, its sandbox, the emergency stop, credentials, permissions or its deployment
controls. It never merges, never activates and never deploys.
"""

from __future__ import annotations

from .gaps import Gap, GapStatus, detect_gaps, select_bounded_task
from .models import (
    Budget,
    ChangeBundle,
    PromptBundle,
    ProviderCapability,
    ProviderResponse,
    SandboxResult,
)
from .prompts import build_prompt
from .providers import MockSelfDevProvider, build_providers
from .sandbox import run_in_sandbox
from .workspace import DevWorkspace, create_workspace

__all__ = [
    'Budget',
    'ChangeBundle',
    'DevWorkspace',
    'Gap',
    'GapStatus',
    'MockSelfDevProvider',
    'ProviderCapability',
    'ProviderResponse',
    'PromptBundle',
    'SandboxResult',
    'build_providers',
    'build_prompt',
    'create_workspace',
    'detect_gaps',
    'run_in_sandbox',
    'select_bounded_task',
]
