"""A minimal, deterministic PNG encoder built on 'zlib' and 'struct'.

Only what the Creative Studio needs: 8-bit truecolour, no interlacing and no ancillary
chunks. The encoder backs the thumbnail builder and the deterministic fixture image
provider, so both produce a *real* PNG that any standard decoder can read, with a
checksum that can be verified independently of this project.

The encoder never reads a font and never touches the network.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'

#: Bytes per pixel for 8-bit truecolour.
BYTES_PER_PIXEL = 3


def _chunk(tag: bytes, payload: bytes) -> bytes:
    """One PNG chunk: length, tag, payload and the CRC-32 of tag+payload."""
    return (
        struct.pack('>I', len(payload))
        + tag
        + payload
        + struct.pack('>I', zlib.crc32(tag + payload) & 0xFFFFFFFF)
    )


def encode_png(width: int, height: int, pixels: bytes) -> bytes:
    """Encode raw 8-bit RGB pixels as a PNG byte string.

    'pixels' must be exactly 'width * height * 3' bytes in row-major order. The
    output is deterministic: the same input always yields the same bytes.
    """
    if width <= 0 or height <= 0:
        raise ValueError('width and height must be positive')
    expected = width * height * BYTES_PER_PIXEL
    if len(pixels) != expected:
        raise ValueError(f'expected {expected} bytes of RGB pixels, got {len(pixels)}')

    stride = width * BYTES_PER_PIXEL
    raw = bytearray()
    for row in range(height):
        raw.append(0)  # filter type 0 (None) keeps the encoding deterministic
        raw += pixels[row * stride : (row + 1) * stride]

    header = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + _chunk(b'IHDR', header)
        + _chunk(b'IDAT', zlib.compress(bytes(raw), 9))
        + _chunk(b'IEND', b'')
    )


def read_png_size(data: bytes) -> tuple[int, int]:
    """Return (width, height) from a PNG header.

    Raises ValueError when the data is not a PNG or the header is malformed.
    """
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError('not a PNG: the signature is missing')
    if len(data) < 33 or data[12:16] != b'IHDR':
        raise ValueError('not a PNG: the IHDR chunk is missing')
    width, height = struct.unpack('>II', data[16:24])
    return int(width), int(height)


def read_png_size_from_file(path: Path) -> tuple[int, int]:
    """Read the dimensions of a PNG file without decoding the image data."""
    with Path(path).open('rb') as handle:
        header = handle.read(33)
    return read_png_size(header)
