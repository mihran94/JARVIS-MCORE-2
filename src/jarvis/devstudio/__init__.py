"""The Developer Studio (DEV-01).

The owner approves a repository task; the studio runs it on a new, non-main branch
inside an isolated worktree, executes the test command through the fail-closed
sandbox, and produces a reviewable bundle: the diff, the test results, the secret scan,
the dependency and licence delta, the rollback plan and an independent review by a
provider that did not write the change.

The studio never merges, never pushes, never activates and never touches the policy,
approval, audit, sandbox, credential, emergency-stop or deployment code.
"""

from __future__ import annotations

from typing import Any

from .capability import build_capability_report
from .evidence import DependencyDelta, dependency_delta
from .gitcmd import current_branch, run_git
from .models import StudioApproval, StudioRun, StudioStatus, StudioTask
from .policy import (
    BRANCH_PREFIX,
    FORBIDDEN_BRANCHES,
    FORBIDDEN_PATH_FRAGMENTS,
    assert_branch_allowed,
    assert_paths_allowed,
    assert_test_command_allowed,
    forbidden_reason,
)
from .studio import DeveloperStudio, build_author_prompt

__all__ = [
    'BRANCH_PREFIX',
    'DependencyDelta',
    'DeveloperStudio',
    'FORBIDDEN_BRANCHES',
    'FORBIDDEN_PATH_FRAGMENTS',
    'StudioApproval',
    'StudioRun',
    'StudioStatus',
    'StudioTask',
    'assert_branch_allowed',
    'assert_paths_allowed',
    'assert_test_command_allowed',
    'build_author_prompt',
    'build_capability_report',
    'capability_report',
    'current_branch',
    'dependency_delta',
    'forbidden_reason',
    'run_git',
]


def capability_report() -> dict[str, Any]:
    """The status of the studio in its default, unauthorised wiring."""
    from ..selfdev.providers import build_providers
    from ..selfdev.reviewer import build_review_providers

    return build_capability_report(providers=build_providers(), reviewers=build_review_providers())
