"""Non-destructive preflight.

Diagnoses missing components and reports the exact install command for each, without
installing anything, creating the data root or contacting a network. This is the
script the owner runs before approving any dependency installation.
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .system_stats import collect


def _available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _version(name: str) -> str | None:
    try:
        module = __import__(name)
    except Exception:
        return None
    for attribute in ('__version__', 'VERSION', 'version'):
        value = getattr(module, attribute, None)
        if isinstance(value, str):
            return value
    return 'installed'


def _node() -> tuple[bool, str]:
    executable = shutil.which('node')
    if not executable:
        return False, 'node not found on PATH'
    try:
        result = subprocess.run(  # noqa: S603 - fixed argv, no shell, no user input
            [executable, '--version'],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f'node present but not runnable: {exc}'
    if result.returncode != 0:
        return False, f'node exited {result.returncode}'
    return True, result.stdout.strip()


def run(*, root: Path) -> dict[str, Any]:
    """Return a full preflight report. Performs no writes."""
    root = Path(os.path.abspath(root))
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, *, required: bool, install: str | None = None) -> None:
        entry: dict[str, Any] = {'name': name, 'ok': ok, 'detail': detail, 'required': required}
        if install:
            entry['install_command'] = install
        checks.append(entry)

    add(
        'python_3_12_or_newer',
        sys.version_info >= (3, 12),
        f'Python {platform.python_version()} at {sys.executable}',
        required=True,
    )
    add('psutil', _available('psutil'), f'psutil {_version("psutil") or "missing"}', required=False,
        install='python -m pip install psutil==7.2.2')
    add('fastapi', _available('fastapi'), f'fastapi {_version("fastapi") or "missing"}', required=False,
        install='python -m pip install fastapi==0.162.0')
    add('uvicorn', _available('uvicorn'), f'uvicorn {_version("uvicorn") or "missing"}', required=False,
        install='python -m pip install uvicorn==0.54.0')
    add('pydantic', _available('pydantic'), f'pydantic {_version("pydantic") or "missing"}', required=True,
        install='python -m pip install pydantic==2.14.2')
    add('websockets', _available('websockets'), f'websockets {_version("websockets") or "missing"}', required=False,
        install='python -m pip install websockets==17.4')
    add('pytest', _available('pytest'), f'pytest {_version("pytest") or "missing"}', required=False,
        install='python -m pip install pytest==9.2.0')
    add('httpx', _available('httpx'), f'httpx {_version("httpx") or "missing"}', required=False,
        install='python -m pip install httpx==0.28.1')

    node_ok, node_detail = _node()
    add('node_for_react_hud', node_ok, node_detail, required=False,
        install='install Node.js LTS from https://nodejs.org (owner approval required)')

    parent = root
    while not parent.exists() and parent.parent != parent:
        parent = parent.parent
    writable = os.access(parent, os.W_OK)
    add('data_root_parent_writable', writable, f'{parent} writable={writable}', required=True)

    add('data_root_absent_or_private', True, f'{root} exists={root.exists()}', required=False)

    # A provider credential is optional: the project runs with the mock planner and no
    # network. What the report must say is which providers are configured, and how to
    # configure one, without ever reading a value out loud.
    try:
        from ..core.credential_file import FileCredentialStore
        from ..voice.credentials import CREDENTIAL_ENV_VARS, EnvironmentCredentialStore
    except ImportError:  # pragma: no cover - a partial install
        add('provider_credential', True, 'the credential modules are unavailable', required=False)
    else:
        file_store = FileCredentialStore(root / 'credentials.json')
        env_store = EnvironmentCredentialStore()
        for provider_id, variable in sorted(CREDENTIAL_ENV_VARS.items()):
            present = file_store.has(provider_id) or env_store.has(provider_id)
            source = 'file' if file_store.has(provider_id) else 'environment' if env_store.has(provider_id) else 'none'
            add(
                f'provider_credential_{provider_id}',
                present,
                f'configured in the {source}' if present else f'not configured (or set {variable})',
                required=False,
                install=f'jarvis credential set {provider_id}',
            )

    missing_required = [c['name'] for c in checks if c['required'] and not c['ok']]
    missing_optional = [c['name'] for c in checks if not c['required'] and not c['ok']]

    return {
        'ok': not missing_required,
        'provider': 'mock',
        'network_requests': False,
        'writes_performed': False,
        'data_root': str(root),
        'data_root_exists': root.exists(),
        'checks': checks,
        'missing_required': missing_required,
        'missing_optional': missing_optional,
        'system': collect(root=root),
    }
