"""Fixed isolated-interpreter entry point for the optional local STT adapter."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

MAX_PCM_BYTES = 16_000 * 2 * 15


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[2] not in {'auto', 'en', 'fr', 'ta'}:
        return 2
    directory = Path(sys.argv[1])
    if not directory.is_absolute() or not all(
        (directory / name).is_file() for name in ('model.bin', 'config.json', 'tokenizer.json')
    ):
        return 2
    pcm = sys.stdin.buffer.read(MAX_PCM_BYTES + 1)
    if not pcm or len(pcm) > MAX_PCM_BYTES or len(pcm) % 2:
        return 2
    # Block download/fallback paths before importing the optional dependencies.
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    import numpy as np
    from faster_whisper import WhisperModel

    model = WhisperModel(str(directory), device='cpu', compute_type='int8',
                         local_files_only=True, cpu_threads=2, num_workers=1)
    audio = np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768
    requested = sys.argv[2]
    segments, info = model.transcribe(audio, language=None if requested == 'auto' else requested,
                                      beam_size=1, condition_on_previous_text=False)
    parts: list[str] = []
    size = 0
    for segment in segments:
        text = segment.text.strip()
        parts.append(text)
        size += len(text)
        if size >= 3000:
            break
    print(json.dumps({'text': ' '.join(parts)[:3000], 'language': info.language}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
