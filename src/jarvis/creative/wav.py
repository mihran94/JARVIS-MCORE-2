"""Deterministic WAV encoding for the audio fixtures.

The audio fixtures must produce real, verifiable bytes, so they write a genuine RIFF
container with 16-bit PCM samples. The samples are derived from a seed, so the same
request always produces byte-identical audio and a stable checksum.
"""

from __future__ import annotations

import hashlib
import math
import struct

#: Sample rate used by the fixture voice and music adapters.
FIXTURE_SAMPLE_RATE = 16000

#: Frames per second multiplier used to derive the duration from a script.
WORDS_PER_SECOND = 2.5


def encode_wav(samples: bytes, *, sample_rate: int = FIXTURE_SAMPLE_RATE, channels: int = 1) -> bytes:
    """Wrap 16-bit PCM samples in a RIFF/WAVE container."""
    bits_per_sample = 16
    block_align = channels * bits_per_sample // 8
    byte_rate = sample_rate * block_align
    header = b'RIFF' + struct.pack('<I', 36 + len(samples)) + b'WAVE'
    header += b'fmt ' + struct.pack('<IHHIIHH', 16, 1, channels, sample_rate, byte_rate, block_align, bits_per_sample)
    header += b'data' + struct.pack('<I', len(samples))
    return header + samples


def read_wav_header(data: bytes) -> dict[str, int]:
    """Parse the RIFF header of a WAV file.

    Raises ValueError when the data is not a RIFF/WAVE stream.
    """
    if len(data) < 44 or data[0:4] != b'RIFF' or data[8:12] != b'WAVE':
        raise ValueError('not a RIFF/WAVE stream')
    channels, sample_rate, _byte_rate, _block_align, bits = struct.unpack('<HIIHH', data[22:36])
    return {
        'channels': int(channels),
        'sample_rate': int(sample_rate),
        'bits_per_sample': int(bits),
    }


def deterministic_samples(
    seed: bytes,
    *,
    frames: int,
    sample_rate: int = FIXTURE_SAMPLE_RATE,
    frequency: float = 220.0,
) -> bytes:
    """Build 16-bit mono PCM samples that depend only on the seed.

    A single sine cycle is generated from the seed and tiled across the buffer, with a
    fade in and a fade out so that the result does not click at the boundaries.
    """
    if frames <= 0:
        return b''
    period = max(2, int(sample_rate / max(20.0, frequency)))
    phase = seed[0] if seed else 0
    cycle = [int(11000.0 * math.sin(2.0 * math.pi * (index + phase) / period)) for index in range(period)]

    fade = max(1, frames // 20)
    out = bytearray()
    for index in range(frames):
        value = cycle[index % period]
        if index < fade:
            value = value * index // fade
        elif index > frames - fade:
            value = value * max(0, frames - index) // fade
        out += struct.pack('<h', max(-32768, min(32767, value)))
    return bytes(out)


def derive_seed(*parts: str | bytes) -> bytes:
    """Derive a stable seed from a set of strings or bytes."""
    digest = hashlib.sha256()
    for part in parts:
        if isinstance(part, bytes):
            digest.update(part)
        else:
            digest.update(part.encode('utf-8'))
    return digest.digest()


def estimate_duration_seconds(text: str, *, words_per_second: float = WORDS_PER_SECOND) -> float:
    """Estimate how long a narration takes to read."""
    words = max(1, len([word for word in text.split() if word]))
    return round(words / max(0.5, words_per_second), 3)
