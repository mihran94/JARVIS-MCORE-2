"""The local API must not depend on an optional OpenTelemetry SDK.

FastAPI's native telemetry hooks call into `opentelemetry` on every request. When pip
resolves an SDK whose `get_logger` signature differs, **every request fails** — which is
exactly what happened on CI when a fresh transitive dependency was resolved. JARVIS
exports no telemetry at all, so the integration is switched off explicitly and these
tests pin that decision.
"""

from __future__ import annotations

import pytest

from jarvis.api.server import TELEMETRY_DISABLED, create_app


def test_every_telemetry_signal_is_disabled() -> None:
    assert TELEMETRY_DISABLED == {
        'tracing': False,
        'metrics': False,
        'logs': False,
        'operation_spans': False,
        'auto_configure': False,
    }


def test_a_request_survives_an_incompatible_opentelemetry_sdk(app, monkeypatch) -> None:
    """A broken optional SDK must never take the API down."""
    import opentelemetry._logs as otel_logs

    def broken(*args, **kwargs):
        raise TypeError('get_logger() takes 1 positional argument but 3 were given')

    monkeypatch.setattr(otel_logs, 'get_logger', broken, raising=False)
    monkeypatch.setattr(otel_logs, 'get_logger_provider', broken, raising=False)

    api = create_app(app, port=8765, serve_hud=False)
    from fastapi.testclient import TestClient

    client = TestClient(api, base_url='http://127.0.0.1:8765')
    assert client.get('/health').status_code == 200


def test_an_authenticated_request_also_survives(app, monkeypatch) -> None:
    import opentelemetry._logs as otel_logs

    def broken(*args, **kwargs):
        raise TypeError('get_logger() takes 1 positional argument but 3 were given')

    monkeypatch.setattr(otel_logs, 'get_logger', broken, raising=False)
    monkeypatch.setattr(otel_logs, 'get_logger_provider', broken, raising=False)

    api = create_app(app, port=8765, serve_hud=False)
    from fastapi.testclient import TestClient

    client = TestClient(api, base_url='http://127.0.0.1:8765')
    token = api.state.auth.issue_bootstrap()
    assert client.get(f'/auth/bootstrap?token={token}', follow_redirects=False).status_code == 303
    assert client.get('/api/status').status_code == 200


@pytest.mark.parametrize('signal', ['tracing', 'metrics', 'logs', 'operation_spans', 'auto_configure'])
def test_no_signal_can_be_enabled_by_accident(signal: str) -> None:
    assert TELEMETRY_DISABLED[signal] is False
