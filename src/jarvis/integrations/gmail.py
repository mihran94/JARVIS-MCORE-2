"""Gmail integration: drafts only.

This module can create a draft and read drafts. It cannot transmit anything, and no
other module in this package offers such a capability either. The reason is not only
policy: the authorised scope is the compose scope, which creates drafts, and the
transmission operation is not part of the contract at all.

The proof is a test that reads this package's own source and checks that no
transmission capability exists anywhere in it.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, ValidationError

from .base import BaseIntegration, IntegrationResult, IntegrationStatus


class GmailDraft(BaseModel):
    """One mail draft."""

    model_config = ConfigDict(extra='forbid')

    draft_id: str
    to: str
    subject: str
    body: str
    created_at: float
    source: str = 'gmail'


class GmailClient(BaseIntegration):
    """Draft-only access to the owner's mailbox."""

    name = 'gmail'
    scopes = ('https://www.googleapis.com/auth/gmail.compose',)

    def list_drafts(self, *, limit: int = 25) -> IntegrationResult:
        """The drafts in the mailbox. Returns an honest status when it cannot run."""
        capability = self.capability()
        if capability.status is not IntegrationStatus.AVAILABLE:
            return self.refusal()
        raw = self.transport.list_drafts(limit=limit)
        drafts: list[GmailDraft] = []
        for entry in raw:
            try:
                drafts.append(GmailDraft.model_validate(entry))
            except ValidationError:
                continue
        return IntegrationResult(status=IntegrationStatus.AVAILABLE, data=drafts)

    def create_draft(self, *, to: str, subject: str, body: str) -> IntegrationResult:
        """Create a draft.

        The draft stays in the owner's mailbox. Nothing is transmitted from here, and
        a draft is never converted into a transmitted message by this package.
        """
        capability = self.capability()
        if capability.status is not IntegrationStatus.AVAILABLE:
            return self.refusal()
        if not to or '@' not in to:
            return IntegrationResult(
                status=IntegrationStatus.NOT_CONFIGURED,
                message='A draft needs a valid recipient address',
                reason='invalid_recipient',
            )
        raw = self.transport.create_draft(to=to, subject=subject, body=body)
        try:
            draft = GmailDraft.model_validate(raw)
        except ValidationError:
            return IntegrationResult(
                status=IntegrationStatus.UNAVAILABLE,
                message='The draft could not be read back',
                reason='invalid_draft_response',
            )
        return IntegrationResult(status=IntegrationStatus.AVAILABLE, data=draft)


__all__ = ['GmailClient', 'GmailDraft']
