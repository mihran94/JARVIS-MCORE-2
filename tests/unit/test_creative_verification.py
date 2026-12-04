"""Verification checks the bytes on disk and blocks the pipeline when they are wrong."""

from __future__ import annotations

import pytest

from jarvis.core.errors import VerificationFailed
from jarvis.creative.models import MediaArtifact, MediaKind, MediaProbe, ProvenanceRecord, RenderedPrompt
from jarvis.creative.providers import FixtureImageProvider, ImageRequest
from jarvis.creative.verification import verify_artifact, verify_artifacts


def image(tmp_path, name: str = 'hero') -> MediaArtifact:
    provider = FixtureImageProvider()
    prompt = RenderedPrompt(text='a workshop', tokens=('a workshop',), char_count=10)
    return provider.generate_image(
        ImageRequest(prompt=prompt, filename=name, width=64, height=48),
        out_dir=tmp_path / 'images',
    )


def test_a_good_artifact_verifies(tmp_path):
    artifact = image(tmp_path)
    report = verify_artifact(artifact)
    assert report.ok is True
    assert report.checks
    assert all(check.ok for check in report.checks)
    assert report.checksum == artifact.checksum
    assert report.byte_length == artifact.byte_length


def test_the_named_checks_are_recorded(tmp_path):
    report = verify_artifact(image(tmp_path))
    names = {check.name for check in report.checks}
    assert 'file_exists' in names
    assert 'checksum_matches' in names
    assert 'length_matches' in names
    assert 'png_header' in names


def test_a_tampered_file_fails_the_checksum(tmp_path):
    artifact = image(tmp_path)
    path = tmp_path / 'images' / 'hero.png'
    data = bytearray(path.read_bytes())
    data[-1] = (data[-1] + 1) % 256
    path.write_bytes(bytes(data))
    report = verify_artifact(artifact)
    assert report.ok is False
    assert 'checksum_matches' in {check.name for check in report.checks if not check.ok}


def test_a_missing_file_fails(tmp_path):
    artifact = image(tmp_path)
    (tmp_path / 'images' / 'hero.png').unlink()
    report = verify_artifact(artifact)
    assert report.ok is False
    assert 'file_exists' in {check.name for check in report.checks if not check.ok}


def test_a_truncated_file_fails_the_length(tmp_path):
    artifact = image(tmp_path)
    path = tmp_path / 'images' / 'hero.png'
    path.write_bytes(path.read_bytes()[:10])
    report = verify_artifact(artifact)
    assert report.ok is False
    assert 'length_matches' in {check.name for check in report.checks if not check.ok}


def test_an_expected_checksum_that_does_not_match_fails(tmp_path):
    artifact = image(tmp_path)
    report = verify_artifact(artifact, expected_checksum='0' * 64)
    assert report.ok is False
    assert 'expected_checksum' in {check.name for check in report.checks if not check.ok}


def test_an_expected_length_that_does_not_match_fails(tmp_path):
    artifact = image(tmp_path)
    report = verify_artifact(artifact, expected_length=1)
    assert report.ok is False
    assert 'expected_length' in {check.name for check in report.checks if not check.ok}


def test_a_probe_that_claims_a_wrong_size_is_caught(tmp_path):
    artifact = image(tmp_path)
    broken = artifact.model_copy(update={'probe': artifact.probe.model_copy(update={'width': 999})})
    report = verify_artifact(broken)
    assert report.ok is False
    assert 'png_dimensions' in {check.name for check in report.checks if not check.ok}


def test_a_file_that_is_not_a_png_is_caught(tmp_path):
    artifact = image(tmp_path)
    path = tmp_path / 'images' / 'hero.png'
    path.write_bytes(b'not a png at all')
    report = verify_artifact(artifact)
    assert report.ok is False
    assert 'png_header' in {check.name for check in report.checks if not check.ok}


def test_a_whole_set_verifies(tmp_path):
    artifacts = (image(tmp_path, 'one'), image(tmp_path, 'two'))
    reports = verify_artifacts(artifacts)
    assert len(reports) == 2
    assert all(report.ok for report in reports)


def test_recovery_the_artifact_verifies_again_once_the_bytes_are_restored(tmp_path):
    artifact = image(tmp_path)
    path = tmp_path / 'images' / 'hero.png'
    original = path.read_bytes()
    path.write_bytes(b'broken')
    assert verify_artifact(artifact).ok is False
    path.write_bytes(original)
    assert verify_artifact(artifact).ok is True


def test_a_failed_verification_blocks_the_pipeline(tmp_path):
    from jarvis.creative.studio import build_creative_studio

    studio = build_creative_studio(workspace=tmp_path / 'studio')
    artifact = image(tmp_path)
    (tmp_path / 'images' / 'hero.png').write_bytes(b'broken')
    with pytest.raises(VerificationFailed):
        studio.verify(artifact)


def test_an_artifact_without_a_probe_is_still_checked(tmp_path):
    artifact = MediaArtifact(
        artifact_id='art_x',
        kind=MediaKind.MANIFEST,
        path=str(tmp_path / 'missing.json'),
        byte_length=0,
        checksum='0' * 64,
        probe=MediaProbe(),
        provenance=ProvenanceRecord(provider_id='test', source='test'),
        created_at=0.0,
    )
    report = verify_artifact(artifact)
    assert report.ok is False
