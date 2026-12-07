"""Real loopback/auth lifecycle with a controlled native-window boundary."""

from __future__ import annotations

import socket
from types import SimpleNamespace
from urllib.parse import urlsplit

import httpx
import pytest

from jarvis import desktop
from jarvis.core.errors import Refused

HUD_FIXTURE = '<!doctype html><title>JARVIS backend lifecycle fixture</title>'


@pytest.fixture(autouse=True)
def isolated_hud_assets(tmp_path, monkeypatch):
    """Exercise real auth/server lifecycle without requiring a frontend build."""
    source = tmp_path / 'source-fixture'
    hud = source / 'apps' / 'hud'
    (hud / 'dist').mkdir(parents=True)
    (hud / 'dist' / 'index.html').write_text(HUD_FIXTURE, encoding='utf-8')
    monkeypatch.setattr('jarvis.app.source_root', lambda: source)
    monkeypatch.setattr('jarvis.api.server.HUD_ROOT', hud)


class WindowBoundary:
    def __init__(self):
        self.settings = {}
        self.url = None
        self.kwargs = None
        self.failure = False
        self.interrupt = False
        self.destroyed = False

    def create_window(self, title, url, **kwargs):
        self.url = url
        self.kwargs = kwargs
        assert title == 'JARVIS M-CORE 2.0'
        assert kwargs['js_api'] is None
        return SimpleNamespace(destroy=self.destroy)

    def destroy(self):
        self.destroyed = True

    def start(self, **kwargs):
        assert kwargs['gui'] == 'edgechromium'
        assert kwargs['private_mode'] is True
        assert kwargs['debug'] is False
        if self.failure:
            raise RuntimeError(self.url)
        if self.interrupt:
            raise KeyboardInterrupt
        with httpx.Client(trust_env=False, follow_redirects=True) as client:
            response = client.get(self.url)
            assert response.status_code == 200
            assert response.text == HUD_FIXTURE
            assert response.url.path == '/'
            origin = f'http://127.0.0.1:{urlsplit(self.url).port}'
            session = client.get(origin + '/api/session')
            assert session.status_code == 200
            assert client.post(origin + '/api/control/session/stop').status_code == 403
        self.origin = origin


def test_native_boundary_uses_real_auth_and_stops_owned_server(app, monkeypatch, capsys):
    ui = WindowBoundary()
    monkeypatch.setattr(desktop, '_load_webview', lambda: ui)
    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))
    assert desktop.run(app, port=0) == 0
    assert app.control.sessions.current().state == 'stopped'
    assert app.voice.conversation.state.value == 'ended'
    assert ui.destroyed is True
    assert ui.settings['ALLOW_FILE_URLS'] is False
    assert ui.settings['ALLOW_DOWNLOADS'] is False
    assert 'token=' not in capsys.readouterr().out
    with httpx.Client(trust_env=False, timeout=1) as client, pytest.raises(httpx.TransportError):
        client.get(ui.origin)


def test_failed_window_redacts_token_and_stops_backend(app, monkeypatch, capsys):
    ui = WindowBoundary()
    ui.failure = True
    monkeypatch.setattr(desktop, '_load_webview', lambda: ui)
    with pytest.raises(Refused) as exc:
        desktop.run(app, port=0)
    assert exc.value.code == 'desktop_window_failed'
    assert 'token=' not in str(exc.value)
    assert 'token=' not in capsys.readouterr().out
    with httpx.Client(trust_env=False, timeout=1) as client, pytest.raises(httpx.TransportError):
        client.get(f'http://127.0.0.1:{urlsplit(ui.url).port}')


def test_busy_port_never_creates_auth_for_another_process(app, monkeypatch):
    monkeypatch.setattr(desktop, '_load_webview', WindowBoundary)

    def forbidden(*args, **kwargs):
        pytest.fail('A port conflict must be detected before authentication is created')

    monkeypatch.setattr('jarvis.api.server.create_app', forbidden)
    with socket.socket() as other:
        other.bind(('127.0.0.1', 0))
        other.listen()
        with pytest.raises(Refused) as exc:
            desktop.run(app, port=other.getsockname()[1])
    assert exc.value.code == 'desktop_port_busy'


def test_ctrl_c_destroys_window_and_stops_backend(app, monkeypatch):
    ui = WindowBoundary()
    ui.interrupt = True
    monkeypatch.setattr(desktop, '_load_webview', lambda: ui)
    assert desktop.run(app, port=0) == 0
    assert ui.destroyed is True
    with httpx.Client(trust_env=False, timeout=1) as client, pytest.raises(httpx.TransportError):
        client.get(f'http://127.0.0.1:{urlsplit(ui.url).port}')


def test_missing_hud_refuses_before_native_start(app, monkeypatch, tmp_path):
    monkeypatch.setattr('jarvis.app.source_root', lambda: tmp_path)
    with pytest.raises(Refused) as exc:
        desktop.run(app)
    assert exc.value.code == 'desktop_hud_missing'


def test_missing_native_dependency_has_actionable_error(monkeypatch):
    import sys

    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setitem(sys.modules, 'webview', None)
    with pytest.raises(Refused) as exc:
        desktop._load_webview()
    assert exc.value.code == 'desktop_dependencies'
    assert 'setup_desktop.cmd' in exc.value.message
