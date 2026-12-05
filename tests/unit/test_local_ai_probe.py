"""Owner preflight uses the same local-only boundary and reports only measured facts."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from jarvis.core import loopback_http

_spec = importlib.util.spec_from_file_location(
    'local_ai_probe', Path(__file__).resolve().parents[2] / 'scripts' / 'local_ai_probe.py',
)
probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(probe)


@pytest.fixture
def inventory_server():
    state = {'payload': {'models': [{'name': 'installed:1b', 'size': 100}]}, 'redirect': False, 'calls': []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state['calls'].append(self.path)
            if state['redirect']:
                self.send_response(302)
                self.send_header('Location', '/destination')
                self.end_headers()
                return
            body = json.dumps(state['payload']).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}', state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_probe_discovers_models_without_using_inherited_proxy(inventory_server, monkeypatch):
    url, state = inventory_server
    for key in ('http_proxy', 'HTTP_PROXY', 'ALL_PROXY', 'all_proxy'):
        monkeypatch.setenv(key, 'http://127.0.0.1:1')
    for key in ('no_proxy', 'NO_PROXY'):
        monkeypatch.setenv(key, '')
    report = probe.ollama_status(url)
    assert report['reachable']
    assert report['models'][0]['name'] == 'installed:1b'
    assert state['calls'] == ['/api/tags']


def test_probe_refuses_redirect_without_a_second_request(inventory_server):
    url, state = inventory_server
    state['redirect'] = True
    report = probe.ollama_status(url)
    assert not report['reachable']
    assert state['calls'] == ['/api/tags']


def test_probe_bounds_inventory_response(inventory_server, monkeypatch):
    url, _ = inventory_server
    monkeypatch.setattr(loopback_http, 'MAX_RESPONSE_BYTES', 8)
    report = probe.ollama_status(url)
    assert not report['reachable']
    assert report['models'] == []


@pytest.mark.parametrize('url', [
    'https://127.0.0.1:11434', 'http://example.invalid:11434',
    'http://owner:secret@127.0.0.1:11434', 'http://127.0.0.1:11434/?key=secret',
    'http://127.0.0.1:11434/#secret', 'http://127.0.0.1:11434/path',
    'http://127.0.0.1:0', 'http://127.0.0.1:99999', 'http://[::1',
])
def test_invalid_origin_opens_no_connection_and_does_not_echo_secrets(url, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('invalid origin reached the HTTP transport')

    monkeypatch.setattr(probe, 'loopback_json', forbidden)
    report = probe.ollama_status(url)
    assert not report['reachable']
    assert 'secret' not in json.dumps(report)
    assert 'example.invalid' not in json.dumps(report)


@pytest.mark.parametrize('payload', [
    {}, {'models': None}, {'models': 'bad'}, {'models': [None]},
    {'models': [{'name': 'ok'}, {'name': ''}]},
    {'models': [{'name': 'ok', 'details': []}]}, [],
])
def test_malformed_inventory_does_not_crash_or_report_partial_success(inventory_server, payload):
    url, state = inventory_server
    state['payload'] = payload
    report = probe.ollama_status(url)
    assert not report['reachable']
    assert report['models'] == []


def test_unknown_model_size_stays_unknown(inventory_server):
    url, state = inventory_server
    state['payload'] = {'models': [{'name': 'unknown'}, {'name': 'invalid', 'size': True}]}
    report = probe.ollama_status(url)
    assert report['reachable']
    rows = probe.evaluate_models(report['models'], {'available_bytes': 10000}, {})
    assert all(row['candidate'] is None and row['fits'] is None for row in rows)


@pytest.mark.parametrize(('size', 'memory', 'vram', 'candidate'), [
    (100, 1000, {'total_bytes': 10000, 'available_bytes': 0}, True),
    (1000, 100, {'total_bytes': 10000, 'available_bytes': 100}, False),
    (100, 0, {'total_bytes': 10000, 'available_bytes': 1000}, True),
    (100, 0, {'total_bytes': 10000, 'available_bytes': 0}, None),
])
def test_memory_screening_never_claims_verified_fit(size, memory, vram, candidate):
    row = probe.evaluate_models([{'size_bytes': size}], {'available_bytes': memory}, vram)[0]
    assert row['candidate'] is candidate
    assert row['fits'] is None


def test_ram_capacity_is_not_substituted_for_available_memory(monkeypatch):
    monkeypatch.setitem(sys.modules, 'psutil', None)

    def sysconf(name):
        values = {'SC_PAGE_SIZE': 4096, 'SC_PHYS_PAGES': 1000}
        if name not in values:
            raise ValueError('available pages cannot be measured')
        return values[name]

    monkeypatch.setattr(probe.os, 'sysconf', sysconf, raising=False)
    report = probe.machine_memory()
    assert report['total_bytes'] == 4096000
    assert report['available_bytes'] == 0


@pytest.mark.parametrize('function', [probe.speech_recognition, probe.speech_output])
def test_installed_speech_component_is_not_ready_audio(function, monkeypatch):
    monkeypatch.setattr(probe, '_importable', lambda _: True)
    monkeypatch.setattr(probe, '_module_version', lambda _: 'test')
    monkeypatch.setattr(probe.shutil, 'which', lambda _: None)
    report = function()
    assert report['detected']
    assert report['ready'] is None
    assert 'NOT VERIFIED' in report['note']


def test_ipv6_origin_and_default_http_port_are_preserved(monkeypatch):
    seen = []

    def call(method, path, payload=None, *, host, port):
        seen.append((host, port, method, path))
        return {'models': []}

    monkeypatch.setattr(probe, 'loopback_json', call)
    assert probe.ollama_status('http://[::1]:11435/')['url'] == 'http://[::1]:11435'
    assert probe.ollama_status('http://localhost')['url'] == 'http://localhost:80'
    assert seen == [('::1', 11435, 'GET', '/api/tags'), ('localhost', 80, 'GET', '/api/tags')]


def test_report_handles_unknown_size_and_does_not_claim_speech_readiness(tmp_path):
    speech = {'detected': True, 'ready': None, 'detail': ['component installed'], 'note': 'Readiness NOT VERIFIED'}
    report = {
        'host': 'synthetic', 'python': 'test',
        'ollama': {'reachable': True, 'url': 'http://127.0.0.1:11434'},
        'models': probe.evaluate_models([{'name': 'unknown', 'size_bytes': None}], {}, {}),
        'memory': {'total_bytes': 0, 'available_bytes': 0},
        'vram': {'total_bytes': 0, 'available_bytes': 0, 'source': 'none'},
        'speech_recognition': speech, 'speech_output': speech,
    }
    text = probe.write_report(report, tmp_path / 'probe.md').read_text(encoding='utf-8')
    assert 'unavailable' in text
    assert 'NOT VERIFIED' in text
    assert '**Available.**' not in text
    assert 'no model was loaded' in text.lower()



def test_standalone_probe_runs_without_site_packages(tmp_path):
    report_path = tmp_path / 'probe.md'
    result = subprocess.run(
        [sys.executable, '-S', str(Path(probe.__file__)), '--ollama-url',
         'http://owner:synthetic-secret@127.0.0.1:11434', '--out', str(report_path)],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert 'NOT VERIFIED' in result.stdout
    report = report_path.read_text(encoding='utf-8')
    assert 'synthetic-secret' not in result.stdout + result.stderr + report
    assert 'No provider was called' in report


def test_probe_skips_cloud_candidates_and_ambiguous_names(inventory_server):
    url, state = inventory_server
    state['payload']['models'] = [
        {'name': 'installed:1b', 'model': 'installed:1b', 'remote_model': '', 'size': 100},
        {'name': 'cloud-alias:latest', 'remote_host': 'https://upstream.invalid'},
        {'name': 'advertised:120b-cloud'},
        {'name': 'duplicate:1b'},
        {'name': 'duplicate:1b', 'remote_model': 'upstream-model'},
    ]
    report = probe.ollama_status(url)
    assert report['reachable']
    assert [row['name'] for row in report['models']] == ['installed:1b']
