"""Built-in JARVIS plugins; no third-party code loader or installer."""

from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Any

from .core.errors import NotFound, Refused
from .core.json_file import read_json_object, write_json_object


class BuiltInPlugins:
    """Expose approved capabilities without changing their permissions."""

    def __init__(self, path: Path, control: Any, orchestrator: Any) -> None:
        self.path = path
        self.control = control
        self.orchestrator = orchestrator
        self._lock = RLock()
        # Preserve upgraded installations; a broken saved file fails closed.
        try:
            path.stat()
        except FileNotFoundError:
            enabled = True
        except OSError:
            enabled = False
        else:
            try:
                enabled = read_json_object(path).get('computer_use') is True
            except UnicodeError:
                enabled = False
        if not enabled:
            self.control.set_enabled(False)
            self.orchestrator.revoke_pending_tools('control.')

    def catalog(self) -> dict[str, Any]:
        return {'plugins': [{
            'id': 'computer-use',
            'name': 'Computer Use',
            'enabled': self.control.sessions.enabled,
            'description': 'Inspect and use an approved window through a scoped control session.',
        }]}

    def change(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        if plugin_id != 'computer-use':
            raise NotFound('This plugin is not built into JARVIS')
        with self._lock:
            if enabled and self.orchestrator.repos.is_stopped():
                raise Refused('Emergency Stop is active. Resume first.', code='emergency_stopped')
            if not enabled:
                self.control.set_enabled(False)
            if not self.control.sessions.enabled:
                # A toggle never restores permission for work queued before it.
                self.orchestrator.revoke_pending_tools('control.')
            write_json_object(self.path, {'computer_use': enabled})
            if enabled:
                self.control.set_enabled(True)
            return self.catalog()
