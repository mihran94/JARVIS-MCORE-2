"""Voiceover, music and sound effects: fixtures work, the optional ones are disabled."""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused
from jarvis.creative.audio import generate_music, generate_sound_effect, generate_voiceover
from jarvis.creative.providers import (
    FixtureMusicProvider,
    FixtureSfxProvider,
    FixtureVoiceProvider,
    MusicRequest,
    RemoteCreativeProvider,
    SfxRequest,
    VoiceRequest,
)
from jarvis.creative.wav import read_wav_header


def test_the_voiceover_writes_a_real_wave_file(tmp_path):
    artifact = generate_voiceover(
        VoiceRequest(text='one two three four five six seven eight', filename='voice'),
        FixtureVoiceProvider(),
        out_dir=tmp_path / 'audio',
    )
    data = (tmp_path / 'audio' / 'voice.wav').read_bytes()
    header = read_wav_header(data)
    assert header['sample_rate'] == 16000
    assert header['channels'] == 1
    assert artifact.byte_length == len(data)
    assert artifact.probe.duration_seconds > 0


def test_the_voiceover_is_deterministic(tmp_path):
    request = VoiceRequest(text='the same words every time', filename='voice')
    first = generate_voiceover(request, FixtureVoiceProvider(), out_dir=tmp_path / 'a')
    second = generate_voiceover(request, FixtureVoiceProvider(), out_dir=tmp_path / 'b')
    assert first.checksum == second.checksum


def test_the_voiceover_refuses_an_unavailable_adapter(tmp_path):
    with pytest.raises(Refused):
        generate_voiceover(
            VoiceRequest(text='words', filename='voice'),
            RemoteCreativeProvider('remote-voice', kind='voice'),
            out_dir=tmp_path / 'audio',
        )
    assert not (tmp_path / 'audio').exists()


def test_music_is_disabled_by_default(tmp_path):
    with pytest.raises(Refused) as caught:
        generate_music(
            MusicRequest(mood='calm', filename='bed'),
            FixtureMusicProvider(),
            out_dir=tmp_path / 'audio',
        )
    assert 'disabled by default' in str(caught.value)
    assert not (tmp_path / 'audio').exists()


def test_sound_effects_are_disabled_by_default(tmp_path):
    with pytest.raises(Refused) as caught:
        generate_sound_effect(
            SfxRequest(effect='door slam', filename='slam'),
            FixtureSfxProvider(),
            out_dir=tmp_path / 'audio',
        )
    assert 'disabled by default' in str(caught.value)
    assert not (tmp_path / 'audio').exists()


def test_music_works_when_it_is_enabled(tmp_path):
    artifact = generate_music(
        MusicRequest(mood='calm', filename='bed', duration_seconds=2.0),
        FixtureMusicProvider(),
        out_dir=tmp_path / 'audio',
        enabled=True,
    )
    assert (tmp_path / 'audio' / 'bed.wav').exists()
    assert artifact.probe.duration_seconds == 2.0


def test_sound_effects_work_when_they_are_enabled(tmp_path):
    artifact = generate_sound_effect(
        SfxRequest(effect='door slam', filename='slam', duration_seconds=1.0),
        FixtureSfxProvider(),
        out_dir=tmp_path / 'audio',
        enabled=True,
    )
    assert (tmp_path / 'audio' / 'slam.wav').exists()
    assert artifact.byte_length > 0


def test_an_unavailable_music_adapter_is_refused_even_when_enabled(tmp_path):
    with pytest.raises(Refused):
        generate_music(
            MusicRequest(mood='calm', filename='bed'),
            RemoteCreativeProvider('remote-music', kind='music'),
            out_dir=tmp_path / 'audio',
            enabled=True,
        )


def test_recovery_the_workflow_works_after_a_refusal(tmp_path):
    with pytest.raises(Refused):
        generate_music(
            MusicRequest(mood='calm', filename='bed'),
            FixtureMusicProvider(),
            out_dir=tmp_path / 'audio',
        )
    artifact = generate_music(
        MusicRequest(mood='calm', filename='bed'),
        FixtureMusicProvider(),
        out_dir=tmp_path / 'audio',
        enabled=True,
    )
    assert artifact.checksum
