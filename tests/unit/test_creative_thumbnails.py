"""Thumbnails are produced locally, deterministically and without a model."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from jarvis.core.errors import UnsafePath
from jarvis.creative.models import LicenseKind
from jarvis.creative.png import PNG_SIGNATURE, read_png_size
from jarvis.creative.thumbnails import ThumbnailSpec, create_thumbnail


def test_the_thumbnail_is_a_real_png(tmp_path):
    artifact = create_thumbnail(
        ThumbnailSpec(title='How to measure developer time', subtitle='in sixty seconds', width=320, height=180),
        out_dir=tmp_path / 'thumbs',
    )
    data = (tmp_path / 'thumbs' / 'thumbnail.png').read_bytes()
    assert data.startswith(PNG_SIGNATURE)
    assert read_png_size(data) == (320, 180)
    assert artifact.byte_length == len(data)
    assert artifact.kind == 'thumbnail'


def test_the_thumbnail_is_deterministic(tmp_path):
    spec = ThumbnailSpec(title='A title', width=320, height=180, seed=7)
    first = create_thumbnail(spec, out_dir=tmp_path / 'a')
    second = create_thumbnail(spec, out_dir=tmp_path / 'b')
    assert first.checksum == second.checksum


def test_a_different_seed_gives_a_different_thumbnail(tmp_path):
    first = create_thumbnail(ThumbnailSpec(title='A title', width=320, height=180, seed=1), out_dir=tmp_path / 'a')
    second = create_thumbnail(ThumbnailSpec(title='A title', width=320, height=180, seed=2), out_dir=tmp_path / 'b')
    assert first.checksum != second.checksum


def test_the_provenance_states_that_no_text_was_rasterised(tmp_path):
    artifact = create_thumbnail(
        ThumbnailSpec(title='A title', subtitle='A subtitle', width=320, height=180),
        out_dir=tmp_path / 'thumbs',
    )
    assert artifact.provenance.license is LicenseKind.ORIGINAL
    assert 'no text was rasterised' in artifact.provenance.notes
    assert 'A title' in artifact.provenance.notes


def test_the_thumbnail_stays_inside_the_output_directory(tmp_path):
    artifact = create_thumbnail(
        ThumbnailSpec(title='A title', width=320, height=180),
        out_dir=tmp_path / 'thumbs',
    )
    assert artifact.path.startswith(str(tmp_path / 'thumbs'))


def test_an_existing_file_is_never_overwritten(tmp_path):
    spec = ThumbnailSpec(title='A title', width=320, height=180)
    create_thumbnail(spec, out_dir=tmp_path / 'thumbs')
    with pytest.raises(UnsafePath):
        create_thumbnail(spec, out_dir=tmp_path / 'thumbs')


def test_a_thumbnail_without_a_title_is_refused():
    with pytest.raises(ValidationError):
        ThumbnailSpec(title='')


def test_a_thumbnail_that_is_too_small_is_refused():
    with pytest.raises(ValidationError):
        ThumbnailSpec(title='A title', width=8, height=8)


def test_a_palette_entry_that_is_not_a_colour_is_refused():
    with pytest.raises(ValidationError):
        ThumbnailSpec(title='A title', palette=('not-a-colour',))


def test_recovery_a_valid_spec_works_after_an_invalid_one(tmp_path):
    with pytest.raises(ValidationError):
        ThumbnailSpec(title='')
    artifact = create_thumbnail(
        ThumbnailSpec(title='A title', width=320, height=180),
        out_dir=tmp_path / 'thumbs',
    )
    assert artifact.byte_length > 0
