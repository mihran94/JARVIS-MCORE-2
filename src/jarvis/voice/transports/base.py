"""The contract every live voice transport shares.

A transport is the only component in this package that may move bytes, and two gates
stand in front of it:

* a credential in the injected credential store, and
* the explicit live_authorised flag on its configuration.

Both must be present before a socket is opened. With the default wiring neither is
present, so no transport can be reached and no socket can be opened.

The reported states are deliberately narrow:

no_transport
    nothing is wired for the provider, or the client library is missing;
not_authorised
    the credential is missing, or the explicit live authorisation flag is off;
transport_ready
    the credential and the flag are present and a transport is wired;
live_tested
    a real vendor session ran: a live connector was used and the vendor confirmed the
    session. A test double never reaches this state.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from ...core.clock import now
from ...core.errors import Refused, ToolFailed
from ...core.ids import new_id
from ..credentials import CredentialStore
from ..models import AudioChunk, VoiceSessionSpec
from ..runtime import runtime_module, runtime_module_available

#: Names that are never the provider.
LOCAL_NAMES: frozenset[str] = frozenset({'localhost'})

#: Suffixes that mark a name as this machine or a private network.
LOCAL_SUFFIXES: tuple[str, ...] = ('.localhost', '.local', '.internal', '.home.arpa')


def _endpoint_host(endpoint: str) -> str:
    """The host of an endpoint, read without a URL module.

    Only the authority is read: the user information is dropped, the port is
    dropped, and an IPv6 literal keeps its brackets removed.
    """
    without_scheme = endpoint.split('://', 1)[-1]
    authority = without_scheme.split('/', 1)[0]
    if '@' in authority:
        authority = authority.rsplit('@', 1)[1]
    if authority.startswith('['):
        return authority[1:].split(']', 1)[0].casefold()
    return authority.split(':', 1)[0].casefold()


def _ipv4_octets(host: str) -> list[int] | None:
    """The four octets of an address, or None when the host is not one.

    The short forms are read the way a resolver reads them: ``127.1`` is
    ``127.0.0.1``, and the decimal form ``2130706433`` is the same address.
    """
    if host.isdigit():
        number = int(host)
        if number > 0xFFFFFFFF:
            return None
        return [
            (number >> 24) & 0xFF, (number >> 16) & 0xFF,
            (number >> 8) & 0xFF, number & 0xFF,
        ]
    parts = host.split('.')
    if not 1 <= len(parts) <= 4:
        return None
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return None
    if any(number < 0 or number > 255 for number in numbers):
        return None
    while len(numbers) < 4:
        numbers.insert(1, 0)
    return numbers


def _is_local_ipv4(octets: list[int]) -> bool:
    """True for this machine and for a private network."""
    first, second = octets[0], octets[1]
    return (
        first in (0, 10, 127)
        or (first == 172 and 16 <= second <= 31)
        or (first == 192 and second == 168)
        or (first == 169 and second == 254)
    )


def _is_local_ipv6(host: str) -> bool:
    """True for the IPv6 loopback, the unique local and the link local ranges."""
    text = host.split('%', 1)[0].casefold()
    if text in ('::1', '0:0:0:0:0:0:0:1'):
        return True
    if text.startswith('::ffff:'):
        return _is_local_host(text[len('::ffff:'):])
    if text.startswith('fc') or text.startswith('fd'):
        return True
    return bool(text.startswith('fe80'))


def _is_local_host(host: str) -> bool:
    """True when the host cannot be the provider.

    An address in a loopback or a private range is this machine. A local name
    is this machine. A name whose first label is an address is an address in
    disguise, so it is read as one.
    """
    if not host:
        return True
    if host in LOCAL_NAMES or host.endswith(LOCAL_SUFFIXES):
        return True
    if ':' in host:
        return _is_local_ipv6(host)
    first = host.split('.')[0]
    if first in LOCAL_NAMES:
        return True
    if first.isdigit():
        octets = _ipv4_octets(first)
        if octets is not None and _is_local_ipv4(octets):
            return True
    octets = _ipv4_octets(host)
    return octets is not None and _is_local_ipv4(octets)


class TransportState(StrEnum):
    """The honest state of one transport."""

    NO_TRANSPORT = 'no_transport'
    NOT_AUTHORISED = 'not_authorised'
    TRANSPORT_READY = 'transport_ready'
    LIVE_TESTED = 'live_tested'


class TransportStatus(BaseModel):
    """What a transport can do right now. It never carries a credential."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str
    state: TransportState
    detail: str
    endpoint: str = ''
    authorised: bool = False
    opened_sessions: int = Field(default=0, ge=0)
    live_sessions: int = Field(default=0, ge=0)
    last_error: str | None = None
    evidence: str = ''


