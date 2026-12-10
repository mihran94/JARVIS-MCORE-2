"""Owner-local quiet hours for flagged proactive scheduler notifications."""

from __future__ import annotations

import re
import stat
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any

from ..core.errors import UnsafePath, ValidationFailed
from ..core.json_file import read_json_object, write_json_object
from ..core.paths import checked_directory, is_reparse_point

_TIME = re.compile(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]')
_DEFAULTS = {'enabled': False, 'start': '22:00', 'end': '07:00'}


def _valid_time(value: object) -> bool:
    return isinstance(value, str) and _TIME.fullmatch(value) is not None


def _active(local: str, start: str, end: str) -> bool:
    if start == end:
        return False
    if start < end:
        return start <= local < end
    return local >= start or local < end


class QuietHoursStore:
    """One explicitly saved window. Follow the computer's local wall clock and DST."""

    def __init__(self, root: Path) -> None:
        self._file = Path(root) / 'hud-quiet-hours.json'
        self._lock = Lock()

    def _checked_file(self) -> Path:
        file = checked_directory(self._file.parent) / self._file.name
        try:
            info = file.lstat()
        except FileNotFoundError:
            return file
        if not stat.S_ISREG(info.st_mode) or is_reparse_point(info) or info.st_nlink != 1:
            raise UnsafePath('Refusing to read or replace a linked quiet-hours preferences file.')
        return file

    def _preferences(self) -> tuple[bool, str, str]:
        with self._lock:
            data = read_json_object(self._checked_file())
        start, end = data.get('start'), data.get('end')
        if not _valid_time(start) or not _valid_time(end) or start == end:
            data = _DEFAULTS
            start, end = data['start'], data['end']
        return data.get('enabled') is True, start, end

    def view(self, timestamp: float) -> dict[str, Any]:
        enabled, start, end = self._preferences()
        local = datetime.fromtimestamp(timestamp).strftime('%H:%M')
        return {'enabled': enabled, 'start': start, 'end': end,
                'active': enabled and _active(local, start, end)}

    def covers(self, *timestamps: float) -> bool:
        enabled, start, end = self._preferences()
        return enabled and any(
            _active(datetime.fromtimestamp(timestamp).strftime('%H:%M'), start, end)
            for timestamp in timestamps
        )

    def save(self, enabled: bool, start: str, end: str) -> None:
        if not _valid_time(start) or not _valid_time(end) or start == end:
            raise ValidationFailed('Choose different valid start and end times.')
        with self._lock:
            write_json_object(self._checked_file(), {'enabled': enabled, 'start': start, 'end': end})
