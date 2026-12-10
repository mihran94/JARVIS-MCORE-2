"""Small owner-local control surface. Never listens or runs shell input."""

from __future__ import annotations

import json
import sqlite3
import stat
from contextlib import closing
from pathlib import Path
from typing import Any, BinaryIO

from .core.errors import Refused, UnsafePath
from .core.ids import is_id
from .core.paths import checked_directory, is_reparse_point
from .providers.coding_draft import CODING_PROVIDERS, CodingDraftGate
from .tasks.models import TaskStatus

_MAX_REQUEST_BYTES = 16_384
_MAX_BOT_BYTES = 1_024
_TASK_STATES = frozenset(state.value for state in TaskStatus)


def _regular_file(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or is_reparse_point(info) or info.st_nlink != 1:
        raise UnsafePath('Unsafe state file; no status was read.')
    return True


def local_status(root: Path) -> dict[str, Any]:
    """Read only fixed fields from the existing database; do not start JARVIS."""
    uninitialized = {'initialized': False, 'stopped': None, 'tasks': []}
    try:
        root = checked_directory(root)
    except FileNotFoundError:
        return uninitialized
    path = root / 'state.sqlite3'
    if not _regular_file(path):
        return uninitialized
    for suffix in ('-wal', '-shm', '-journal'):
        _regular_file(root / ('state.sqlite3' + suffix))
    try:
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1.0)) as conn:
            conn.execute('PRAGMA trusted_schema = OFF')
            conn.execute('PRAGMA query_only = ON')
            conn.execute('BEGIN')
            state = conn.execute('SELECT stopped FROM main.control WHERE id = 1').fetchone()
            rows = conn.execute(
                'SELECT task_id, status FROM main.tasks ORDER BY updated_at DESC, task_id LIMIT 20'
            ).fetchall()
    except sqlite3.Error:
        raise Refused('Could not read the recorded JARVIS status.', code='control_unavailable') from None
    if not state or state[0] not in (0, 1):
        raise Refused('The recorded JARVIS stop state is unavailable.', code='control_unavailable')
    return {
        'initialized': True,
        'stopped': bool(state[0]),
        'tasks': [
            {'task_id': task_id, 'status': status}
            for task_id, status in rows
            if is_id(task_id, 'tsk') and status in _TASK_STATES
        ],
    }


def _read_utf8(stream: BinaryIO, limit: int) -> str:
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise Refused('Input is too long.', code='control_input_invalid')
    try:
        return data.decode('utf-8-sig')
    except UnicodeError:
        raise Refused('Input must be UTF-8.', code='control_input_invalid') from None


def coding_preview(root: Path, provider_id: str, stream: BinaryIO) -> dict[str, Any]:
    """Preview only. Does not mint an approval in the live desktop session."""
    if local_status(root)['stopped'] is True:
        raise Refused('Emergency Stop is active.', code='control_stopped')
    text = _read_utf8(stream, _MAX_REQUEST_BYTES).strip()
    if not text or len(text) > 3_000 or '\x00' in text:
        raise Refused('Enter a coding request of 1 to 3000 characters.', code='control_input_invalid')

    def disabled(_draft: object) -> None:
        raise Refused('The terminal preview cannot send requests.', code='control_send_disabled')

    draft = CodingDraftGate(send=disabled).preview(provider_id=provider_id, text=text)
    return {
        'provider_id': draft.provider_id,
        'destination': draft.destination,
        'text': draft.text,
        'redactions': list(draft.redactions),
        'sent': False,
        'review_in': 'JARVIS main chat: /agent coding <request>',
    }


def bot_reply(root: Path, stream: BinaryIO) -> dict[str, Any]:
    """One local JSON-in/JSON-out request for a trusted, owner-run adapter."""
    try:
        def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            value: dict[str, Any] = {}
            for key, item in pairs:
                if key in value:
                    raise ValueError('duplicate key')
                value[key] = item
            return value

        command = json.loads(_read_utf8(stream, _MAX_BOT_BYTES), object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        raise Refused('Expected one JSON command: help or status.', code='control_input_invalid') from None
    if not isinstance(command, dict) or set(command) != {'command'}:
        raise Refused('Expected one JSON command: help or status.', code='control_input_invalid')
    match command['command']:
        case 'help':
            return {'commands': ['help', 'status'], 'read_only': True}
        case 'status':
            return local_status(root)
        case _:
            raise Refused('Bot supports help and status only.', code='control_command_refused')


__all__ = ['CODING_PROVIDERS', 'bot_reply', 'coding_preview', 'local_status']