class RealtimeTransportConfig(BaseModel):
    """The configuration a transport needs. It never holds a secret."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    provider_id: str
    endpoint: str
    model_name: str = ''
    auth_mode: str = 'header'
    auth_header: str = 'x-goog-api-key'
    auth_query_param: str = 'key'
    live_authorised: bool = False
    allow_insecure_endpoint: bool = False
    open_timeout_seconds: float = Field(default=10.0, gt=0)
    recv_timeout_seconds: float = Field(default=5.0, gt=0)
    close_timeout_seconds: float = Field(default=5.0, gt=0)
    max_attempts: int = Field(default=3, ge=1, le=10)
    retry_backoff_seconds: float = Field(default=0.5, ge=0)
    max_duration_seconds: float = Field(default=300.0, gt=0)
    system_instruction: str = ''


@runtime_checkable
class WebsocketConnection(Protocol):
    """One open websocket connection."""

    def send(self, message: str) -> None:
        """Send one text frame."""
        ...

    def recv(self, timeout: float | None = None) -> str:
        """Receive one text frame, or raise TimeoutError when nothing arrives."""
        ...

    def close(self) -> None:
        """Close the connection. Safe to call twice."""
        ...


@runtime_checkable
class WebsocketConnector(Protocol):
    """Opens a websocket connection. The only place a socket may be created."""

    #: True only for a connector that talks to the real vendor. A test double leaves
    #: it False, so a fake session can never be reported as live tested.
    is_live: bool

    def connect(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        open_timeout: float,
        close_timeout: float,
    ) -> WebsocketConnection:
        """Open a connection to the endpoint."""
        ...


def percent_encode(value: str) -> str:
    """Percent-encode a value for a query string."""
    safe = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~'
    return ''.join(char if char in safe else f'%{ord(char):02X}' for char in value)


def append_query(url: str, key: str, value: str) -> str:
    """Add one query parameter to a URL."""
    separator = '&' if '?' in url else '?'
    return f'{url}{separator}{percent_encode(key)}={percent_encode(value)}'


def validate_endpoint(endpoint: str, *, allow_insecure: bool = False) -> None:
    """Refuse an endpoint that would carry the credential in the clear."""
    if endpoint.startswith('wss://'):
        return
    if allow_insecure and endpoint.startswith('ws://'):
        return
    raise Refused('A live voice endpoint must use wss:// so the credential is never sent in the clear')


def auth_target(config: RealtimeTransportConfig, credential: str) -> tuple[str, dict[str, str]]:
    """Build the endpoint and the headers for one credential.

    The credential comes from the credential store and the endpoint comes from the
    configuration. Nothing is hard coded here.
    """
    if config.auth_mode == 'bearer':
        return config.endpoint, {'Authorization': f'Bearer {credential}'}
    if config.auth_mode == 'header':
        return config.endpoint, {config.auth_header: credential}
    if config.auth_mode == 'query_key':
        return append_query(config.endpoint, config.auth_query_param, credential), {}
    raise Refused(f'Unknown transport auth mode {config.auth_mode!r}')


class ModuleConnector:
    """A connector backed by the real websocket client module.

    The module is resolved at call time, so importing this package never loads a
    network client. Only the built-in connector claims to be live: a test double
    that does not set is_live can never be reported as live tested.
    """

    is_live = True

    def __init__(self, connect: Callable[..., WebsocketConnection]):
        self._connect = connect

    def connect(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        open_timeout: float,
        close_timeout: float,
    ) -> WebsocketConnection:
        """Open the connection with the real client.

        The proxy is switched off on purpose. A proxy inherited from the
        owner's environment would see the credential and the whole session, so
        the client is told never to use one. The keyword arguments differ
        between client versions, so the call is retried with the spelling the
        installed client understands.
        """
        attempts = (
            {'additional_headers': dict(headers), 'proxy': None},
            {'extra_headers': dict(headers), 'proxy': None},
        )
        last_error: TypeError | None = None
        for options in attempts:
            try:
                return self._connect(
                    url,
                    open_timeout=open_timeout,
                    close_timeout=close_timeout,
                    **options,
                )
            except TypeError as exc:
                message = str(exc)
                if not any(
                    keyword in message for keyword in ('additional_headers', 'extra_headers', 'proxy')
                ):
                    raise
                last_error = exc
        raise Refused(
            'the installed websocket client does not support switching the proxy off, '
            'and a live voice session must never carry the credential through a proxy'
        ) from last_error


class BaseTransport:
    """The gate every transport shares.

    The authorisation gate, the credential handling and the honest status live here,
    so every transport behaves the same way: no credential means no session, and the
    explicit live flag has to be on as well.
    """

    provider_id: str = ''
    connector_module: str = 'websockets.sync.client'
    evidence: str = 'declared from the vendor documentation; no live call was made in this build'

    def __init__(
        self,
        *,
        credentials: CredentialStore | None,
        config: RealtimeTransportConfig,
        connector: WebsocketConnector | None = None,
        clock: Callable[[], float] = now,
        sleep: Callable[[float], None] = time.sleep,
        id_factory: Callable[[], str] | None = None,
    ):
        self._credentials = credentials
        self._config = config
        self._connector = connector
        self._clock = clock
        self._sleep = sleep
        self._id_factory = id_factory or (lambda: new_id('chn'))
        self._opened = 0
        self._live = 0
        self._last_error: str | None = None

    # ---------------------------------------------------------------- accessors
    @property
    def config(self) -> RealtimeTransportConfig:
        """The configuration of this transport."""
        return self._config

    @property
    def connector(self) -> WebsocketConnector | None:
        """The injected connector, when there is one."""
        return self._connector

    @property
    def max_attempts(self) -> int:
        """How many connection attempts a reconnect may make."""
        return self._config.max_attempts

    @property
    def retry_backoff_seconds(self) -> float:
        """The base delay between two connection attempts."""
        return self._config.retry_backoff_seconds

    def sleep(self, seconds: float) -> None:
        """Wait between two attempts. Injected so a test never waits."""
        self._sleep(seconds)

    # ----------------------------------------------------------------- contract
    def __call__(self, spec: VoiceSessionSpec) -> Any:
        """A transport is also a transport factory."""
        return self.open(spec)

    def open(self, spec: VoiceSessionSpec) -> Any:
        """Open a live session."""
        raise NotImplementedError('Every transport opens its own session')

    def status(self) -> TransportStatus:
        """The honest status of this transport right now."""
        credential_present = bool(self._credentials is not None and self._credentials.has(self.provider_id))
        endpoint = self._config.endpoint
        if not credential_present:
            return TransportStatus(
                provider_id=self.provider_id,
                state=TransportState.NOT_AUTHORISED,
                detail='no credential in the credential store; the transport refuses to open a session',
                endpoint=endpoint,
                authorised=False,
                evidence=self.evidence,
            )
        if not self._config.live_authorised:
            return TransportStatus(
                provider_id=self.provider_id,
                state=TransportState.NOT_AUTHORISED,
                detail='the credential is present but the explicit live authorisation flag is off',
                endpoint=endpoint,
                authorised=False,
                evidence=self.evidence,
            )
        if self._connector is None and not runtime_module_available(self.connector_module):
            return TransportStatus(
                provider_id=self.provider_id,
                state=TransportState.NO_TRANSPORT,
                detail=f'the {self.connector_module!r} package is not installed, so no transport can be opened',
                endpoint=endpoint,
                authorised=True,
                evidence=self.evidence,
            )
        if self._live:
            return TransportStatus(
                provider_id=self.provider_id,
                state=TransportState.LIVE_TESTED,
                detail=f'a live vendor session ran ({self._live} session(s))',
                endpoint=endpoint,
                authorised=True,
                opened_sessions=self._opened,
                live_sessions=self._live,
                evidence=self.evidence,
            )
        return TransportStatus(
            provider_id=self.provider_id,
            state=TransportState.TRANSPORT_READY,
            detail='the credential and the live authorisation flag are present; no live session has run yet',
            endpoint=endpoint,
            authorised=True,
            opened_sessions=self._opened,
            live_sessions=self._live,
            last_error=self._last_error,
            evidence=self.evidence,
        )

    # -------------------------------------------------------------------- gates
    def refuse_unless_authorised(self) -> None:
        """Refuse unless a credential and the explicit flag are both present."""
        if self._credentials is None or not self._credentials.has(self.provider_id):
            raise Refused(
                f'Voice provider {self.provider_id!r} is not authorised: no credential in the credential store'
            )
        if not self._config.live_authorised:
            raise Refused(
                f'Voice provider {self.provider_id!r} is not authorised for live use: '
                'the explicit live authorisation flag is off'
            )
        self.validate_endpoint()

    def validate_endpoint(self) -> None:
        """Refuse an endpoint that would carry the credential in the clear."""
        validate_endpoint(self._config.endpoint, allow_insecure=self._config.allow_insecure_endpoint)

    def credential(self) -> str:
        """The credential for this provider. Never logged, never recorded."""
        credential = self._credentials.get(self.provider_id) if self._credentials is not None else None
        if not credential:
            raise Refused(f'Voice provider {self.provider_id!r} has no credential in the credential store')
        return credential

    def record_live_session(self) -> None:
        """Called by a session that saw the vendor confirm the session.

        A session to a loopback address is not a vendor session, however real the
        client was: it proves the wire and never the provider. Only the vendor
        endpoint counts, so a local protocol fixture can exercise the whole
        transport without the build ever claiming it reached a provider.
        """
        if self.endpoint_is_loopback():
            return
        self._live += 1

    def endpoint_is_loopback(self) -> bool:
        """True when the configured endpoint cannot be the provider.

        The host is read by hand: this package must not import a module that
        could open a URL, and the security test refuses one that does.
        """
        return _is_local_host(_endpoint_host(self._config.endpoint))


class WebsocketRealtimeTransport(BaseTransport):
    """The shared mechanics of every websocket transport.

    A subclass supplies the endpoint, the configuration and the session. This class
    owns the bounded connect with retries and the session plumbing.
    """

    # ----------------------------------------------------------------- contract
    def open(self, spec: VoiceSessionSpec) -> RealtimeSession:
        """Open a live session.

        The authorisation gate runs first: without a credential and without the
        explicit live flag nothing is opened and nothing is connected.
        """
        self.refuse_unless_authorised()
        connection = self.connect_with_retry()
        session = self.new_session(spec, connection)
        session.send_setup()
        self._opened += 1
        return session

    # ------------------------------------------------------------------ connect
    def connect_with_retry(self) -> WebsocketConnection:
        """Open the connection, retrying a bounded number of times."""
        last_error: str | None = None
        for attempt in range(1, self._config.max_attempts + 1):
            try:
                return self.connect_once()
            except ToolFailed as exc:
                last_error = str(exc)
                self._last_error = last_error
                if attempt < self._config.max_attempts:
                    self.sleep(self._config.retry_backoff_seconds * attempt)
        raise ToolFailed(
            f'The {self.provider_id} transport could not connect after '
            f'{self._config.max_attempts} attempt(s): {last_error}'
        )

    def connect_once(self) -> WebsocketConnection:
        """Open one connection. No retry, no backoff."""
        url, headers = auth_target(self._config, self.credential())
        connector = self._connector if self._connector is not None else self.default_connector()
        try:
            return connector.connect(
                url,
                headers=headers,
                open_timeout=self._config.open_timeout_seconds,
                close_timeout=self._config.close_timeout_seconds,
            )
        except ToolFailed:
            raise
        except Exception as exc:
            raise ToolFailed(f'The {self.provider_id} transport could not connect: {exc}') from exc

    def default_connector(self) -> WebsocketConnector:
        """The real client, resolved now. Never at import time."""
        module = runtime_module(
            self.connector_module,
            purpose=f'the {self.provider_id} live transport',
        )
        return ModuleConnector(module.connect)

    # ------------------------------------------------------------------ session
    def new_session(self, spec: VoiceSessionSpec, connection: WebsocketConnection) -> RealtimeSession:
        """Build the session for this transport. Overridden by every provider."""
        raise NotImplementedError('Every transport builds its own session')

    def session_arguments(self) -> dict[str, Any]:
        """The arguments every session needs."""
        return {
            'clock': self._clock,
            'id_factory': self._id_factory,
            'recv_timeout_seconds': self._config.recv_timeout_seconds,
            'max_duration_seconds': self._config.max_duration_seconds,
        }


class RealtimeSession:
    """One live session: a connection, an ordered chunk stream and a close.

    A subclass provides the wire shape: how the setup message is built, how an
    outgoing chunk is encoded and how an incoming message is decoded.
    """

    def __init__(
        self,
        transport: BaseTransport,
        spec: VoiceSessionSpec,
        connection: WebsocketConnection,
        *,
        clock: Callable[[], float] = now,
        id_factory: Callable[[], str] | None = None,
        recv_timeout_seconds: float = 5.0,
        max_duration_seconds: float = 300.0,
    ):
        self.transport = transport
        self.spec = spec
        self.connection = connection
        self._clock = clock
        self._id_factory = id_factory or (lambda: new_id('chn'))
        self._recv_timeout = recv_timeout_seconds
        self._max_duration = max_duration_seconds
        self._started_at = clock()
        self._closed = False
        self._seq = 0
        self._last_error: str | None = None
        self.sent_messages: list[dict[str, Any]] = []

    # ----------------------------------------------------------------- contract
    @property
    def closed(self) -> bool:
        """True once the session was closed."""
        return self._closed

    def receive(self) -> Iterator[AudioChunk]:
        """Yield the chunks the vendor sends, until the stream ends."""
        if self._closed:
            return
        while not self._closed:
            try:
                raw = self.read_message()
            except ToolFailed:
                self.close()
                return
            if raw is None:
                if self.expired():
                    self.close()
                    return
                continue
            message = self.parse(raw)
            if message is None:
                continue
            yield from self.decode(message)

    def send(self, chunk: AudioChunk) -> None:
        """Send one chunk to the vendor."""
        if self._closed:
            raise Refused('The voice session is closed')
        payload = self.encode(chunk)
        if payload is None:
            return
        self.send_message(payload)

    def close(self) -> None:
        """Close the session. Safe to call twice."""
        if self._closed:
            return
        self._closed = True
        try:
            self.connection.close()
        except ToolFailed as exc:
            self._last_error = str(exc)

    # --------------------------------------------------------------- wire shape
    def send_setup(self) -> None:
        """Send the setup message. Overridden by every provider."""
        raise NotImplementedError('Every session sends its own setup message')

    def encode(self, chunk: AudioChunk) -> dict[str, Any] | None:
        """Turn one outgoing chunk into a wire message."""
        raise NotImplementedError('Every session encodes its own chunks')

    def decode(self, message: Mapping[str, Any]) -> list[AudioChunk]:
        """Turn one incoming message into chunks."""
        raise NotImplementedError('Every session decodes its own messages')

    # ------------------------------------------------------------------ helpers
    def next_chunk(self, kind: Any, **kwargs: Any) -> AudioChunk:
        """Build the next chunk of the stream."""
        chunk = AudioChunk(
            chunk_id=self._id_factory(),
            seq=self._seq,
            kind=kind,
            timestamp=self._clock(),
            **kwargs,
        )
        self._seq += 1
        return chunk

    def send_message(self, payload: Mapping[str, Any]) -> None:
        """Send one JSON message."""
        text = json_dumps(payload)
        self.sent_messages.append(dict(payload))
        try:
            self.connection.send(text)
        except ToolFailed:
            raise
        except Exception as exc:
            raise ToolFailed(f'The voice session could not send a message: {exc}') from exc

    def read_message(self) -> str | None:
        """Read one message.

        Returns None when nothing arrived before the timeout. A dead connection is
        reconnected a bounded number of times; when that fails the failure is
        raised, so the caller can end the stream instead of spinning.
        """
        while True:
            try:
                return self.connection.recv(timeout=self._recv_timeout)
            except TimeoutError:
                return None
            except ToolFailed:
                if not self.reconnect():
                    raise

    def parse(self, raw: str) -> Mapping[str, Any] | None:
        """Parse one message. A message that cannot be parsed is dropped."""
        try:
            message = json_loads(raw)
        except ValueError:
            return None
        if not isinstance(message, dict):
            return None
        return message

    def reconnect(self) -> bool:
        """Re-open the connection, a bounded number of times."""
        for attempt in range(1, self.transport.max_attempts + 1):
            try:
                connection = self.transport.connect_once()
            except ToolFailed:
                self.transport.sleep(self.transport.retry_backoff_seconds * attempt)
                continue
            self.connection = connection
            self.send_setup()
            return True
        return False

    def expired(self) -> bool:
        """True when the session ran for as long as the spec allows."""
        return (self._clock() - self._started_at) >= self._max_duration


def json_dumps(payload: Mapping[str, Any]) -> str:
    """Serialise one message."""
    module = runtime_module('json', purpose='the voice transport wire format')
    return module.dumps(payload)


def json_loads(raw: str) -> Any:
    """Parse one message."""
    module = runtime_module('json', purpose='the voice transport wire format')
    return module.loads(raw)


def base64_encode(payload: bytes) -> str:
    """Encode binary audio for the wire."""
    module = runtime_module('base64', purpose='the voice transport wire format')
    return module.b64encode(payload).decode('ascii')


def base64_decode(payload: str) -> bytes:
    """Decode binary audio from the wire."""
    module = runtime_module('base64', purpose='the voice transport wire format')
    return module.b64decode(payload)
