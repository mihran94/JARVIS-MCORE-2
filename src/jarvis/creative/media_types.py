"""Media type recognition for the Creative Studio (CRE-01).

The studio has to know what a file *is* before it can verify it. These helpers look
at the bytes and nothing else: a magic number for the container, and a small parser
for the two image headers the studio accepts. No file extension and no provider
claim is ever trusted.
"""

from __future__ import annotations

from .png import PNG_SIGNATURE

#: The brand marker of an ISO base media file (mp4, m4v, mov).
ISO_BMFF_BRAND = b'ftyp'

#: The EBML header of a Matroska or WebM stream.
EBML_MAGIC = b'\x1a\x45\xdf\xa3'

#: The container of every format the studio recognises, with its mime type.
CONTAINER_MIME: dict[str, str] = {
    'png': 'image/png',
    'jpeg': 'image/jpeg',
    'gif': 'image/gif',
    'webp': 'image/webp',
    'wav': 'audio/wav',
    'mp3': 'audio/mpeg',
    'ogg': 'audio/ogg',
    'flac': 'audio/flac',
    'mp4': 'video/mp4',
    'webm': 'video/webm',
    'matroska': 'video/x-matroska',
    'avi': 'video/x-msvideo',
}

#: The file suffix every container is written with.
CONTAINER_SUFFIX: dict[str, str] = {
    'png': '.png',
    'jpeg': '.jpg',
    'gif': '.gif',
    'webp': '.webp',
    'wav': '.wav',
    'mp3': '.mp3',
    'ogg': '.ogg',
    'flac': '.flac',
    'mp4': '.mp4',
    'webm': '.webm',
    'matroska': '.mkv',
    'avi': '.avi',
}


def sniff_container(data: bytes) -> str | None:
    """The container the bytes carry, or None when it is not recognised.

    The decision is made on the bytes only. A file extension or a provider claim
    never decides this.
    """
    if not data:
        return None
    if data.startswith(PNG_SIGNATURE):
        return 'png'
    if data[:3] == b'\xff\xd8\xff':
        return 'jpeg'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    if data[:4] == b'RIFF':
        if data[8:12] == b'WAVE':
            return 'wav'
        if data[8:12] == b'WEBP':
            return 'webp'
        if data[8:12] == b'AVI ':
            return 'avi'
        return None
    if data.startswith(EBML_MAGIC):
        return 'matroska'
    if len(data) >= 12 and data[4:8] == ISO_BMFF_BRAND:
        return 'mp4'
    if data[:4] == b'OggS':
        return 'ogg'
    if data[:4] == b'fLaC':
        return 'flac'
    if data[:3] == b'ID3' or data[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'):
        return 'mp3'
    return None


def container_matches(container: str, data: bytes) -> bool:
    """True when the bytes carry the header of the given container.

    This is the check the studio uses before it calls a file a video: the header
    has to be there, whatever the file is called.
    """
    if not data:
        return False
    if container == 'png':
        return data.startswith(PNG_SIGNATURE)
    if container == 'jpeg':
        return data[:3] == b'\xff\xd8\xff'
    if container == 'gif':
        return data[:6] in (b'GIF87a', b'GIF89a')
    if container == 'wav':
        return data[:4] == b'RIFF' and data[8:12] == b'WAVE'
    if container == 'webp':
        return data[:4] == b'RIFF' and data[8:12] == b'WEBP'
    if container == 'avi':
        return data[:4] == b'RIFF' and data[8:12] == b'AVI '
    if container in ('mp4', 'm4v', 'mov'):
        return len(data) >= 12 and data[4:8] == ISO_BMFF_BRAND
    if container in ('webm', 'matroska', 'mkv'):
        return data.startswith(EBML_MAGIC)
    if container == 'ogg':
        return data[:4] == b'OggS'
    if container == 'flac':
        return data[:4] == b'fLaC'
    if container == 'mp3':
        return data[:3] == b'ID3' or data[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2')
    return False


def container_mime(container: str) -> str:
    """The mime type of a container, or the generic binary type."""
    return CONTAINER_MIME.get(container, 'application/octet-stream')


def container_suffix(container: str) -> str:
    """The file suffix of a container, or '.bin' when it is unknown."""
    return CONTAINER_SUFFIX.get(container, '.bin')


def read_jpeg_size(data: bytes) -> tuple[int, int] | None:
    """The pixel size of a JPEG, read from its first start-of-frame marker.

    Returns None when the file is not a JPEG or holds no frame header. The parser
    walks the marker segments; it never decodes the image.
    """
    if data[:3] != b'\xff\xd8\xff':
        return None
    index = 2
    end = len(data)
    while index + 3 < end:
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        if marker == 0xFF:
            index += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            index += 2
            continue
        if index + 4 > end:
            return None
        length = int.from_bytes(data[index + 2 : index + 4], 'big')
        if length < 2:
            return None
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if index + 9 > end:
                return None
            height = int.from_bytes(data[index + 5 : index + 7], 'big')
            width = int.from_bytes(data[index + 7 : index + 9], 'big')
            if width <= 0 or height <= 0:
                return None
            return width, height
        index += 2 + length
    return None
