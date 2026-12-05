"""Subtitles are generated from the script, validated and written as real files."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from test_creative_helpers import sample_brief

from jarvis.core.errors import ValidationFailed
from jarvis.creative.models import ScriptDocument
from jarvis.creative.script import build_script
from jarvis.creative.subtitles import (
    MAX_CUE_LINES,
    SubtitleCue,
    cues_from_script,
    render_srt,
    render_vtt,
    write_subtitles,
)


def test_the_cues_follow_the_script():
    script = build_script(sample_brief())
    cues = cues_from_script(script)
    assert len(cues) >= len(script.scenes)
    assert cues[0].start_seconds == 0.0
    assert cues[-1].end_seconds <= script.total_duration_seconds + 1.0


def test_the_cues_do_not_overlap():
    script = build_script(sample_brief())
    cues = cues_from_script(script)
    for previous, current in zip(cues, cues[1:], strict=False):
        assert current.start_seconds >= previous.end_seconds


def test_every_cue_carries_text_on_at_most_two_lines():
    script = build_script(sample_brief())
    for cue in cues_from_script(script):
        assert cue.text.strip()
        assert len(cue.text.splitlines()) <= MAX_CUE_LINES


def test_the_subrip_format_is_correct():
    script = build_script(sample_brief())
    text = render_srt(cues_from_script(script))
    assert text.startswith('1\n')
    assert ' --> ' in text
    assert ',' in text.split(' --> ')[0]


def test_the_webvtt_format_is_correct():
    script = build_script(sample_brief())
    text = render_vtt(cues_from_script(script))
    assert text.startswith('WEBVTT\n')
    assert ' --> ' in text


def test_the_subtitle_file_is_written_and_verified(tmp_path):
    script = build_script(sample_brief())
    artifact = write_subtitles(cues_from_script(script), tmp_path / 'subs.srt', fmt='srt')
    data = (tmp_path / 'subs.srt').read_bytes()
    assert artifact.byte_length == len(data)
    assert artifact.checksum
    assert artifact.kind == 'subtitle'


def test_an_unknown_format_is_refused(tmp_path):
    script = build_script(sample_brief())
    with pytest.raises(ValidationFailed):
        write_subtitles(cues_from_script(script), tmp_path / 'subs.txt', fmt='txt')


def test_an_existing_file_is_never_overwritten(tmp_path):
    script = build_script(sample_brief())
    target = tmp_path / 'subs.srt'
    target.write_text('existing', encoding='utf-8')
    with pytest.raises(ValidationFailed):
        write_subtitles(cues_from_script(script), target, fmt='srt')
    assert target.read_text(encoding='utf-8') == 'existing'


def test_overlapping_cues_are_refused():
    cues = (
        SubtitleCue(index=1, start_seconds=0.0, end_seconds=2.0, text='first'),
        SubtitleCue(index=2, start_seconds=1.0, end_seconds=3.0, text='second'),
    )
    with pytest.raises(ValidationFailed):
        render_srt(cues)


def test_a_cue_that_ends_before_it_starts_is_refused():
    cues = (SubtitleCue(index=1, start_seconds=2.0, end_seconds=1.0, text='backwards'),)
    with pytest.raises(ValidationFailed):
        render_srt(cues)


def test_a_cue_without_text_is_refused():
    with pytest.raises(ValidationError):
        SubtitleCue(index=1, start_seconds=0.0, end_seconds=1.0, text='')


def test_recovery_a_corrected_cue_renders():
    bad = (SubtitleCue(index=1, start_seconds=0.0, end_seconds=2.0, text='first'),)
    good = (
        SubtitleCue(index=1, start_seconds=0.0, end_seconds=2.0, text='first'),
        SubtitleCue(index=2, start_seconds=2.0, end_seconds=4.0, text='second'),
    )
    with pytest.raises(ValidationFailed):
        render_srt(bad + (SubtitleCue(index=2, start_seconds=1.0, end_seconds=2.0, text='overlap'),))
    assert 'second' in render_srt(good)


def test_a_script_without_scenes_produces_no_cues():
    script = ScriptDocument(script_id='scr_empty', title='empty', target_duration_seconds=10.0)
    assert cues_from_script(script) == ()
