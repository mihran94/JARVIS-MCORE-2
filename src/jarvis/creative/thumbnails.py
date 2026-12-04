"""Thumbnail creation (CRE-01 / F5-04).

A thumbnail is produced locally with the deterministic PNG encoder: no model, no
service and no font file. The composition is an abstract, seeded layout; the title text
is recorded in the provenance of the artifact rather than being rasterised, because
this build has no font engine and would otherwise claim a caption it did not draw.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..core.clock import now
from ..core.errors import ValidationFailed
from ..core.hashing import digest_bytes
from ..core.ids import new_id
from ..core.paths import checked_directory, safe_new_file
from .models import LicenseKind, MediaArtifact, MediaKind, MediaProbe, ProvenanceRecord
from .png import encode_png

#: The default thumbnail frame.
DEFAULT_WIDTH = 1280
DEFAULT_HEIGHT = 720

#: The only colour format the palette accepts.
_HEX_COLOUR = re.compile(r'^#[0-9a-fA-F]{6}$')


class ThumbnailSpec(BaseModel):
    """What a thumbnail should depict."""

    model_config = ConfigDict(extra='forbid')

    title: str = Field(min_length=1, max_length=120)
    subtitle: str = Field(default='', max_length=200)
    width: int = Field(default=DEFAULT_WIDTH, ge=64, le=4096)
    height: int = Field(default=DEFAULT_HEIGHT, ge=64, le=4096)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)
    palette: tuple[str, ...] = ()

    @field_validator('palette')
    @classmethod
    def _palette_is_hex_colours(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for entry in value:
            if not _HEX_COLOUR.fullmatch(entry):
                raise ValueError(f'the palette entry {entry!r} is not a #rrggbb colour')
        return value


def _colour(value: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    """Parse a '#rrggbb' colour, falling back when the value is not one."""
    text = value.strip().lstrip('#')
    if len(text) != 6:
        return fallback
    try:
        return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except ValueError:
        return fallback


def _palette(spec: ThumbnailSpec) -> list[tuple[int, int, int]]:
    """The colour set of a thumbnail: the declared palette, or a seeded one."""
    defaults = ((17, 24, 39), (37, 99, 235), (249, 115, 22), (15, 23, 42))
    if not spec.palette:
        seed = hashlib.sha256(f'{spec.title}|{spec.seed}'.encode()).digest()
        derived = [
            (seed[0], seed[1], seed[2]),
            (seed[3], seed[4], seed[5]),
            (seed[6], seed[7], seed[8]),
            (seed[9], seed[10], seed[11]),
        ]
        return derived
    return [_colour(value, defaults[index % len(defaults)]) for index, value in enumerate(spec.palette)]


def _render(spec: ThumbnailSpec, colours: list[tuple[int, int, int]]) -> bytes:
    """Render a deterministic abstract composition."""
    width, height = spec.width, spec.height
    top, bottom, accent, shadow = colours
    pixels = bytearray(width * height * 3)
    band = max(2, height // 3)
    bar = max(4, height // 12)

    for row in range(height):
        ratio = row / max(1, height - 1)
        base = (
            round(top[0] + (bottom[0] - top[0]) * ratio),
            round(top[1] + (bottom[1] - top[1]) * ratio),
            round(top[2] + (bottom[2] - top[2]) * ratio),
        )
        for column in range(width):
            colour = base
            if band <= row < band + bar:
                colour = accent
            if row >= height - bar:
                colour = shadow
            offset = (row * width + column) * 3
            pixels[offset : offset + 3] = bytes(colour)
    return bytes(pixels)


def create_thumbnail(spec: ThumbnailSpec, *, out_dir: Path, filename: str = 'thumbnail') -> MediaArtifact:
    """Create a deterministic thumbnail and return the verified artifact.

    The file is a real PNG whose checksum is read back from disk. Refuses to
    overwrite an existing file.
    """
    colours = _palette(spec)
    data = encode_png(spec.width, spec.height, _render(spec, colours))
    root = checked_directory(Path(out_dir), create=True)
    target = safe_new_file(root, filename, '.png')
    target.write_bytes(data)
    read_back = target.read_bytes()
    if read_back != data:
        raise ValidationFailed(f'the thumbnail at {target} does not read back byte-identical')
    return MediaArtifact(
        artifact_id=new_id('art'),
        kind=MediaKind.THUMBNAIL,
        path=str(target),
        byte_length=len(read_back),
        checksum=digest_bytes(read_back),
        probe=MediaProbe(
            container='png',
            mime_type='image/png',
            width=spec.width,
            height=spec.height,
            codec='png',
            real_media=True,
        ),
        provenance=ProvenanceRecord(
            provider_id='thumbnail-builder',
            source='local deterministic renderer',
            license=LicenseKind.ORIGINAL,
            model='thumbnail-composition-1',
            notes=(
                f'title: {spec.title!r}; subtitle: {spec.subtitle!r}. '
                'The composition is abstract: this build has no font engine, so no text was rasterised.'
            ),
        ),
        created_at=now(),
    )
