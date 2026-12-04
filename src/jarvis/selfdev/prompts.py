"""Provider-specific prompt generation.

The prompt carries the minimum approved context: the requirement, the files that may be
touched, and the test command that must pass. It never carries the owner's credentials,
private runtime data, or the old JARVIS project.
"""

from __future__ import annotations

from pathlib import Path

from ..core.hashing import digest
from .gaps import Gap
from .models import Budget, PromptBundle

MAX_CONTEXT_FILE_BYTES = 24_000

#: Total prompt ceiling. A prompt is sent to an external provider, so it must stay small
#: and must never carry approval, policy, audit, credential or configuration source.
MAX_TOTAL_PROMPT_BYTES = 16_000

#: The only directory a generated module may be placed in when no better location is known.
DEFAULT_ALLOWED_PATH = 'src/jarvis/selfdev/generated/'

SYSTEM_PROMPTS: dict[str, str] = {
    'default': (
        'You are a careful software engineer working inside an isolated, disposable '
        'worktree. Produce a minimal, reviewable patch for the stated requirement. '
        'Follow the repository conventions. Do not request or assume credentials. '
        'Do not modify approval, policy, audit, sandbox, emergency-stop or configuration '
        'code. Do not attempt to merge, deploy or activate your own work. '
        'Return only a unified diff.'
    ),
    'mock': (
        'You are a deterministic test provider. Return a minimal unified diff that adds '
        'one small module and one test for the stated requirement.'
    ),
}

#: Paths a generated patch may never touch, whatever the provider asks for.
FORBIDDEN_TARGET_PATTERNS = (
    'src/jarvis/policy/',
    'src/jarvis/approvals/',
    'src/jarvis/audit/',
    'src/jarvis/selfdev/sandbox',
    'src/jarvis/config.py',
    'src/jarvis/api/auth.py',
    '.env',
    'auth',
    'credential',
    'keyring',
    'jarvis-ai',
)


def allowed_paths(gap: Gap, project_root: Path) -> list[str]:
    """The paths a patch for this gap may touch. Deliberately narrow."""
    suggested = [item for item in gap.suggested_paths if item.startswith('src/')]
    if not suggested:
        suggested = ['src/jarvis/']
    keep: list[str] = []
    for path in suggested:
        lowered = path.lower()
        if any(pattern in lowered for pattern in FORBIDDEN_TARGET_PATTERNS):
            continue
        keep.append(path)
    return keep or [DEFAULT_ALLOWED_PATH]


def _is_forbidden_context(relative: str) -> bool:
    lowered = relative.lower()
    return any(pattern in lowered for pattern in FORBIDDEN_TARGET_PATTERNS)


def build_prompt(
    gap: Gap,
    *,
    provider_id: str = 'mock',
    project_root: Path | None = None,
    budget: Budget | None = None,
    test_command: str = 'python -m pytest -q',
) -> PromptBundle:
    """Build the prompt for one gap, with bounded and redacted context."""
    project_root = Path(project_root) if project_root else Path.cwd()
    budget = budget or Budget()
    paths = allowed_paths(gap, project_root)

    context_files: list[str] = []
    excerpts: list[str] = []
    total = 0
    for relative in paths:
        candidate = project_root / relative
        if candidate.is_dir():
            candidates = sorted(candidate.rglob('*.py'))
        else:
            candidates = [candidate] if candidate.is_file() else []
        for child in candidates[:20]:
            child_relative = child.relative_to(project_root).as_posix()
            # Never carry approval, policy, audit, sandbox, credential or configuration
            # source to a provider, even when it sits inside an allowed directory.
            if _is_forbidden_context(child_relative):
                continue
            context_files.append(child_relative)
            try:
                text = child.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            if len(text) > MAX_CONTEXT_FILE_BYTES:
                text = text[:MAX_CONTEXT_FILE_BYTES] + '\n# ... truncated ...\n'
            excerpt = f'--- {child_relative} ---\n{text}'
            if total + len(excerpt) > MAX_TOTAL_PROMPT_BYTES:
                break
            total += len(excerpt)
            excerpts.append(excerpt)
        if total >= MAX_TOTAL_PROMPT_BYTES:
            break

    user_parts = [
        f'Requirement: {gap.requirement_id} - {gap.title}',
        f'Acceptance: {gap.acceptance or "the repository test suite must pass"}',
        f'Allowed paths to change: {", ".join(paths)}',
        f'Test command that must pass: {test_command}',
        '',
        'Current context:',
        *excerpts,
        '',
        'Return a single unified diff. If the requirement needs a credential, a payment, '
        'a merge or a change to the approval or policy code, return no diff and explain why.',
    ]

    bundle = PromptBundle(
        provider_id=provider_id,
        gap_id=gap.gap_id,
        system=SYSTEM_PROMPTS.get(provider_id, SYSTEM_PROMPTS['default']),
        user='\n'.join(user_parts),
        context_files=context_files[:12],
        test_command=test_command,
        allowed_paths=paths,
        budget=budget,
    )
    bundle = bundle.model_copy(update={'digest': digest({'system': bundle.system, 'user': bundle.user})})
    return bundle
