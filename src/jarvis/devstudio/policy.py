"""The safety policy of the developer studio (DEV-01).

Two rules decide whether a task may run at all:

* the branch policy: the work happens on a new, non-main branch that is not the branch
  the runtime is running from;
* the path policy: policy, approvals, audit, sandbox, credential, emergency-stop and
  deployment code are never touched by a studio task.

Both are checked before anything is written, and both refuse loudly rather than
quietly narrowing the work.
"""

from __future__ import annotations

import re

from ..core.errors import Refused

#: Branch names that may never be used for studio work.
FORBIDDEN_BRANCHES: tuple[str, ...] = ('main', 'master', 'trunk', 'default', 'develop', 'head')

#: The prefix of every branch the studio creates.
BRANCH_PREFIX = 'jarvis/studio/'

#: Paths a studio task may never touch: (fragment, reason).
FORBIDDEN_PATH_FRAGMENTS: tuple[tuple[str, str], ...] = (
    ('src/jarvis/policy/', 'the policy engine'),
    ('src/jarvis/approvals/', 'the approval service'),
    ('src/jarvis/audit/', 'the audit log'),
    ('src/jarvis/selfdev/sandbox', 'the sandbox'),
    ('src/jarvis/selfdev/isolation', 'the isolation backend'),
    ('src/jarvis/selfdev/reviewer', 'the independent reviewer'),
    ('src/jarvis/devstudio/', 'the studio own safety code'),
    ('src/jarvis/tasks/orchestrator.py', 'the emergency stop'),
    ('src/jarvis/control/', 'the emergency stop controls'),
    ('src/jarvis/config.py', 'the owner configuration'),
    ('src/jarvis/api/auth', 'the authentication code'),
    ('config/', 'the owner configuration'),
    ('.env', 'the credential file'),
    ('credential', 'credential handling'),
    ('keyring', 'credential handling'),
    ('.github/', 'the deployment pipeline'),
    ('ci/', 'the deployment pipeline'),
    ('scripts/', 'the deployment scripts'),
    ('deploy', 'deployment code'),
)

#: The test commands the studio may run. They are the same shapes the sandbox
#: allowlists, so the fail-closed executor stays in charge of what actually runs.
ALLOWED_TEST_COMMANDS: tuple[str, ...] = (
    'python -m pytest',
    'python -m ruff',
)

_BRANCH_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,120}')


def forbidden_reason(relative_path: str) -> str:
    """Why a path is forbidden, or an empty string when it is allowed."""
    lowered = str(relative_path).replace('\\', '/').lower()
    for fragment, reason in FORBIDDEN_PATH_FRAGMENTS:
        if fragment.lower() in lowered:
            return reason
    return ''


def assert_paths_allowed(paths: list[str]) -> None:
    """Refuse when any path is forbidden."""
    offenders = [(path, forbidden_reason(path)) for path in paths if forbidden_reason(path)]
    if offenders:
        detail = ', '.join(f'{path} ({reason})' for path, reason in offenders)
        raise Refused(f'the studio may not touch these paths: {detail}')


def assert_branch_allowed(branch: str, *, runtime_branch: str | None = None) -> str:
    """Refuse main, the runtime branch and anything that is not a usable branch name."""
    name = (branch or '').strip()
    if not name:
        raise Refused('the studio needs a branch name')
    lowered = name.lower()
    if lowered in FORBIDDEN_BRANCHES:
        raise Refused(f'the studio may never work on the {name} branch')
    if runtime_branch and lowered == runtime_branch.strip().lower():
        raise Refused(f'the studio may never work on the runtime branch {runtime_branch}')
    if name.startswith('refs/') or name.startswith('/') or '..' in name:
        raise Refused(f'{name!r} is not a usable branch name')
    if not _BRANCH_NAME.fullmatch(name):
        raise Refused(f'{name!r} is not a usable branch name')
    return name


def assert_test_command_allowed(command: str) -> str:
    """Refuse any test command the sandbox would not allow."""
    normalised = ' '.join((command or '').split())
    if not any(
        normalised == prefix or normalised.startswith(prefix + ' ')
        for prefix in ALLOWED_TEST_COMMANDS
    ):
        raise Refused(f'the studio may only run an allowlisted test command: {command!r}')
    return normalised
