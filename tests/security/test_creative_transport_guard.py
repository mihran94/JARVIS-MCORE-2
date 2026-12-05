"""The creative transports are unreachable by default and never accept an unverified artifact.

These tests are the security argument for the transports: with the default wiring
no socket is opened, no credential is read, and an artifact that does not verify is
never handed to the pipeline.
"""

from __future__ import annotations

import base64
import socket
from pathlib import Path

import httpx
import pytest

from jarvis.core.errors import BudgetExceeded, Refused, UnsafePath, VerificationFailed
from jarvis.creative.models import RenderedPrompt
from jarvis.creative.png import encode_png
from jarvis.creative.providers import ImageRequest, MusicRequest, SfxRequest, VideoRequest, VoiceRequest
from jarvis.creative.studio import build_creative_studio
from jarvis.creative.transports import ImageTransport
from jarvis.creative.transports import base as transport_base

#: A credential that must never show up in a report or in a repr.
SECRET = 'a-very-secret-credential'


class FakeResponse:
    """A response the transport can read, without a socket."""

    def __init__(self, status_code: int = 200, *, headers=None, body=None) -> None:
        self.status_code = status_code
        self.headers = dict(headers or {})
        self.content = b''
        self._body = body

    def json(self):
        return self._body


class FakeClient:
    """An HTTP client that answers from a script and records every request."""

    def __init__(self, *responses: FakeResponse) -> None:
        self.responses = list(responses)
        self.requests: list[dict] = []

    def post(self, url, *, headers=None, json=None, params=None):
        self.requests.append({'method': 'POST', 'url': url})
        return self.responses.pop(0)

    def get(self, url, *, headers=None, params=None):
        self.requests.append({'method': 'GET', 'url': url})
        return self.responses.pop(0)


def png_bytes(width: int = 64, height: int = 48) -> bytes:
    pixels = bytes([(index * 11) % 256 for index in range(width * height * 3)])
    return encode_png(width, height, pixels)


def wav_bytes(seconds: float = 0.5) -> bytes:
    from jarvis.creative.wav import FIXTURE_SAMPLE_RATE, deterministic_samples, encode_wav

    frames = int(seconds * FIXTURE_SAMPLE_RATE)
    samples = deterministic_samples(b'jarvis-transport', frames=frames, sample_rate=FIXTURE_SAMPLE_RATE)
    return encode_wav(samples, sample_rate=FIXTURE_SAMPLE_RATE)


def json_media(data: bytes, **meta) -> FakeResponse:
    body = {'base64': base64.b64encode(data).decode('ascii'), **meta}
    return FakeResponse(200, headers={'content-type': 'application/json'}, body=body)


def prompt(text: str = 'a workshop at dawn') -> RenderedPrompt:
    return RenderedPrompt(text=text, tokens=(text,), char_count=len(text))


def no_socket(monkeypatch):
    """Make every attempt to open a socket fail loudly."""

    def explode(*args, **kwargs):
        raise AssertionError('a socket was opened')

    monkeypatch.setattr(socket, 'socket', explode)
    monkeypatch.setattr(socket, 'create_connection', explode)
    monkeypatch.setattr(httpx.Client, 'send', explode)


def test_the_transport_package_holds_no_socket_code():
    package = Path(transport_base.__file__).parent
    for module in sorted(package.glob('*.py')):
        source = module.read_text(encoding='utf-8')
        for forbidden in ('import socket', 'from socket', 'socket.socket', 'urlopen'):
            assert forbidden not in source, f'{module.name} must not use {forbidden}'


def test_no_socket_is_opened_with_the_default_wiring(tmp_path, monkeypatch):
    no_socket(monkeypatch)
    studio = build_creative_studio(workspace=tmp_path / 'studio')
    report = studio.capability_report()
    assert report['capabilities']['image_generation']['status'] == 'fixture'
    for provider_id in ('transport-image', 'transport-video', 'transport-voice', 'transport-music', 'transport-sfx'):
        provider = studio.provider(provider_id)
        assert provider.capability_status().status == 'not_authorised'
        assert provider._client is None
        assert provider.usage().requests == 0


