"""The adapters write real bytes, and the remote ones refuse."""

from __future__ import annotations

import pytest

from jarvis.core.errors import Refused, UnsafePath
from jarvis.core.hashing import digest_bytes
from jarvis.creative.models import RenderedPrompt
from jarvis.creative.png import PNG_SIGNATURE, read_png_size
from jarvis.creative.providers import (
    VIDEO_MAGIC,
    FixtureImageProvider,
    FixtureVideoProvider,
    FixtureVoiceProvider,
    ImageRequest,
    RemoteCreativeProvider,
    VideoRequest,
    VoiceRequest,
)


def prompt(text: str = 'a workshop at dawn') -> RenderedPrompt:
    return RenderedPrompt(text=text, tokens=(text,), char_count=len(text), spec_digest='digest')


def test_the_image_fixture_writes_a_real_png(tmp_path):
    provider = FixtureImageProvider()
    artifact = provider.generate_image(
        ImageRequest(prompt=prompt(), filename='hero', width=64, height=48),
        out_dir=tmp_path / 'images',
    )
    data = (tmp_path / 'images' / 'hero.png').read_bytes()
    assert data.startswith(PNG_SIGNATURE)
    assert read_png_size(data) == (64, 48)
    assert artifact.byte_length == len(data)
    assert artifact.checksum == digest_bytes(data)
    assert artifact.probe.width == 64
    assert artifact.probe.height == 48
    assert artifact.probe.real_media is True


def test_the_image_fixture_is_deterministic(tmp_path):
    provider = FixtureImageProvider()
    request = ImageRequest(prompt=prompt(), filename='hero', width=64, height=48)
    first = provider.generate_image(request, out_dir=tmp_path / 'a')
    second = provider.generate_image(request, out_dir=tmp_path / 'b')
    assert first.checksum == second.checksum


def test_the_image_fixture_refuses_to_overwrite(tmp_path):
    provider = FixtureImageProvider()
    request = ImageRequest(prompt=prompt(), filename='hero', width=32, height=32)
    provider.generate_image(request, out_dir=tmp_path / 'images')
    with pytest.raises(UnsafePath):
        provider.generate_image(request, out_dir=tmp_path / 'images')


def test_the_video_fixture_writes_a_documented_container(tmp_path):
    provider = FixtureVideoProvider()
    artifact = provider.generate_video(
        VideoRequest(prompt=prompt(), filename='clip', duration_seconds=2.0, width=320, height=180),
        out_dir=tmp_path / 'video',
    )
    data = (tmp_path / 'video' / 'clip.jvid').read_bytes()
    assert data.startswith(VIDEO_MAGIC)
    assert artifact.checksum == digest_bytes(data)
    assert artifact.probe.real_media is False
    assert artifact.probe.duration_seconds == 2.0


def test_the_voice_fixture_writes_a_real_wave_file(tmp_path):
    provider = FixtureVoiceProvider()
    artifact = provider.generate_voice(
        VoiceRequest(text='one two three four five six', filename='voice'),
        out_dir=tmp_path / 'audio',
    )
    data = (tmp_path / 'audio' / 'voice.wav').read_bytes()
    assert data[0:4] == b'RIFF'
    assert data[8:12] == b'WAVE'
    assert artifact.checksum == digest_bytes(data)
    assert artifact.probe.sample_rate == 16000


def test_the_remote_adapter_reports_that_it_is_not_authorised():
    provider = RemoteCreativeProvider('remote-image', kind='image')
    status = provider.capability_status()
    assert status.status == 'not_authorised'
    assert status.available is False
    assert status.configured is False


def test_the_remote_adapter_refuses_every_call(tmp_path):
    provider = RemoteCreativeProvider('remote-image', kind='image')
    with pytest.raises(Refused):
        provider.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert not (tmp_path / 'images').exists()


def test_recovery_the_fixture_still_works_after_a_refusal(tmp_path):
    provider = RemoteCreativeProvider('remote-image', kind='image')
    with pytest.raises(Refused):
        provider.generate_image(ImageRequest(prompt=prompt(), filename='hero'), out_dir=tmp_path / 'images')
    artifact = FixtureImageProvider().generate_image(
        ImageRequest(prompt=prompt(), filename='hero', width=32, height=32),
        out_dir=tmp_path / 'images',
    )
    assert artifact.byte_length > 0
    assert (tmp_path / 'images' / 'hero.png').exists()
