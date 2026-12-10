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
    monkeypatch.setattr('jarvis.api.server.HUD_ROOT', hud)


class ShownEvent:
    def __init__(self):
        self.callback = None

    def __iadd__(self, callback):
        self.callback = callback
        return self

    def fire(self):
        assert self.callback is not None
        self.callback()


class WindowBoundary:
    def __init__(self):
        self.settings = {}
        self.url = None
        self.kwargs = None
        self.failure = False
        self.interrupt = False
        self.destroyed = False
        self.shown = ShownEvent()

    def create_window(self, title, url, **kwargs):
        self.url = url
        self.kwargs = kwargs
        assert title == 'JARVIS M-CORE 2.0'
        assert kwargs['js_api'] is None
        return SimpleNamespace(destroy=self.destroy, events=SimpleNamespace(shown=self.shown))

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
        self.shown.fire()


def test_native_boundary_uses_real_auth_and_stops_owned_server(app, monkeypatch, capsys):
    ui = WindowBoundary()
    monkeypatch.setattr(desktop, '_load_webview', lambda: ui)
    app.control.sessions.start(allowed_apps=('notepad',), allowed_categories=('window',))
    assert desktop.run(app, port=0) == 0
    assert app.control.sessions.current().state == 'stopped'
    assert app.voice.conversation.state.value == 'ended'
    assert ui.destroyed is True
    assert ui.kwargs['resizable'] is True
    assert ui.kwargs.get('maximized', False) is False
    assert ui.settings['ALLOW_FILE_URLS'] is False
    assert ui.settings['ALLOW_DOWNLOADS'] is False
    output = capsys.readouterr().out
    assert 'token=' not in output
    assert 0 <= output.index('backend ready') < output.index('desktop window shown')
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
    output = capsys.readouterr().out
    assert 'token=' not in output
    assert 'backend ready' in output
    assert 'desktop window shown' not in output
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


def test_valid_runtime_hud_is_served_when_development_checkout_has_no_assets(app, monkeypatch, tmp_path):
    other = tmp_path / 'development-checkout'
    other.mkdir()
    monkeypatch.setenv('JARVIS_PROJECT_ROOT', str(other))
    ui = WindowBoundary()
    monkeypatch.setattr(desktop, '_load_webview', lambda: ui)
    # The window performs a real bootstrap request and checks the runtime fixture HTML.
    assert desktop.run(app, port=0) == 0
    assert ui.destroyed is True


def test_missing_runtime_hud_refuses_even_if_development_checkout_has_assets(app, monkeypatch, tmp_path):
    other = tmp_path / 'development-checkout'
    dist = other / 'apps' / 'hud' / 'dist'
    dist.mkdir(parents=True)
    (dist / 'index.html').write_text('<title>Other JARVIS copy</title>', encoding='utf-8')
    monkeypatch.setenv('JARVIS_PROJECT_ROOT', str(other))
    monkeypatch.setattr('jarvis.api.server.HUD_ROOT', tmp_path / 'missing-runtime-hud')
    monkeypatch.setattr(desktop, '_load_webview', lambda: pytest.fail('A missing dashboard must stop before WebView'))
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


def test_websocket_shutdown_is_not_reported_as_an_error(app):
    """Closing the app must not log an unhandled cancellation.

    The shell stops the server while a HUD websocket is still waiting for its
    next event. The server cancels that wait, and the handler must treat the
    cancellation as the normal end of a connection rather than letting it
    escape as an unhandled ASGI exception.
    """
    import asyncio

    from jarvis.api.auth import SESSION_COOKIE
    from jarvis.api.server import create_app

    api = create_app(app, port=8765, serve_hud=False)
    bootstrap = api.state.auth.issue_bootstrap()
    redeemed = api.state.auth.redeem_bootstrap(bootstrap)
    assert redeemed is not None, 'the bootstrap token was not redeemed'
    session_token = redeemed[0]

    class FakeWebSocket:
        def __init__(self) -> None:
            self.headers = {'host': '127.0.0.1:8765', 'origin': 'http://127.0.0.1:8765'}
            self.cookies = {SESSION_COOKIE: session_token}

        async def accept(self) -> None:
            return None

        async def send_json(self, payload: object) -> None:
            return None

        async def close(self, code: int = 1000) -> None:
            return None

    endpoint = None
    for route in api.routes:
        if getattr(route, 'path', None) == '/ws/events':
            endpoint = route.endpoint
            break
    assert endpoint is not None, 'the events websocket route is missing'

    async def exercise() -> None:
        task = asyncio.create_task(endpoint(FakeWebSocket()))
        await asyncio.sleep(0.2)
        assert api.state.hub.subscriber_count == 1, 'the websocket did not subscribe'
        task.cancel()
        # The handler swallows the cancellation, so the task ends quietly and
        # the subscriber is released.
        await asyncio.wait_for(task, timeout=5)

    asyncio.run(exercise())
    assert api.state.hub.subscriber_count == 0, 'the websocket did not unsubscribe'


def test_desktop_close_seals_http_intake_before_destroy(app, monkeypatch):
    ui = WindowBoundary()
    states = []

    def destroy():
        with httpx.Client(trust_env=False, timeout=1) as client:
            response = client.get(ui.origin + '/api/status')
            states.append((response.status_code, response.json()['error_code']))
        ui.destroyed = True

    ui.destroy = destroy
    monkeypatch.setattr(desktop, '_load_webview', lambda: ui)
    assert desktop.run(app, port=0) == 0
    assert states == [(503, 'desktop_closing')]
    assert ui.destroyed
    assert not app.repos.is_stopped()


def test_normal_desktop_uses_real_local_routes_and_refuses_unconfigured_model(data_root, monkeypatch):
    from jarvis.__main__ import main

    def inspect(app, *, port):
        assert port == 0
        assert app.orchestrator.router.selected_id == 'local-workflows'
        assert 'mock' not in app.orchestrator.router.adapters()
        assert app.orchestrator.submit('unexpected unsupported request')['task']['error_code'] == 'planner_not_configured'
        snapshot = app.orchestrator.submit('/snapshot')
        assert snapshot['task']['status'] == 'WAITING_APPROVAL'
        assert snapshot['task']['provider_id'] == 'local-workflow'
        assert len(snapshot['actions']) == 3
        return 0

    monkeypatch.setattr(desktop, 'run', inspect)
    assert main(['--root', str(data_root), 'desktop']) == 0


def test_desktop_refuses_explicit_mock_before_opening_state(tmp_path, capsys):
    from jarvis.__main__ import main

    root = tmp_path / 'unused'
    assert main(['--root', str(root), '--provider', 'mock', 'desktop']) == 1
    assert 'desktop_mock_provider' in capsys.readouterr().err
    assert not root.exists()
