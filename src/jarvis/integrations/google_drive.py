"""Google Drive integration (read only).

Disabled by default. The integration lists the owner's files and their metadata. It
does not upload, move or delete anything.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, ValidationError

from .base import BaseIntegration, IntegrationResult, IntegrationStatus


class DriveFile(BaseModel):
    """One file in the owner's Drive."""

    model_config = ConfigDict(extra='forbid')

    file_id: str
    name: str
    mime_type: str = 'application/octet-stream'
    size_bytes: int = 0
    modified_at: float | None = None
    owner: str | None = None
    source: str = 'google_drive'


class GoogleDriveClient(BaseIntegration):
    """Read-only access to the owner's Drive."""

    name = 'google_drive'
    scopes = ('https://www.googleapis.com/auth/drive.readonly',)

    def list_files(self, *, query: str = '', limit: int = 50) -> IntegrationResult:
        """The files matching a query. Returns an honest status when it cannot run."""
        capability = self.capability()
        if capability.status is not IntegrationStatus.AVAILABLE:
            return self.refusal()
        raw = self.transport.list_drive_files(query=query, limit=limit)
        files: list[DriveFile] = []
        for entry in raw:
            try:
                files.append(DriveFile.model_validate(entry))
            except ValidationError:
                continue
        return IntegrationResult(status=IntegrationStatus.AVAILABLE, data=files)


__all__ = ['DriveFile', 'GoogleDriveClient']
