"""Exercise the local HTTP boundary without a model or cloud service."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from jarvis.core.errors import Refused
from jarvis.offline import ollama


@pytest.fixture
def runtime():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append(self.path)
            size = int(self.headers.get('Content-Length', 0))
            payload = json.loads(self.rfile.read(size))
            body = json.dumps({'response': payload['prompt']}).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            calls.append(self.path)
            if self.path == '/api/redirect':
                self.send_response(302)
                self.send_header('Location', '/api/destination')
                self.end_headers()
                return
            body = json.dumps({'models': [{'name': 'installed:1b'}]}).encode()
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
        yield ollama.LoopbackHttpTransport(port=server.server_port), calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_model_discovery_ignores_environment_proxy(runtime, monkeypatch):
    transport, calls = runtime
    monkeypatch.setenv('http_proxy', 'http://127.0.0.1:1')
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:1')
    monkeypatch.setenv('no_proxy', '')
    monkeypatch.setenv('NO_PROXY', '')
    assert transport.call('GET', '/api/tags')['models'] == [{'name': 'installed:1b'}]
    assert calls == ['/api/tags']


def test_redirect_never_sends_a_second_request(runtime):
    transport, calls = runtime
    with pytest.raises(Refused, match='redirect'):
        transport.call('GET', '/api/redirect')
    assert calls == ['/api/redirect']


def test_approved_generation_works_through_the_local_http_boundary(runtime):
    transport, calls = runtime
    adapter = ollama.OllamaAdapter(
        enabled=True, approved_models={'installed:1b'}, transport=transport,
    )
    result = adapter.generate('installed:1b', 'வணக்கம் Jarvis')
    assert result['text'] == 'வணக்கம் Jarvis'
    assert result['cost'] == 0.0
    assert result['untrusted'] is True
    assert calls == ['/api/tags', '/api/generate']


def test_response_size_is_bounded(runtime, monkeypatch):
    transport, _ = runtime
    monkeypatch.setattr(ollama, 'MAX_RESPONSE_BYTES', 8)
    with pytest.raises(Refused, match='size limit'):
        transport.call('GET', '/api/tags')


@pytest.mark.parametrize('path', ['//example.invalid/api/tags', '/api/tags?secret=1', '/api/tags#fragment'])
def test_invalid_api_path_opens_no_connection(runtime, path):
    transport, calls = runtime
    with pytest.raises(Refused, match='API path'):
        transport.call('GET', path)
    assert calls == []
