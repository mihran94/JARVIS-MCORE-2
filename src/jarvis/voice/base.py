"""The common voice provider adapter contract.

One contract for every backend: declare capabilities, report health, open a session,
stream in and out, close the session.

Two rules hold for every adapter in this package:

* a backend that cannot be authorised refuses to open a session, and
* no adapter performs a network call. Bytes only move when the caller injects a
  transport, and the transport is the only component that can move them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from ..core.clock import now
from ..core.errors import Refused
from .credentials import CredentialStore
from .models import (
    AudioChunk,
    ProviderStatus,
    VoiceCapabilities,
    VoiceHealth,
    VoiceSessionSpec,
)

if TYPE_CHECKING:
    from .transports.base import TransportStatus


@runtime_checkable
class VoiceTransportSession(Protocol):
    """A live, bidirectional session with a backend."""

    def receive(self) -> Iterator[AudioChunk]:
        """Yield the chunks the backend sends, until the stream ends."""
        ...

    def send(self, chunk: AudioChunk) -> None:
        """Send one chunk to the backend."""
        ...

    def close(self) -> None:
        """Release the session. Must be safe to call twice."""
        ...


@runtime_checkable
class VoiceTransport(Protocol):
    """Opens a transport session. The only component allowed to move bytes."""

    def open(self, spec: VoiceSessionSpec) -> VoiceTransportSession:
        """Open a session for `spec`."""
        ...


@runtime_checkable
class VoiceProvider(Protocol):
    """The contract every voice backend implements."""

    provider_id: str

    def capabilities(self) -> VoiceCapabilities:
        """What this backend can do. Declared, not measured."""
        ...

    def health(self) -> VoiceHealth:
        """The honest status of this backend right now."""
        ...

    def open_session(self, spec: VoiceSessionSpec) -> VoiceTransportSession:
        """Open a streaming session. Refuses when the backend is not authorised."""
        ...

    def close_session(self, session_id: str) -> None:
        """Close a session opened earlier. Safe to call for an unknown id."""
        ...


def make_session_spec(
    provider_id: str,
    *,
    session_id: str,
    created_at: float | None = None,
    languages: tuple[str, ...] = (),
    sample_rate: int = 16000,
    channels: int = 1,
    echo_cancellation: bool = False,
    noise_suppression: bool = False,
    gain_control: str = 'off',
    max_duration_seconds: float = 300.0,
) -> VoiceSessionSpec:
    """Build a session spec with sane defaults. Refuses an empty provider id."""
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise Refused('A voice session needs a provider id')
    return VoiceSessionSpec(
        session_id=session_id,
        provider_id=provider_id,
        languages=tuple(languages),
        sample_rate=sample_rate,
        channels=channels,
        echo_cancellation=echo_cancellation,
        noise_suppression=noise_suppression,
        gain_control=gain_control,
        max_duration_seconds=max_duration_seconds,
        created_at=now() if created_at is None else created_at,
    )


class BaseVoiceProvider:
    """Shared behaviour for every adapter: capabilities, health, authorisation.

    Subclasses only declare their capabilities; the authorisation gate, the transport
    gate and the session bookkeeping live here so every adapter behaves the same way.
    """

    #: Adapters that talk to a remote backend need a credential. The offline fixture
    #: adapter sets this to `False`.
    requires_credential: bool = True

    def __init__(
        self,
        *,
        capabilities: VoiceCapabilities,
        credentials: CredentialStore | None = None,
        transport_factory: Callable[[VoiceSessionSpec], VoiceTransportSession] | None = None,
        clock: Callable[[], float] = now,
    ):
        self._capabilities = capabilities
        self._credentials = credentials
        self._transport_factory = transport_factory
        self._clock = clock
        self._sessions: dict[str, VoiceTransportSession] = {}

    # ------------------------------------------------------------------ contract
    @property
    def provider_id(self) -> str:
        return self._capabilities.provider_id

    def capabilities(self) -> VoiceCapabilities:
        """The declared capabilities of this backend."""
        return self._capabilities

    def authorised(self) -> bool:
        """True when this backend may be used. Never exposes the credential."""
        if not self.requires_credential:
            return True
        if self._credentials is None:
            return False
        return self._credentials.has(self.provider_id)

    def health(self) -> VoiceHealth:
        """The honest status of this backend right now.

        A missing credential is `not_authorised`. A present credential without a
        transport is `authorised_no_transport`: the credential is there, but this
        build performs no network call, so no audio can flow.
        """
        stamp = self._clock()
        if not self.authorised():
            return VoiceHealth(
                provider_id=self.provider_id,
                status=ProviderStatus.NOT_AUTHORISED,
                detail='no credential in the credential store; the adapter refuses to open a session',
                checked_at=stamp,
                authorised=False,
            )
        if self._transport_factory is None:
            return VoiceHealth(
                provider_id=self.provider_id,
                status=ProviderStatus.AUTHORISED_NO_TRANSPORT,
                detail='credential present, but this build has no transport and makes no network call',
                checked_at=stamp,
                authorised=True,
            )
        return VoiceHealth(
            provider_id=self.provider_id,
            status=ProviderStatus.OK,
            detail='credential present and a local transport is injected; no network call is made',
            checked_at=stamp,
            authorised=True,
        )

    def open_session(self, spec: VoiceSessionSpec) -> VoiceTransportSession:
        """Open a streaming session.

        Refuses with :class:`jarvis.core.errors.Refused` when the backend is not
        authorised or when no transport is available. Nothing is opened before the
        refusal.
        """
        if self.requires_credential and not self.authorised():
            raise Refused(
                f'Voice provider {self.provider_id!r} is not authorised: no credential in the credential store'
            )
        if self._transport_factory is None:
            raise Refused(
                f'Voice provider {self.provider_id!r} has no transport; this build performs no network call'
            )
        if spec.provider_id != self.provider_id:
            raise Refused(f'Session spec names provider {spec.provider_id!r}, not {self.provider_id!r}')
        session = self._transport_factory(spec)
        self._sessions[spec.session_id] = session
        return session

    def close_session(self, session_id: str) -> None:
        """Close a session opened earlier. Safe to call twice."""
        session = self._sessions.pop(session_id, None)
        if session is not None:
            session.close()

    @property
    def transport_factory(self) -> object | None:
        """The wired transport factory, when one is attached."""
        return self._transport_factory

    def transport_status(self) -> TransportStatus | None:
        """The status of the wired transport, when the transport reports one.

        A transport that does not report a status leaves the decision to the health
        of the provider itself.
        """
        factory = self._transport_factory
        if factory is None:
            return None
        status = getattr(factory, 'status', None)
        if callable(status):
            return status()
        owner = getattr(factory, '__self__', None)
        owner_status = getattr(owner, 'status', None)
        if callable(owner_status):
            return owner_status()
        return None
