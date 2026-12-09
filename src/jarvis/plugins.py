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
        # A missing file keeps defaults. An older valid file contains computer_use only.
        try:
            path.stat()
        except FileNotFoundError:
            settings: dict[str, Any] = {'computer_use': True}
        except OSError:
            settings = {}
        else:
            try:
                settings = read_json_object(path)
            except UnicodeError:
                settings = {}
        enabled = settings.get('computer_use') is True
        self._dot_enabled = settings.get('dot_handoff', isinstance(settings.get('computer_use'), bool)) is True
        if not enabled:
            self.control.set_enabled(False)
            self.orchestrator.revoke_pending_tools('control.')

    def catalog(self) -> dict[str, Any]:
        with self._lock:
            return {'plugins': [{
                'id': 'computer-use',
                'name': 'Computer Use',
                'enabled': self.control.sessions.enabled,
                'description': 'Inspect and use an approved window through a scoped control session.',
            }, {
                'id': 'dot-handoff',
                'name': 'Dot Handoff',
                'enabled': self._dot_enabled,
                'description': 'Preview a draft for your Dot chat and review a reply you paste back.',
            }]}

    def require_dot_handoff(self) -> None:
        with self._lock:
            if not self._dot_enabled:
                raise Refused('Enable Dot Handoff in Settings → Plugins first.', code='plugin_disabled')

    def change(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        if plugin_id not in {'computer-use', 'dot-handoff'}:
            raise NotFound('This plugin is not built into JARVIS')
        with self._lock:
            if enabled and self.orchestrator.repos.is_stopped():
                raise Refused('Emergency Stop is active. Resume first.', code='emergency_stopped')
            if plugin_id == 'dot-handoff':
                if not enabled:
                    self._dot_enabled = False
                write_json_object(self.path, {'computer_use': self.control.sessions.enabled, 'dot_handoff': enabled})
                self._dot_enabled = enabled
                return self.catalog()
            if not enabled:
                self.control.set_enabled(False)
            if not self.control.sessions.enabled:
                # A toggle never restores permission for work queued before it.
                self.orchestrator.revoke_pending_tools('control.')
            write_json_object(self.path, {'computer_use': enabled, 'dot_handoff': self._dot_enabled})
            if enabled:
                self.control.set_enabled(True)
            return self.catalog()
