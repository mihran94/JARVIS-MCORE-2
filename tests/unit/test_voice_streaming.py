"""Typed chunk streams and the deterministic fixtures behind them."""

from __future__ import annotations

import pytest

from jarvis.core.errors import ValidationFailed
from jarvis.voice.models import ChunkKind
from jarvis.voice.streaming import (
    ChunkStream,
    FixtureTransport,
    TranscriptAssembler,
    build_fixture_chunks,
    transcript_text,
)


@pytest.fixture
def chunks():
    return build_fixture_chunks(text='hello jarvis', frames=3)


def test_the_fixture_produces_the_three_kinds_of_chunk_in_order(chunks):
    kinds = [chunk.kind for chunk in chunks]
    assert kinds == [
        ChunkKind.AUDIO_IN,
        ChunkKind.AUDIO_IN,
        ChunkKind.AUDIO_IN,
        ChunkKind.TRANSCRIPT,
        ChunkKind.TRANSCRIPT,
        ChunkKind.AUDIO_OUT,
        ChunkKind.AUDIO_OUT,
        ChunkKind.AUDIO_OUT,
    ]


def test_the_sequence_numbers_are_ordered(chunks):
    assert [chunk.seq for chunk in chunks] == list(range(len(chunks)))


def test_the_fixture_is_deterministic():
    first = build_fixture_chunks(text='hello jarvis', id_factory=lambda: 'chn')
    second = build_fixture_chunks(text='hello jarvis', id_factory=lambda: 'chn')
    assert [chunk.model_dump() for chunk in first] == [chunk.model_dump() for chunk in second]


def test_the_stream_yields_the_chunks_once(chunks):
    stream = ChunkStream(chunks)
    assert len(list(stream)) == len(chunks)
    assert list(stream) == []


def test_the_stream_takes_a_bounded_number_of_chunks(chunks):
    stream = ChunkStream(chunks)
    taken = stream.take(3)
    assert len(taken) == 3
    assert len(stream.drain()) == len(chunks) - 3


def test_the_stream_filters_by_kind(chunks):
    stream = ChunkStream(chunks)
    transcripts = stream.filter(ChunkKind.TRANSCRIPT)
    assert len(transcripts) == 2
    assert transcripts[-1].final is True
    assert transcripts[-1].text == 'hello jarvis'


def test_the_stream_refuses_a_negative_count(chunks):
    with pytest.raises(ValidationFailed):
        ChunkStream(chunks).take(-1)


def test_the_assembler_keeps_the_partial_text_until_the_final_delta(chunks):
    assembler = TranscriptAssembler(session_id='ses_1')
    assert assembler.feed(chunks[0]) is None
    partial = assembler.feed(chunks[3])
    assert partial.text == 'hello '
    assert partial.is_final is False
    assert assembler.text == 'hello '
    assert assembler.is_final is False
    final = assembler.feed(chunks[4])
    assert final.text == 'hello jarvis'
    assert final.is_final is True
    assert assembler.text == 'hello jarvis'
    assert assembler.is_final is True


def test_the_assembler_can_be_reset():
    assembler = TranscriptAssembler(session_id='ses_1')
    assembler.feed(build_fixture_chunks(text='hello')[3])
    assembler.reset()
    assert assembler.text == ''
    assert assembler.is_final is False


def test_the_transcript_of_a_delta_sequence_keeps_the_last_final_segment(chunks):
    assembler = TranscriptAssembler(session_id='ses_1')
    deltas = [assembler.feed(chunk) for chunk in chunks if chunk.kind == ChunkKind.TRANSCRIPT]
    assert transcript_text(deltas) == 'hello jarvis'


def test_the_transport_records_what_was_sent(chunks):
    transport = FixtureTransport(chunks)
    session = transport.open(spec=None)
    assert transport.opened == 1
    sent = chunks[0]
    session.send(sent)
    assert transport.sent == [sent]


def test_sending_on_a_closed_session_is_refused(chunks):
    transport = FixtureTransport(chunks)
    session = transport.open(spec=None)
    session.close()
    session.close()
    assert transport.closed == 1
    with pytest.raises(ValidationFailed):
        session.send(chunks[0])
