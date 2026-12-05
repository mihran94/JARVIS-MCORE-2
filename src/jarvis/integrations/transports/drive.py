"""The read-only Drive transport.

The transport lists the files of the owner's Drive and their metadata. It does not
upload, move or delete anything.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...core.clock import now as clock_now
from ._parsing import as_int, parse_instant
from .api import GoogleApiClient

#: The largest page the API is asked for in one call.
MAX_FILES = 100


class DriveTransport:
    """Lists the files of the owner's Drive."""

    def __init__(self, *, api: GoogleApiClient, clock: Callable[[], float] = clock_now):
        self.api = api
        self.clock = clock

    def list_drive_files(self, *, query: str = '', limit: int = 50) -> list[dict[str, Any]]:
        """The files matching the query."""
        count = max(1, min(int(limit), MAX_FILES))
        params: dict[str, Any] = {
            'fields': 'files(id,name,mimeType,size,modifiedTime,owners(displayName))',
            'pageSize': count,
            'supportsAllDrives': 'true',
        }
        if query:
            params['q'] = query
        payload = self.api.get_json('/drive/v3/files', params=params)
        files = payload.get('files')
        if not isinstance(files, list):
            return []
        entries: list[dict[str, Any]] = []
        for item in files[:count]:
            if not isinstance(item, dict):
                continue
            owners = item.get('owners')
            owner = None
            if isinstance(owners, list) and owners and isinstance(owners[0], dict):
                owner = owners[0].get('displayName')
            entries.append(
                {
                    'file_id': str(item.get('id') or ''),
                    'name': str(item.get('name') or ''),
                    'mime_type': str(item.get('mimeType') or 'application/octet-stream'),
                    'size_bytes': as_int(item.get('size')) or 0,
                    'modified_at': parse_instant(item.get('modifiedTime')),
                    'owner': owner,
                    'source': 'google_drive',
                }
            )
        return entries


__all__ = ['MAX_FILES', 'DriveTransport']
