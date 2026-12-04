"""Shared fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.app import App
from support import REPORT_GOAL, approve_all, pending_actions


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    return tmp_path / 'data'


@pytest.fixture
def app(data_root: Path):
    with App.open(data_root) as instance:
        yield instance


@pytest.fixture
def orchestrator(app):
    return app.orchestrator


@pytest.fixture
def report_task(orchestrator):
    """A planned task with one R0 action and one R1 action awaiting approval."""
    return orchestrator.submit(REPORT_GOAL)


@pytest.fixture
def queued_report_task(orchestrator, report_task):
    """The same task after the owner approved every pending action."""
    assert pending_actions(report_task), 'expected at least one action awaiting approval'
    return approve_all(orchestrator, report_task)


@pytest.fixture
def api_factory(app):
    """Build a TestClient. ``authenticated=False`` skips the bootstrap handshake."""
    from fastapi.testclient import TestClient

    from jarvis.api.server import create_app

    api = create_app(app, port=8765, serve_hud=True)

    def build(*, authenticated: bool = True):
        client = TestClient(api, base_url='http://127.0.0.1:8765')
        if not authenticated:
            return client, None
        token = api.state.auth.issue_bootstrap()
        response = client.get(f'/auth/bootstrap?token={token}', follow_redirects=False)
        assert response.status_code == 303, response.text
        csrf = client.get('/api/session').json()['csrf_token']
        return client, csrf

    yield build
    api.state.hub = None


@pytest.fixture
def api_client(api_factory):
    return api_factory()


def _apply_product_telemetry_default() -> None:
    """Make every FastAPI app built in the test process behave like the product app.

    FastAPI's native OpenTelemetry hooks call into an optional SDK whose signature varies
    between releases, and an incompatible SDK breaks *every request* with
    ``get_logger() takes 1 positional argument but 3 were given``. The product disables
    telemetry explicitly in :func:`jarvis.api.server.create_app`; a test that builds its
    own ``FastAPI()`` must not silently re-enable it, so the same default is applied here.
    """
    import functools

    import fastapi

    from jarvis.api.server import TELEMETRY_DISABLED

    original = fastapi.FastAPI.__init__
    if getattr(original, '_jarvis_telemetry_default', False):
        return

    @functools.wraps(original)
    def patched(self, *args, **kwargs):
        kwargs.setdefault('telemetry', TELEMETRY_DISABLED)
        return original(self, *args, **kwargs)

    patched._jarvis_telemetry_default = True  # type: ignore[attr-defined]
    fastapi.FastAPI.__init__ = patched


_apply_product_telemetry_default()