def test_every_default_transport_refuses_without_opening_a_socket(tmp_path, monkeypatch):
    no_socket(monkeypatch)
    studio = build_creative_studio(workspace=tmp_path / 'studio')
    with pytest.raises(Refused):
        studio.provider('transport-image').generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    with pytest.raises(Refused):
        studio.provider('transport-video').generate_video(
            VideoRequest(prompt=prompt(), filename='clip'),
            out_dir=tmp_path / 'video',
        )
    with pytest.raises(Refused):
        studio.provider('transport-voice').generate_voice(
            VoiceRequest(text='one two three', filename='voice'),
            out_dir=tmp_path / 'audio',
        )
    with pytest.raises(Refused):
        studio.provider('transport-music').generate_music(
            MusicRequest(mood='calm', filename='bed'),
            out_dir=tmp_path / 'audio',
        )
    with pytest.raises(Refused):
        studio.provider('transport-sfx').generate_sfx(
            SfxRequest(effect='door slam', filename='slam'),
            out_dir=tmp_path / 'audio',
        )
    assert not (tmp_path / 'images').exists()
    assert not (tmp_path / 'video').exists()
    assert not (tmp_path / 'audio').exists()


def test_an_authorised_transport_still_opens_no_socket_without_a_credential(tmp_path, monkeypatch):
    no_socket(monkeypatch)
    client = FakeClient(json_media(png_bytes()))
    provider = ImageTransport(authorised=True, client_factory=lambda: client)
    with pytest.raises(Refused):
        provider.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert client.requests == []


def test_no_artifact_is_accepted_without_verification(tmp_path, monkeypatch):
    client = FakeClient(json_media(png_bytes()))
    provider = ImageTransport(
        credential=SECRET,
        authorised=True,
        client_factory=lambda: client,
    )

    def failing_verification(artifact, **kwargs):
        from jarvis.creative.models import VerificationCheck, VerificationReport

        return VerificationReport(
            artifact_id=artifact.artifact_id,
            ok=False,
            checks=(VerificationCheck(name='forced', ok=False, detail='the verification failed'),),
            observed_at=0.0,
        )

    monkeypatch.setattr(transport_base, 'verify_artifact', failing_verification)
    with pytest.raises(VerificationFailed):
        provider.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert not (tmp_path / 'images' / 'hero.png').exists()


def test_a_provider_cannot_pass_off_a_different_media_type(tmp_path):
    client = FakeClient(json_media(wav_bytes()))
    provider = ImageTransport(
        credential=SECRET,
        authorised=True,
        client_factory=lambda: client,
    )
    with pytest.raises(VerificationFailed):
        provider.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert not (tmp_path / 'images' / 'hero.wav').exists()


def test_an_artifact_never_leaves_the_approved_root(tmp_path):
    client = FakeClient(json_media(png_bytes()))
    provider = ImageTransport(
        credential=SECRET,
        authorised=True,
        client_factory=lambda: client,
        allowed_root=tmp_path / 'approved',
    )
    with pytest.raises(UnsafePath):
        provider.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'elsewhere',
        )
    assert client.requests == []


def test_the_cost_ceiling_cannot_be_bypassed(tmp_path):
    client = FakeClient(json_media(png_bytes()), json_media(png_bytes()))
    provider = ImageTransport(
        credential=SECRET,
        authorised=True,
        client_factory=lambda: client,
        cost_ceiling=ImageTransport.unit_cost,
    )
    provider.generate_image(ImageRequest(prompt=prompt(), filename='one'), out_dir=tmp_path / 'images')
    with pytest.raises(BudgetExceeded):
        provider.generate_image(ImageRequest(prompt=prompt(), filename='two'), out_dir=tmp_path / 'images')
    assert len(client.requests) == 1


def test_the_credential_never_shows_up_in_a_report(tmp_path):
    client = FakeClient(json_media(png_bytes()))
    provider = ImageTransport(
        credential=SECRET,
        authorised=True,
        client_factory=lambda: client,
    )
    status = provider.capability_status()
    assert SECRET not in status.model_dump_json()
    assert SECRET not in repr(provider)
    studio = build_creative_studio(
        workspace=tmp_path / 'studio',
        providers={'transport-image': provider},
    )
    report = studio.capability_report()
    assert SECRET not in str(report)


def test_the_studio_refuses_an_unauthorised_transport(tmp_path):
    studio = build_creative_studio(workspace=tmp_path / 'studio')
    project = studio.create_project(_brief())
    with pytest.raises(Refused):
        studio.generate_shot_images(project.project_id, _storyboard(), provider_id='transport-image')
    assert not list((tmp_path / 'studio').rglob('*.png'))


def _brief():
    from jarvis.creative.models import CreativeBrief

    return CreativeBrief(topic='measuring developer time', target_duration_seconds=30.0)


def _storyboard():
    from jarvis.creative.models import CharacterSpec, ConsistencyRecord, LocationSpec

    consistency = ConsistencyRecord(
        characters={'ana': CharacterSpec(character_id='ana', name='Ana')},
        locations={'lab': LocationSpec(location_id='lab', name='The lab')},
    )
    from jarvis.creative.script import build_script, build_storyboard

    brief = _brief()
    return build_storyboard(build_script(brief), consistency)
