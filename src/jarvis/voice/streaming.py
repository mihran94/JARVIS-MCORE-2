"""Typed chunk streams and the deterministic fixtures that drive them.

Audio in, audio out and transcript deltas are all :class:`jarvis.voice.models.AudioChunk`
values on one ordered stream. Nothing here touches a device or a network: a fixture
supplies the chunks, and a stream only moves them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence

from ..core.errors import ValidationFailed
from .models import AudioChunk, ChunkKind, TranscriptDelta, VoiceSessionSpec


class ChunkStream:
    """An ordered, single-pass stream of chunks.

    The stream is exhausted once. :meth:`take` pulls a bounded number of chunks and
    :meth:`drain` collects whatever is left.
    """

    def __init__(self, chunks: Iterable[AudioChunk], *, name: str = 'stream'):
        self.name = name
        self._chunks = iter(chunks)
        self._closed = False

    def __iter__(self) -> Iterator[AudioChunk]:
        yield from self._chunks

    def take(self, count: int) -> list[AudioChunk]:
        """Up to `count` chunks; fewer when the stream ends first."""
        if count < 0:
            raise ValidationFailed('take() needs a non-negative count')
        taken: list[AudioChunk] = []
        for _ in range(count):
            chunk = next(self._chunks, None)
            if chunk is None:
                break
            taken.append(chunk)
        return taken

    def drain(self) -> list[AudioChunk]:
        """Every remaining chunk."""
        return list(self._chunks)

    def filter(self, kind: ChunkKind) -> list[AudioChunk]:
        """Every remaining chunk of one kind."""
        return [chunk for chunk in self.drain() if chunk.kind == kind]

    def close(self) -> None:
        """Close the stream. Safe to call twice."""
        self._closed = True

    @property
    def closed(self) -> bool:
        return self._closed


class FixtureTransport:
    """A transport that replays a fixed list of chunks.

    This is the only backend the tests use. It records what was sent to it, so a test
    can assert exactly what the voice stack transmitted.
    """

    def __init__(self, chunks: Sequence[AudioChunk] = (), *, name: str = 'fixture'):
        self.name = name
        self.chunks: tuple[AudioChunk, ...] = tuple(chunks)
        self.sent: list[AudioChunk] = []
        self.opened = 0
        self.closed = 0

    def open(self, spec: VoiceSessionSpec | None = None) -> FixtureTransportSession:
        """Open a session that replays this transport's chunks."""
        self.opened += 1
        return FixtureTransportSession(self, spec)


class FixtureTransportSession:
    """One session of a :class:`FixtureTransport`."""

    def __init__(self, transport: FixtureTransport, spec: VoiceSessionSpec | None = None):
        self.transport = transport
        self.spec = spec
        self.closed = False

    def receive(self) -> Iterator[AudioChunk]:
        """Replay the fixture chunks in order."""
        yield from self.transport.chunks

    def send(self, chunk: AudioChunk) -> None:
        """Record one outgoing chunk."""
        if self.closed:
            raise ValidationFailed('Cannot send on a closed voice session')
        self.transport.sent.append(chunk)

    def close(self) -> None:
        """Close the session. Safe to call twice."""
        if not self.closed:
            self.closed = True
            self.transport.closed += 1


def build_fixture_chunks(
    *,
    text: str = 'hello jarvis',
    frames: int = 3,
    sample_rate: int = 16000,
    start_at: float = 0.0,
    frame_ms: int = 20,
    id_factory: Callable[[], str] | None = None,
) -> list[AudioChunk]:
    """Build a deterministic chunk sequence: audio in, transcript deltas, audio out.

    The sequence is fixed: `frames` audio-in chunks, one partial and one final
    transcript chunk, then `frames` audio-out chunks.
    """
    factory = id_factory or (lambda: 'chn_fixture')
    chunks: list[AudioChunk] = []
    seq = 0
    for index in range(frames):
        chunks.append(
            AudioChunk(
                chunk_id=factory(),
                seq=seq,
                kind=ChunkKind.AUDIO_IN,
                timestamp=start_at + index * frame_ms / 1000.0,
                payload=bytes([(index + 1) % 256]) * 32,
                sample_rate=sample_rate,
            )
        )
        seq += 1
    half = max(1, len(text) // 2)
    chunks.append(
        AudioChunk(
            chunk_id=factory(),
            seq=seq,
            kind=ChunkKind.TRANSCRIPT,
            timestamp=start_at + frames * frame_ms / 1000.0,
            text=text[:half],
            final=False,
        )
    )
    seq += 1
    chunks.append(
        AudioChunk(
            chunk_id=factory(),
            seq=seq,
            kind=ChunkKind.TRANSCRIPT,
            timestamp=start_at + frames * frame_ms / 1000.0,
            text=text,
            final=True,
        )
    )
    seq += 1
    for index in range(frames):
        chunks.append(
            AudioChunk(
                chunk_id=factory(),
                seq=seq,
                kind=ChunkKind.AUDIO_OUT,
                timestamp=start_at + (frames + index + 1) * frame_ms / 1000.0,
                payload=bytes([(index + 64) % 256]) * 32,
                sample_rate=sample_rate,
            )
        )
        seq += 1
    return chunks


class TranscriptAssembler:
    """Turns transcript chunks into ordered transcript deltas.

    The assembler keeps the partial text of the open segment and replaces it when a
    final delta arrives, so the text is always the best known transcript of the
    current utterance.
    """

    def __init__(self, *, session_id: str, id_factory: Callable[[], str] | None = None):
        self.session_id = session_id
        self._id_factory = id_factory or (lambda: 'trn_fixture')
        self._partial = ''
        self._final = ''

    def feed(self, chunk: AudioChunk) -> TranscriptDelta | None:
        """Turn one chunk into a delta. Non-transcript chunks produce nothing."""
        if chunk.kind != ChunkKind.TRANSCRIPT:
            return None
        text = chunk.text or ''
        if chunk.final:
            self._final = text
            self._partial = ''
        else:
            self._partial = text
        return TranscriptDelta(
            delta_id=self._id_factory(),
            session_id=self.session_id,
            text=text,
            is_final=chunk.final,
            timestamp=chunk.timestamp,
        )

    @property
    def text(self) -> str:
        """The best known transcript: the final one when there is one."""
        return self._final or self._partial

    @property
    def is_final(self) -> bool:
        return bool(self._final)

    def reset(self) -> None:
        """Forget the current utterance."""
        self._partial = ''
        self._final = ''


def transcript_text(deltas: Iterable[TranscriptDelta]) -> str:
    """Join deltas into one transcript, keeping only the last final segment."""
    parts: list[str] = []
    for delta in deltas:
        if delta.is_final or not parts:
            parts = [delta.text]
        else:
            parts[-1] = delta.text
    return ''.join(parts)
