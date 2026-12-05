"""Read-only probe of the local AI stack on the owner's own machine.

It answers four questions and changes nothing:

1. Is Ollama reachable, and **which models are already installed**?
2. Is its file size within conservative budgets of measured available RAM/VRAM?
3. Is a **local speech recognition component** detected, separately from the chat model?
4. Is a **local speech output component** detected, separately from the chat model?

The three capabilities are reported separately on purpose: Ollama inference, speech
recognition and speech output are three different things, and one of them being
present says nothing about the others. Model inference and audio readiness are NOT
VERIFIED: no model is loaded, no microphone is opened and no audio is played.

**Nothing is downloaded and nothing is installed.** When a model is missing the probe
says so and asks; it never fetches one. Run it with:

    python scripts/local_ai_probe.py --out docs/evidence/local-ai-probe.md
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import urllib.error
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from jarvis.core.errors import Refused  # noqa: E402
from jarvis.core.loopback_http import assert_loopback_host, loopback_json  # noqa: E402

#: The Ollama server the local model runs on.
DEFAULT_OLLAMA_URL = 'http://127.0.0.1:11434'

#: File-size screening budget, as a share of measured free memory. Not runtime fit.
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
    report: dict[str, Any] = {'reachable': False, 'url': '(refused URL)', 'models': [], 'error': ''}
    try:
        parts = urlsplit(url)
        if (
            parts.scheme != 'http' or parts.username is not None or parts.password is not None
            or parts.path not in ('', '/') or parts.query or parts.fragment
            or '?' in url or '#' in url
        ):
            raise Refused('use a loopback HTTP origin without credentials, path, query or fragment')
        port = parts.port if parts.port is not None else 80
        if not 1 <= port <= 65535:
            raise Refused('invalid port')
        host = assert_loopback_host(parts.hostname or '')
        host_label = '[::1]' if host == '::1' else host
        report['url'] = f'http://{host_label}:{port}'
        payload = loopback_json('GET', '/api/tags', host=host, port=port)
        models = payload.get('models')
        if not isinstance(models, list):
            raise ValueError('invalid model inventory')
        rows = []
        for model in models:
            if not isinstance(model, dict):
                raise ValueError('invalid model entry')
            name = model.get('name') or model.get('model')
            if not isinstance(name, str) or not name.strip():
                raise ValueError('invalid model name')
            details = model.get('details')
            if details is not None and not isinstance(details, dict):
                raise ValueError('invalid model details')
            size = model.get('size')
            rows.append({
                'name': name,
                'size_bytes': size if type(size) is int and size > 0 else None,
                'parameter_count': (details or {}).get('parameter_size'),
                'family': (details or {}).get('family'),
            })
    except (TimeoutError, urllib.error.URLError, OSError, ValueError, Refused) as exc:
        # Do not echo a rejected URL, HTTP response or exception containing credentials.
        report['error'] = f'{type(exc).__name__}: local inventory could not be verified'
        return report
    report['reachable'] = True
    report['models'] = rows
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
            # Physical capacity is not a measurement of currently available RAM.
            available_pages = os.sysconf('SC_AVPHYS_PAGES')
            available = page_size * available_pages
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
        'detected': bool(found),
        'ready': None,
        'detail': found,
        'note': 'Readiness NOT VERIFIED: model files, microphone capture and recognition were not exercised.',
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
    return {
        'detected': bool(found), 'ready': None, 'detail': found,
        'note': 'Readiness NOT VERIFIED: voice files, language support and speaker playback were not exercised.',
    }


def evaluate_models(
    models: list[dict[str, Any]], memory: dict[str, Any], vram: dict[str, Any]
) -> list[dict[str, Any]]:
    """File-size estimates only: runtime memory and inference are not measured."""
    budget = int(memory.get('available_bytes', 0) * MEMORY_HEADROOM)
    gpu_budget = int(vram.get('available_bytes', 0) * MEMORY_HEADROOM)
    rows: list[dict[str, Any]] = []
    for model in models:
        size = model.get('size_bytes')
        known_size = type(size) is int and size > 0
        candidate = None
        if not known_size or not (budget or gpu_budget):
            verdict = 'unknown: model size or available memory was not measured'
        elif (budget and size <= budget) or (gpu_budget and size <= gpu_budget):
            candidate = True
            verdict = 'candidate by file size only; runtime fit NOT VERIFIED'
        else:
            candidate = False
            verdict = 'exceeds the measured file-size budgets; runtime fit NOT VERIFIED'
        rows.append(
            {
                **model,
                'fits': None,
                'candidate': candidate,
                'verdict': verdict,
                'budget_bytes': budget,
                'gpu_budget_bytes': gpu_budget,
            }
        )
    return rows


def write_report(report: dict[str, Any], out_path: Path) -> Path:
    ollama = report['ollama']
    memory = report['memory']
    vram = report['vram']

    def measured_gib(value: int | None) -> str:
        return f'{value / (1024**3):.1f} GiB' if value and value > 0 else 'unavailable'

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
            '| Model | File size | Parameters | Estimate |',
            '| --- | --- | --- | --- |',
        ]
        for model in report['models']:
            size_label = f'{model["size_bytes"] / (1024**3):.1f} GiB' if model['size_bytes'] else 'unknown'
            lines.append(
                f'| {model["name"]} | {size_label} '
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
        f'- System memory: {measured_gib(memory["total_bytes"])} total, '
        f'{measured_gib(memory["available_bytes"])} available',
        f'- Graphics memory: {measured_gib(vram["total_bytes"])} total, '
        f'{measured_gib(vram["available_bytes"])} available (source: {vram["source"]})',
        f'- File-size screening budget: {MEMORY_HEADROOM:.0%} of measured available memory.',
        '- These are file-size screening estimates, not measured inference readiness. Runtime,',
        '  context/KV cache and other overhead require additional memory. No model was loaded.',
        '',
        '## 3. Local speech recognition',
        '',
    ]
    recognition = report['speech_recognition']
    lines += (
        [f'**Component detected.** {"; ".join(recognition["detail"])}']
        if recognition['detected']
        else ['**No component detected.** No local speech recognition stack was found.']
    )
    lines += ['', recognition['note'], '', '## 4. Local speech output', '']
    output = report['speech_output']
    lines += (
        [f'**Component detected.** {"; ".join(output["detail"])}']
        if output['detected']
        else ['**No component detected.** No local speech output stack was found.']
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
        f'speech recognition component {"detected" if report["speech_recognition"]["detected"] else "not detected"}, '
        f'speech output component {"detected" if report["speech_output"]["detected"] else "not detected"}; '
        'inference and audio readiness NOT VERIFIED '
        f'-> {path}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
