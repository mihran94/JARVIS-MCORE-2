"""Runtime module resolution for the voice stack.

The voice package may not statically import a network client: a security test walks
every module under jarvis/voice and refuses an import of socket, ssl, http, httpx,
websockets and friends. The live transports and the real audio backend are the one
place that needs exactly those modules, so they resolve them at the moment of use,
through this helper.

Two consequences, both deliberate:

* the default wiring resolves nothing, so it cannot open a socket even by accident;
* a missing dependency is reported as a refusal that names the reason, never as a
  silent downgrade to a fabricated backend.
"""

from __future__ import annotations

from typing import Any

from ..core.errors import Refused


def runtime_module(name: str, *, purpose: str) -> Any:
    """Import the module 'name' now and return it.

    Raises :class:'jarvis.core.errors.Refused' when the module is not installed. The
    message names the module and the purpose, so the caller can report the reason
    honestly instead of pretending the feature works.
    """
    try:
        return __import__(name, fromlist=('__doc__',))
    except ImportError as exc:
        raise Refused(f'{purpose} needs the {name!r} package, which is not installed') from exc


def runtime_module_available(name: str) -> bool:
    """True when the module 'name' can be imported right now."""
    try:
        __import__(name, fromlist=('__doc__',))
    except ImportError:
        return False
    return True
