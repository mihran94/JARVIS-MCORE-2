"""Read-only probe of the local AI stack on the owner's own machine.

It answers four questions and changes nothing:

1. Is Ollama reachable, and **which models are already installed**?
2. Does each installed model fit the actual RAM and VRAM of this machine?
3. Is **local speech recognition** available, separately from the chat model?
4. Is **local speech output** available, separately from the chat model?

The three capabilities are reported separately on purpose: Ollama inference, speech
recognition and speech output are three different things, and one of them being
present says nothing about the others.

**Nothing is downloaded and nothing is installed.** When a model is missing the probe
says so and asks; it never fetches one. Run it with:

    python scripts/local_ai_probe.py --out docs/evidence/local-ai-probe.md
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

#: The Ollama server the local model runs on.
DEFAULT_OLLAMA_URL = 'http://127.0.0.1:11434'

#: How much of the machine's memory a chat model may use, as a share of what is free.
MEMORY_HEADROOM = 0.8

#: What a local speech recognition stack can be.
SPEECH_RECOGNITION_CANDIDATES: tuple[tuple[str, str], ...] = (
    ('faster_whisper', 'the faster-whisper package'),
    ('whisper', 'the openai-whisper package'),
    ('vosk', 'the vosk package'),
)

#: What a local speech output stack can be.
SPEECH_OUTPUT_CANDIDATES: tuple[tuple[str, str], ...] = (
    ('piper', 'the piper package'),
    ('pyttsx3', 'the pyttsx3 package'),
    ('TTS', 'the py-tts package'),
)

#: The command line tools that can speak or listen, when no package is installed.
SPEECH_OUTPUT_COMMANDS: tuple[str, ...] = ('piper', 'espeak', 'espeak-ng', 'say')
SPEECH_RECOGNITION_COMMANDS: tuple[str, ...] = ('whisper-cli', 'vosk-transcriber')


def _importable(module: str) -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _module_version(module: str) -> str | None:
    try:
        from importlib.metadata import version

        return version(module)
    except Exception:  # noqa: BLE001 - a missing package is the answer
        return None


def ollama_status(url: str) -> dict[str, Any]:
    """Whether the Ollama server answers, and which models it already has."""
    report: dict[str, Any] = {'reachable': False, 'url': url, 'models': [], 'error': ''}
    try:
        with urllib.request.urlopen(url + '/api/tags', timeout=5) as response:
            payload = json.loads(response.read().decode('utf-8'))
    except (TimeoutError, urllib.error.URLError, OSError, ValueError) as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
        return report
    report['reachable'] = True
    for model in payload.get('models', []) or []:
        details = model.get('details') or {}
        report['models'].append(
            {
                'name': model.get('name') or model.get('model') or 'unknown',
                'size_bytes': int(model.get('size') or 0),
                'parameter_count': details.get('parameter_size'),
                'family': details.get('family'),
            }
        )
    return report


def machine_memory() -> dict[str, Any]:
    """The memory of this machine, in bytes, without installing anything."""
    total = available = 0
    try:
        import psutil

        memory = psutil.virtual_memory()
        total = int(memory.total)
        available = int(memory.available)
    except Exception:  # noqa: BLE001 - fall back to the system files
        try:
            page_size = os.sysconf('SC_PAGE_SIZE')
            pages = os.sysconf('SC_PHYS_PAGES')
            total = page_size * pages
            available = total
        except (AttributeError, ValueError, OSError):
            pass
    return {'total_bytes': total, 'available_bytes': available}


def machine_vram() -> dict[str, Any]:
    """The graphics memory, when it can be read without a package."""
    result: dict[str, Any] = {'total_bytes': 0, 'available_bytes': 0, 'source': 'none'}
    command = shutil.which('nvidia-smi')
    if command:
        try:
            completed = subprocess.run(  # noqa: S603 - a fixed argument vector
                [command, '--query-gpu=memory.total,memory.free', '--format=csv,noheader,nounits'],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            first = (completed.stdout or '').splitlines()[0]
            total, free = (part.strip() for part in first.split(','))
            result = {
                'total_bytes': int(float(total)) * 1024 * 1024,
                'available_bytes': int(float(free)) * 1024 * 1024,
                'source': 'nvidia-smi',
            }
        except (IndexError, ValueError, OSError, subprocess.SubprocessError):
            pass
    return result


def speech_recognition() -> dict[str, Any]:
    """Local speech recognition, reported on its own."""
    found: list[str] = []
    for module, description in SPEECH_RECOGNITION_CANDIDATES:
        if _importable(module):
            found.append(f'{description} ({module} {_module_version(module) or "installed"})')
    commands = [name for name in SPEECH_RECOGNITION_COMMANDS if shutil.which(name)]
    for name in commands:
        found.append(f'the {name} command')
    return {
        'available': bool(found),
        'detail': found,
        'note': 'a model must also be present on disk; this probe does not download one',
    }


def speech_output() -> dict[str, Any]:
    """Local speech output, reported on its own."""
    found: list[str] = []
    for module, description in SPEECH_OUTPUT_CANDIDATES:
        if _importable(module):
            found.append(f'{description} ({module} {_module_version(module) or "installed"})')
    commands = [name for name in SPEECH_OUTPUT_COMMANDS if shutil.which(name)]
    for name in commands:
        found.append(f'the {name} command')
    return {'available': bool(found), 'detail': found, 'note': 'no voice model is downloaded here'}


def evaluate_models(
    models: list[dict[str, Any]], memory: dict[str, Any], vram: dict[str, Any]
) -> list[dict[str, Any]]:
    """Whether each installed model fits this machine."""
    budget = int(memory.get('available_bytes', 0) * MEMORY_HEADROOM)
    rows: list[dict[str, Any]] = []
    for model in models:
        size = int(model.get('size_bytes') or 0)
        fits_memory = bool(budget) and size <= budget
        fits_vram = bool(vram.get('total_bytes')) and size <= int(vram['total_bytes'])
        if fits_vram:
            verdict = 'fits in the graphics memory'
        elif fits_memory:
            verdict = 'fits in the system memory'
        else:
            verdict = 'too large for this machine as it is'
        rows.append(
            {
                **model,
                'fits': bool(fits_memory or fits_vram),
                'verdict': verdict,
                'budget_bytes': budget,
            }
        )
    return rows


def write_report(report: dict[str, Any], out_path: Path) -> Path:
    ollama = report['ollama']
    memory = report['memory']
    vram = report['vram']
    lines = [
        '# Local AI probe',
        '',
        f'**Host:** {report["host"]}',
        f'**Python:** {report["python"]}',
        '',
        'This probe reads and changes nothing. It never downloads a model and never installs',
        'anything.',
        '',
        '## 1. Ollama',
        '',
    ]
    if ollama['reachable']:
        lines += [
            f'The server answers at {ollama["url"]}.',
            '',
            '| Model | Size | Parameters | Verdict |',
            '| --- | --- | --- | --- |',
        ]
        for model in report['models']:
            lines.append(
                f'| {model["name"]} | {model["size_bytes"] / (1024**3):.1f} GiB '
                f'| {model.get("parameter_count") or "unknown"} | {model["verdict"]} |'
            )
        if not report['models']:
            lines.append('| (no model is installed) | | | |')
    else:
        lines += [
            f'The server does not answer at {ollama["url"]}: {ollama["error"]}.',
            '',
            'If Ollama is installed but not running, start it and run this probe again.',
        ]
    lines += [
        '',
        '## 2. The machine',
        '',
        f'- System memory: {memory["total_bytes"] / (1024**3):.1f} GiB total, '
        f'{memory["available_bytes"] / (1024**3):.1f} GiB available',
        f'- Graphics memory: {vram["total_bytes"] / (1024**3):.1f} GiB '
        f'(source: {vram["source"]})',
        f'- A chat model may use about {MEMORY_HEADROOM:.0%} of the free memory.',
        '',
        '## 3. Local speech recognition',
        '',
    ]
    recognition = report['speech_recognition']
    lines += (
        [f'**Available.** {"; ".join(recognition["detail"])}']
        if recognition['available']
        else ['**Not available.** No local speech recognition stack was found.']
    )
    lines += ['', recognition['note'], '', '## 4. Local speech output', '']
    output = report['speech_output']
    lines += (
        [f'**Available.** {"; ".join(output["detail"])}']
        if output['available']
        else ['**Not available.** No local speech output stack was found.']
    )
    lines += [
        '',
        output['note'],
        '',
        '## What was not done',
        '',
        '- No model was downloaded. Any model that is missing has to be chosen and fetched',
        '  deliberately.',
        '- No provider was called, so nothing here costs anything.',
        '',
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text('\n'.join(lines), encoding='utf-8')
    return out_path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', default='docs/evidence/local-ai-probe.md')
    parser.add_argument('--ollama-url', default=DEFAULT_OLLAMA_URL)
    args = parser.parse_args(argv)

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = Path(__file__).resolve().parents[1] / out_path

    memory = machine_memory()
    vram = machine_vram()
    ollama = ollama_status(args.ollama_url)
    models = evaluate_models(ollama['models'], memory, vram)
    report = {
        'host': os.environ.get('COMPUTERNAME') or os.environ.get('HOSTNAME') or 'unknown',
        'python': sys.version.split()[0],
        'ollama': ollama,
        'memory': memory,
        'vram': vram,
        'models': models,
        'speech_recognition': speech_recognition(),
        'speech_output': speech_output(),
    }
    path = write_report(report, out_path)
    print(
        f'ollama {"reachable" if ollama["reachable"] else "unreachable"}, '
        f'{len(models)} installed model(s), '
        f'speech recognition {"available" if report["speech_recognition"]["available"] else "not available"}, '
        f'speech output {"available" if report["speech_output"]["available"] else "not available"} '
        f'-> {path}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
