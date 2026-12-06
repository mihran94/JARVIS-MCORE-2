"""App entry-point wiring with vendor calls replaced by a failing sentinel."""

import pytest

from jarvis.core.errors import BudgetExceeded, Refused
from jarvis.voice.transports.gemini_live import GeminiLiveTransport


def test_gemini_is_wired_and_zero_cap_refuses_before_transport(app, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Vendor transport must not open")
    monkeypatch.setattr(GeminiLiveTransport, 'open', forbidden)
    app.provider_settings.store_credential('gemini_live', 'local-test-credential')
    app.provider_settings.set_authorised('gemini_live', True)
    row = app.provider_settings.set_cap('gemini_live', 0)
    assert row.transport_available
    assert row.spending_cap == 0
    assert row.credential_present
    with pytest.raises((BudgetExceeded, Refused)):
        app.voice.open_session(provider_id='gemini_live', estimated_cost=0.01)
    provider = app.voice.providers['gemini_live']
    with pytest.raises(Refused, match='cap is zero'):
        provider._transport_factory(None)


def test_current_owner_switch_is_checked_at_dispatch(app, monkeypatch):
    app.provider_settings.store_credential('gemini_live', 'local-test-credential')
    app.provider_settings.set_authorised('gemini_live', True)
    app.provider_settings.set_cap('gemini_live', 1)
    app.provider_settings.set_authorised('gemini_live', False)
    monkeypatch.setattr(GeminiLiveTransport, 'open', lambda *args: pytest.fail("Vendor call"))
    with pytest.raises(Refused, match='not enabled'):
        app.voice.providers['gemini_live']._transport_factory(None)
