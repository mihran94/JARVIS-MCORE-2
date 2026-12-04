"""The remote creative transports generate real, verified artifacts - and only when authorised."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from jarvis.core.errors import BudgetExceeded, Refused, ToolFailed, UnsafePath, VerificationFailed
from jarvis.core.hashing import digest_bytes
from jarvis.creative.models import MediaKind, RenderedPrompt
from jarvis.creative.png import encode_png
from jarvis.creative.providers import ImageRequest, MusicRequest, SfxRequest, VideoRequest, VoiceRequest
from jarvis.creative.transports import (
    ImageTransport,
    MusicTransport,
    SfxTransport,
    VideoTransport,
    VoiceTransport,
    build_transports,
    default_transports,
)
from jarvis.creative.wav import FIXTURE_SAMPLE_RATE, deterministic_samples, encode_wav

#: A byte string that carries the Matroska header, used as a stand-in video payload.
FAKE_WEBM = b'\x1a\x45\xdf\xa3' + b'jarvis-transport-fixture'


class FakeResponse:
    """A response the transport can read, without a socket."""

    def __init__(self, status_code: int = 200, *, headers=None, content: bytes = b'', body=None) -> None:
        self.status_code = status_code
        self.headers = dict(headers or {})
        self.content = content
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError('this response carries no JSON')
        return self._body


class FakeClient:
    """An HTTP client that answers from a script and records every request."""

    def __init__(self, *responses: FakeResponse) -> None:
        self.responses = list(responses)
        self.requests: list[dict] = []

    def post(self, url, *, headers=None, json=None, params=None):
        self.requests.append({'method': 'POST', 'url': url, 'headers': headers, 'json': json, 'params': params})
        return self._next()

    def get(self, url, *, headers=None, params=None):
        self.requests.append({'method': 'GET', 'url': url, 'headers': headers, 'params': params})
        return self._next()

    def _next(self) -> FakeResponse:
        if not self.responses:
            raise AssertionError('the transport sent more requests than the test scripted')
        return self.responses.pop(0)


def png_bytes(width: int = 64, height: int = 48) -> bytes:
    """A real PNG of the given size."""
    pixels = bytes([(index * 11) % 256 for index in range(width * height * 3)])
    return encode_png(width, height, pixels)


def wav_bytes(seconds: float = 0.5) -> bytes:
    """A real RIFF/WAVE stream."""
    frames = int(seconds * FIXTURE_SAMPLE_RATE)
    samples = deterministic_samples(b'jarvis-transport', frames=frames, sample_rate=FIXTURE_SAMPLE_RATE)
    return encode_wav(samples, sample_rate=FIXTURE_SAMPLE_RATE)


def prompt(text: str = 'a workshop at dawn') -> RenderedPrompt:
    return RenderedPrompt(text=text, tokens=(text,), char_count=len(text), spec_digest='digest')


def fixed_clock() -> float:
    return 1_700_000_000.0


def json_media(data: bytes, **meta) -> FakeResponse:
    """A response that carries base64 media and metadata."""
    body = {'base64': base64.b64encode(data).decode('ascii'), **meta}
    return FakeResponse(200, headers={'content-type': 'application/json'}, body=body)


def transport(client: FakeClient, **kwargs) -> ImageTransport:
    """An authorised image transport that talks to a fake client."""
    options = {
        'credential': 'a-credential-for-the-test',
        'authorised': True,
        'client_factory': lambda: client,
        'clock': fixed_clock,
    }
    options.update(kwargs)
    return ImageTransport(**options)


def test_an_image_is_generated_and_verified(tmp_path):
    client = FakeClient(json_media(png_bytes(), width=64, height=48))
    artifact = transport(client).generate_image(
        ImageRequest(prompt=prompt(), filename='hero', width=64, height=48),
        out_dir=tmp_path / 'images',
    )
    data = (tmp_path / 'images' / 'hero.png').read_bytes()
    assert artifact.kind is MediaKind.IMAGE
    assert artifact.byte_length == len(data)
    assert artifact.checksum == digest_bytes(data)
    assert artifact.probe.container == 'png'
    assert artifact.probe.width == 64
    assert artifact.probe.height == 48
    assert artifact.probe.real_media is True
    assert client.requests[0]['json']['prompt'] == 'a workshop at dawn'


def test_the_transport_refuses_without_a_credential(tmp_path):
    client = FakeClient(json_media(png_bytes()))
    unauthorised = ImageTransport(client_factory=lambda: client)
    status = unauthorised.capability_status()
    assert status.status == 'not_authorised'
    assert status.available is False
    with pytest.raises(Refused, match='not_authorised'):
        unauthorised.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert client.requests == []
    assert not (tmp_path / 'images').exists()


def test_the_transport_refuses_without_the_authorisation_flag(tmp_path):
    client = FakeClient(json_media(png_bytes()))
    unauthorised = ImageTransport(credential='a-credential-for-the-test', client_factory=lambda: client)
    assert unauthorised.capability_status().status == 'not_authorised'
    with pytest.raises(Refused, match='not_authorised'):
        unauthorised.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert client.requests == []


def test_the_cost_ceiling_refuses_before_the_request(tmp_path):
    client = FakeClient(json_media(png_bytes()))
    bounded = transport(client, cost_ceiling=0.01)
    with pytest.raises(BudgetExceeded):
        bounded.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert client.requests == []
    assert bounded.usage().requests == 0


def test_the_usage_is_recorded(tmp_path):
    client = FakeClient(json_media(png_bytes()))
    bounded = transport(client, cost_ceiling=1.0)
    bounded.generate_image(
        ImageRequest(prompt=prompt(), filename='hero'),
        out_dir=tmp_path / 'images',
    )
    usage = bounded.usage()
    assert usage.requests == 1
    assert usage.cost == pytest.approx(bounded.unit_cost)
    assert usage.bytes_received == len(png_bytes())
    assert usage.last_used_at == fixed_clock()


def test_a_second_generation_is_charged_against_the_ceiling(tmp_path):
    client = FakeClient(json_media(png_bytes()), json_media(png_bytes()))
    ceiling = ImageTransport.unit_cost * 1.5
    bounded = transport(client, cost_ceiling=ceiling)
    bounded.generate_image(ImageRequest(prompt=prompt(), filename='one'), out_dir=tmp_path / 'images')
    with pytest.raises(BudgetExceeded):
        bounded.generate_image(ImageRequest(prompt=prompt(), filename='two'), out_dir=tmp_path / 'images')
    assert ceiling > 0
    assert len(client.requests) == 1


def test_bytes_that_are_not_media_are_refused(tmp_path):
    client = FakeClient(json_media(b'<html>the provider refused</html>'))
    with pytest.raises(VerificationFailed):
        transport(client).generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    written = list((tmp_path / 'images').rglob('*')) if (tmp_path / 'images').exists() else []
    assert written == []


def test_a_provider_that_returns_the_wrong_media_is_refused(tmp_path):
    client = FakeClient(json_media(wav_bytes()))
    with pytest.raises(VerificationFailed):
        transport(client).generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert not (tmp_path / 'images' / 'hero.wav').exists()


def test_a_provider_that_contradicts_itself_is_refused(tmp_path):
    client = FakeClient(json_media(png_bytes(64, 48), width=999, height=999))
    with pytest.raises(VerificationFailed):
        transport(client).generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )
    assert not (tmp_path / 'images' / 'hero.png').exists()


def test_a_raw_binary_response_is_accepted(tmp_path):
    client = FakeClient(FakeResponse(200, headers={'content-type': 'image/png'}, content=png_bytes()))
    artifact = transport(client).generate_image(
        ImageRequest(prompt=prompt(), filename='hero'),
        out_dir=tmp_path / 'images',
    )
    assert artifact.byte_length == len(png_bytes())
    assert (tmp_path / 'images' / 'hero.png').exists()


def test_a_pending_job_is_polled_until_it_is_ready(tmp_path):
    client = FakeClient(
        FakeResponse(202, headers={'content-type': 'application/json'}, body={'poll_url': 'https://gateway/jobs/1'}),
        FakeResponse(
            200,
            headers={'content-type': 'application/json'},
            body={'status': 'ready', 'base64': base64.b64encode(png_bytes()).decode('ascii')},
        ),
    )
    pending = transport(client, sleep=lambda _seconds: None)
    artifact = pending.generate_image(
        ImageRequest(prompt=prompt(), filename='hero'),
        out_dir=tmp_path / 'images',
    )
    assert artifact.byte_length == len(png_bytes())
    assert [request['method'] for request in client.requests] == ['POST', 'GET']


def test_a_failed_job_is_refused(tmp_path):
    client = FakeClient(
        FakeResponse(202, headers={'content-type': 'application/json'}, body={'poll_url': 'https://gateway/jobs/1'}),
        FakeResponse(
            200,
            headers={'content-type': 'application/json'},
            body={'status': 'failed', 'detail': 'the model refused the prompt'},
        ),
    )
    pending = transport(client, sleep=lambda _seconds: None)
    with pytest.raises(ToolFailed):
        pending.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )


def test_an_http_failure_is_refused(tmp_path):
    client = FakeClient(FakeResponse(500, headers={'content-type': 'application/json'}, body={}))
    with pytest.raises(ToolFailed):
        transport(client).generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'images',
        )


def test_a_voiceover_is_generated_and_verified(tmp_path):
    client = FakeClient(json_media(wav_bytes(), sample_rate=FIXTURE_SAMPLE_RATE))
    voice = VoiceTransport(
        credential='a-credential-for-the-test',
        authorised=True,
        client_factory=lambda: client,
        clock=fixed_clock,
    )
    artifact = voice.generate_voice(
        VoiceRequest(text='one two three', filename='voice'),
        out_dir=tmp_path / 'audio',
    )
    data = (tmp_path / 'audio' / 'voice.wav').read_bytes()
    assert artifact.kind is MediaKind.AUDIO
    assert artifact.checksum == digest_bytes(data)
    assert artifact.probe.container == 'wav'
    assert artifact.probe.sample_rate == FIXTURE_SAMPLE_RATE


def test_a_video_is_generated_and_verified(tmp_path):
    client = FakeClient(json_media(FAKE_WEBM))
    video = VideoTransport(
        credential='a-credential-for-the-test',
        authorised=True,
        client_factory=lambda: client,
        clock=fixed_clock,
    )
    artifact = video.generate_video(
        VideoRequest(prompt=prompt(), filename='clip', duration_seconds=2.0),
        out_dir=tmp_path / 'video',
    )
    assert artifact.kind is MediaKind.VIDEO
    assert artifact.probe.container == 'matroska'
    assert (tmp_path / 'video' / 'clip.mkv').exists()


def test_a_music_bed_is_generated_and_verified(tmp_path):
    client = FakeClient(json_media(wav_bytes()))
    music = MusicTransport(
        credential='a-credential-for-the-test',
        authorised=True,
        client_factory=lambda: client,
        clock=fixed_clock,
    )
    artifact = music.generate_music(
        MusicRequest(mood='calm', filename='bed'),
        out_dir=tmp_path / 'audio',
    )
    assert artifact.kind is MediaKind.AUDIO
    assert artifact.provenance.provider_id == 'transport-music'


def test_a_sound_effect_is_generated_and_verified(tmp_path):
    client = FakeClient(json_media(wav_bytes()))
    sfx = SfxTransport(
        credential='a-credential-for-the-test',
        authorised=True,
        client_factory=lambda: client,
        clock=fixed_clock,
    )
    artifact = sfx.generate_sfx(
        SfxRequest(effect='door slam', filename='slam'),
        out_dir=tmp_path / 'audio',
    )
    assert artifact.kind is MediaKind.AUDIO
    assert artifact.provenance.provider_id == 'transport-sfx'


def test_an_artifact_never_leaves_the_approved_root(tmp_path):
    client = FakeClient(json_media(png_bytes()))
    bounded = transport(client, allowed_root=tmp_path / 'approved')
    with pytest.raises(UnsafePath):
        bounded.generate_image(
            ImageRequest(prompt=prompt(), filename='hero'),
            out_dir=tmp_path / 'elsewhere',
        )
    assert client.requests == []


def test_the_default_transports_are_registered_and_unauthorised():
    transports = default_transports()
    assert set(transports) == {
        'transport-image',
        'transport-video',
        'transport-voice',
        'transport-music',
        'transport-sfx',
    }
    for provider in transports.values():
        status = provider.capability_status()
        assert status.status == 'not_authorised'
        assert status.available is False


def test_the_deployment_wires_the_transports_once():
    transports = build_transports(
        credential='a-credential-for-the-test',
        authorised=True,
        endpoint='https://gateway.example/v1/media',
    )
    assert len(transports) == 5
    for provider in transports.values():
        assert provider.capability_status().status == 'ready'
        assert provider.endpoint == 'https://gateway.example/v1/media'


def test_a_repr_never_leaks_the_credential():
    secret = 'a-very-secret-credential'
    provider = ImageTransport(credential=secret, authorised=True)
    assert secret not in repr(provider)


def test_the_studio_registers_the_transports_it_is_given(tmp_path):
    from jarvis.creative.studio import build_creative_studio

    transports = build_transports(credential='a-credential-for-the-test', authorised=True)
    studio = build_creative_studio(workspace=tmp_path / 'studio', transports=transports)
    assert studio.provider('transport-image').capability_status().status == 'ready'
    assert studio.provider('fixture-image') is not None


def test_the_studio_generates_an_image_through_a_transport(tmp_path):
    from jarvis.creative.studio import build_creative_studio

    client = FakeClient(*[json_media(png_bytes(), width=64, height=48) for _ in range(32)])
    transports = {
        'transport-image': ImageTransport(
            credential='a-credential-for-the-test',
            authorised=True,
            client_factory=lambda: client,
        )
    }
    studio = build_creative_studio(workspace=tmp_path / 'studio', transports=transports)
    project = studio.create_project(_brief())
    storyboard = _storyboard()
    artifacts = studio.generate_shot_images(project.project_id, storyboard, provider_id='transport-image')
    assert artifacts
    for artifact in artifacts:
        assert artifact.kind is MediaKind.IMAGE
        assert artifact.path.startswith(str(tmp_path / 'studio'))
        assert artifact.byte_length == len(png_bytes())
        assert artifact.checksum == digest_bytes(Path(artifact.path).read_bytes())
    assert client.requests


def _brief():
    from jarvis.creative.models import CreativeBrief

    return CreativeBrief(topic='measuring developer time', target_duration_seconds=30.0)


def _storyboard():
    from jarvis.creative.models import CharacterSpec, ConsistencyRecord, LocationSpec
    from jarvis.creative.script import build_script, build_storyboard

    consistency = ConsistencyRecord(
        characters={'ana': CharacterSpec(character_id='ana', name='Ana')},
        locations={'lab': LocationSpec(location_id='lab', name='The lab')},
    )
    return build_storyboard(build_script(_brief()), consistency)


def test_recovery_a_generation_works_after_a_refusal(tmp_path):
    client = FakeClient(json_media(png_bytes()))
    unauthorised = ImageTransport(client_factory=lambda: client)
    with pytest.raises(Refused):
        unauthorised.generate_image(ImageRequest(prompt=prompt(), filename='hero'), out_dir=tmp_path / 'images')
    authorised = transport(client)
    artifact = authorised.generate_image(
        ImageRequest(prompt=prompt(), filename='hero'),
        out_dir=tmp_path / 'images',
    )
    assert artifact.byte_length == len(png_bytes())
    assert Path(artifact.path).exists()
