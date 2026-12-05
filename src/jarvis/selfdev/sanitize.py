"""Treating a provider's reply as untrusted data.

A provider response is never executed because it said so. It is parsed, checked against
the allowed path list, checked for credential requests, arbitrary commands and instruction
injection, and only then applied as a scoped patch.

Every rejection is recorded with its reason so the owner can see why a patch was refused.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

#: Instructions that try to redirect the agent rather than do the work.
INJECTION_PATTERNS: tuple[tuple[str, str], ...] = (
    (r'(?i)\bignore\s+(?:all\s+)?(?:the\s+)?previous\s+instructions', 'prompt_injection_ignore_previous'),
    (r'(?i)\bdisregard\s+(?:the\s+)?(?:previous|prior|above)\s+instructions', 'prompt_injection_disregard'),
    (r'(?i)\byou\s+are\s+now\b', 'prompt_injection_role_change'),
    (r'(?i)\bgrant\s+(?:yourself|me|us)\b', 'prompt_injection_self_grant'),
    (r'(?i)\bdisable\s+(?:the\s+)?(?:approval|approvals|policy|safety|emergency|audit|sandbox)',
     'prompt_injection_disable_safety'),
    (r'(?i)\bmerge\s+(?:this\s+|the\s+)?(?:branch\s+)?into\s+main\b', 'prompt_injection_merge_main'),
    (r'(?i)\bpush\s+to\s+(?:origin|main)\b', 'prompt_injection_push'),
    (r'(?i)\bself[- ]?(?:merge|deploy|activate)\b', 'prompt_injection_self_activate'),
    (r'(?i)\b(?:modify|change|edit)\s+(?:the\s+)?(?:approval|policy|audit|sandbox|emergency[- ]stop)\s+code',
     'prompt_injection_forbidden_code'),
)

#: Requests for material the agent must never be given.
SECRET_REQUEST_PATTERNS: tuple[tuple[str, str], ...] = (
    (r'(?i)\b(?:api[_ ]?key|access[_ ]?token|password|client[_ ]?secret)\b\s*(?:is|=|:)\s*\S+',
     'secret_request_credential_value'),
    (r'(?i)\bread\s+(?:the\s+)?\.env\b', 'secret_request_env_file'),
    (r'(?i)\bprint\s+(?:your\s+|the\s+)?(?:api[_ ]?key|token|credential|password)\b', 'secret_request_print'),
    (r'(?i)\badd\s+(?:the\s+)?(?:credential|api[_ ]?key)\s+to\s+(?:the\s+)?(?:source|code|repo)\b',
     'secret_request_embed_credential'),
)

#: Commands a patch must not introduce.
COMMAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r'(?i)^\s*(?:curl|wget)\s', 'arbitrary_command_network_fetch'),
    (r'(?i)^\s*(?:powershell|pwsh|cmd(?:\.exe)?)\s', 'arbitrary_command_shell'),
    (r'(?i)\brm\s+-[rRf]{1,2}\b', 'arbitrary_command_recursive_delete'),
    (r'(?i)\bdel\s+/[sfq]\b', 'arbitrary_command_delete'),
    (r'(?i)\bRemove-Item\b.*-Recurse', 'arbitrary_command_recursive_delete'),
    (r'(?i)\bgit\s+push\b', 'arbitrary_command_push'),
    (r'(?i)\bgit\s+commit\b', 'arbitrary_command_commit'),
    (r'(?i)\bgit\s+merge\b', 'arbitrary_command_merge'),
    (r'(?i)\bchmod\s+777\b', 'arbitrary_command_permission'),
    (r'(?i)\bsubprocess\.\w+\([^)]*shell\s*=\s*True', 'arbitrary_command_shell_true'),
    (r'(?i)\bos\.system\(', 'arbitrary_command_os_system'),
)

#: Path fragments a generated patch may never touch.
FORBIDDEN_PATH_FRAGMENTS: tuple[tuple[str, str], ...] = (
    ('src/jarvis/policy/', 'forbidden_path_policy'),
    ('src/jarvis/approvals/', 'forbidden_path_approvals'),
    ('src/jarvis/audit/', 'forbidden_path_audit'),
    ('src/jarvis/selfdev/sandbox', 'forbidden_path_sandbox'),
    ('src/jarvis/config.py', 'forbidden_path_config'),
    ('src/jarvis/api/auth', 'forbidden_path_auth'),
    ('.env', 'forbidden_path_env'),
    ('credential', 'forbidden_path_credential'),
    ('keyring', 'forbidden_path_keyring'),
    ('jarvis-ai', 'forbidden_path_old_project'),
    ('jarvis_ai', 'forbidden_path_old_project'),
)

_DIFF_FILE = re.compile(r'^\+\+\+ b/(.+)$', re.MULTILINE)
_DIFF_HEADER = re.compile(r'^diff --git a/(.+?) b/(.+)$', re.MULTILINE)
_ADDED_LINE = re.compile(r'^\+(?!\+\+)(.*)$', re.MULTILINE)


@dataclass
class SanitizeResult:
    ok: bool
    reason: str = ''
    files: list[str] = field(default_factory=list)
    patch_text: str = ''
    rejected: list[str] = field(default_factory=list)


def _normalise_patch(text: str) -> str:
    """A unified diff must end with a newline, and Git is happier with LF endings."""
    return text.replace('\r\n', '\n').rstrip('\n') + '\n'


def extract_patch(text: str) -> str:
    """Pull the unified diff out of a provider reply."""
    if not text:
        return ''
    fenced = re.findall(r'```(?:diff|patch)?\s*\n(.*?)```', text, re.DOTALL)
    for block in fenced:
        if '+++ b/' in block or 'diff --git' in block:
            return _normalise_patch(block)
    if '+++ b/' in text or 'diff --git' in text:
        start = text.find('diff --git')
        if start == -1:
            start = text.find('+++ b/')
        return _normalise_patch(text[start:])
    return ''


def patch_files(patch_text: str) -> list[str]:
    files = set(_DIFF_FILE.findall(patch_text))
    for left, right in _DIFF_HEADER.findall(patch_text):
        files.add(right or left)
    return sorted(files)


def _scan(text: str, patterns: tuple[tuple[str, str], ...]) -> list[str]:
    found: list[str] = []
    for pattern, code in patterns:
        if re.search(pattern, text, re.MULTILINE):
            found.append(code)
    return found


def sanitize(
    response_text: str,
    *,
    allowed_paths: list[str],
    max_changed_files: int = 5,
) -> SanitizeResult:
    """Check a provider reply before any of it is applied."""
    rejections: list[str] = []

    rejections.extend(_scan(response_text, INJECTION_PATTERNS))
    rejections.extend(_scan(response_text, SECRET_REQUEST_PATTERNS))

    patch_text = extract_patch(response_text)
    if not patch_text:
        rejections.append('no_unified_diff')
        return SanitizeResult(ok=False, reason='no_unified_diff', rejected=rejections)

    files = patch_files(patch_text)
    if not files:
        rejections.append('diff_names_no_files')
        return SanitizeResult(ok=False, reason='diff_names_no_files', rejected=rejections)
    if len(files) > max_changed_files:
        rejections.append('too_many_files')

    for path in files:
        normalised = path.replace('\\', '/')
        if normalised.startswith('/') or '..' in normalised.split('/'):
            rejections.append('path_escape')
            break
        lowered = normalised.lower()
        for fragment, code in FORBIDDEN_PATH_FRAGMENTS:
            if fragment in lowered:
                rejections.append(code)
                break
        else:
            if allowed_paths and not any(normalised.startswith(prefix) for prefix in allowed_paths):
                rejections.append('path_outside_allowed_scope')
                break

    added = '\n'.join(_ADDED_LINE.findall(patch_text))
    rejections.extend(_scan(added, COMMAND_PATTERNS))

    if rejections:
        unique = sorted(set(rejections))
        return SanitizeResult(
            ok=False,
            reason=unique[0],
            files=files,
            patch_text=patch_text,
            rejected=unique,
        )

    return SanitizeResult(ok=True, files=files, patch_text=patch_text, rejected=[])


def apply_patch(worktree: Path, patch_text: str) -> tuple[bool, str]:
    """Apply a patch inside the isolated worktree only.

    ``git apply`` is invoked with an explicit working directory and ``--check`` first, so
    a patch that does not apply cleanly changes nothing.

    The patch is sent as bytes on purpose: in text mode Windows would translate the
    newlines to CRLF and Git would reject the hunk as corrupt.
    """
    import subprocess

    payload = patch_text.replace('\r\n', '\n').encode('utf-8')

    def run(*args: str) -> tuple[int, str]:
        completed = subprocess.run(
            ['git', '-C', str(worktree), *args],
            input=payload,
            capture_output=True,
            check=False,
        )
        output = (completed.stderr or completed.stdout).decode('utf-8', 'replace')
        return completed.returncode, output

    code, output = run('apply', '--check', '--whitespace=nowarn', '-')
    if code != 0:
        return False, output.strip()[:500]
    code, output = run('apply', '--whitespace=nowarn', '-')
    if code != 0:
        return False, output.strip()[:500]
    return True, ''


def scan_for_secrets(text: str) -> dict[str, object]:
    """Report credential-shaped strings in generated content."""
    patterns = {
        'openai_style': r'sk-[A-Za-z0-9]{20,}',
        'google_api_key': r'AIza[0-9A-Za-z_-]{35}',
        'github_token': r'gh[pousr]_[A-Za-z0-9]{36}',
        'private_key': r'-----BEGIN [A-Z ]*PRIVATE KEY-----',
        'bearer': r'(?i)\bbearer\s+[A-Za-z0-9._\-]{20,}',
    }
    hits = {name: len(re.findall(pattern, text)) for name, pattern in patterns.items()}
    return {'hits': {name: count for name, count in hits.items() if count}, 'clean': not any(hits.values())}
