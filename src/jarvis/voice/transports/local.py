"""The offline transport.

This is the only transport that needs no credential, no socket and no client library.
It replays the deterministic fixture chunks, so the voice stack can be exercised end
to end on a machine with no network at all.

It is never live: the state it reports is transport_ready and never live_tested.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..models import AudioChunk, VoiceSessionSpec
from ..streaming import FixtureTransport, FixtureTransportSession
from .base import TransportState, TransportStatus


class LocalOfflineTransport:
    """The offline transport: fixture chunks in, fixture chunks out."""

    provider_id = 'local'
    is_live = False
    evidence = 'exercised locally against deterministic fixtures; no network call is possible'

    def __init__(self, chunks: Sequence[AudioChunk] = ()):
        self._transport = FixtureTransport(chunks)

    def open(self, spec: VoiceSessionSpec | None = None) -> FixtureTransportSession:
        """Open a fixture session."""
        return self._transport.open(spec)

    def __call__(self, spec: VoiceSessionSpec | None = None) -> FixtureTransportSession:
        """A transport is also a transport factory."""
        return self.open(spec)

    def status(self) -> TransportStatus:
        """The honest status of the offline transport."""
        return TransportStatus(
            provider_id=self.provider_id,
            state=TransportState.TRANSPORT_READY,
            detail='the offline fixture transport is wired; it cannot carry a vendor session',
            authorised=True,
            opened_sessions=self._transport.opened,
            evidence=self.evidence,
        )
