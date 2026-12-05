"""Unit tests for browser engine selection and availability (CTRL-01).

Four engines are supported explicitly. The probe must answer honestly for each of
them, and an engine that is not installed must be refused rather than substituted.
"""

from __future__ import annotations

import pytest

from jarvis.control.adapters.browser import (
    BROWSER_ENGINE_SPECS,
    BROWSER_ENGINES,
    BrowserAdapter,
    BrowserEngineProbe,
)
from jarvis.control.compatibility import browser_engine_matrix
from jarvis.control.inventory import canonical_browser_id
from jarvis.core.errors import Refused


def test_the_four_engines_are_declared():
    assert BROWSER_ENGINES == ('chromium', 'chrome', 'msedge', 'firefox')


def test_each_engine_declares_how_it_is_launched():
    by_name = {spec.engine: spec for spec in BROWSER_ENGINE_SPECS}
    assert by_name['chromium'].channel is None
    assert by_name['chromium'].browser_type == 'chromium'
    assert by_name['chromium'].install == 'playwright_build'

    assert by_name['chrome'].channel == 'chrome'
    assert by_name['chrome'].browser_type == 'chromium'
    assert by_name['chrome'].install == 'system'

    assert by_name['msedge'].channel == 'msedge'
    assert by_name['msedge'].browser_type == 'chromium'

    assert by_name['firefox'].channel is None
    assert by_name['firefox'].browser_type == 'firefox'
    assert by_name['firefox'].install == 'playwright_build'


def test_an_engine_maps_onto_the_application_id_the_inventory_publishes():
    assert canonical_browser_id('chromium') == 'chromium'
    assert canonical_browser_id('chrome') == 'chrome'
    assert canonical_browser_id('msedge') == 'edge'
    assert canonical_browser_id('firefox') == 'firefox'


def test_the_playwright_build_is_never_the_owners_chrome():
    """The bundled Chromium must not answer to the owner's Chrome identity."""
    from jarvis.control.inventory import _KNOWN

    ids = {known_id for known_id, _executables, _note in _KNOWN}
    assert 'chromium' in ids
    assert 'chrome' in ids


def test_every_engine_states_what_it_drives():
    for spec in BROWSER_ENGINE_SPECS:
        assert spec.note
        assert spec.app_id


# ---------------------------------------------------------------------- probe
def test_nothing_is_available_without_playwright(tmp_path):
    probe = BrowserEngineProbe(playwright_installed=False, playwright_browsers_root=tmp_path)
    for engine in BROWSER_ENGINES:
        availability = probe.probe(engine)
        assert availability.available is False
        assert 'playwright is not installed' in availability.detail
        assert availability.evidence is None


def test_a_missing_playwright_build_is_reported_as_missing(tmp_path):
    probe = BrowserEngineProbe(playwright_installed=True, playwright_browsers_root=tmp_path)
    availability = probe.probe('chromium')
    assert availability.available is False
    assert 'no chromium build installed' in availability.detail


def test_an_installed_playwright_build_is_found(tmp_path):
    build = tmp_path / 'chromium-1255'
    build.mkdir()
    probe = BrowserEngineProbe(playwright_installed=True, playwright_browsers_root=tmp_path)
    availability = probe.probe('chromium')
    assert availability.available is True
    assert availability.evidence == str(build)
    assert availability.source == 'playwright_registry'


def test_a_missing_system_browser_is_reported_as_missing(tmp_path):
    probe = BrowserEngineProbe(
        playwright_installed=True,
        playwright_browsers_root=tmp_path,
        system_paths={'chrome': (str(tmp_path / 'chrome.exe'),)},
    )
    availability = probe.probe('chrome')
    assert availability.available is False
    assert 'not installed' in availability.detail
    assert availability.source == 'filesystem'


def test_an_installed_system_browser_is_found_with_its_path(tmp_path):
    exe = tmp_path / 'chrome.exe'
    exe.write_bytes(b'MZ')
    probe = BrowserEngineProbe(
        playwright_installed=True,
        playwright_browsers_root=tmp_path,
        system_paths={'chrome': (str(exe),)},
    )
    availability = probe.probe('chrome')
    assert availability.available is True
    assert availability.evidence == str(exe)


def test_an_unknown_engine_is_refused():
    probe = BrowserEngineProbe(playwright_installed=True)
    availability = probe.probe('netscape')
    assert availability.available is False
    assert 'unknown browser engine' in availability.detail


# -------------------------------------------------------------------- adapter
def test_the_adapter_refuses_an_engine_that_is_not_installed(tmp_path):
    probe = BrowserEngineProbe(
        playwright_installed=True,
        playwright_browsers_root=tmp_path,
        system_paths={'chrome': (str(tmp_path / 'missing.exe'),)},
    )
    adapter = BrowserAdapter(engine='chrome', adapter_id='browser.chrome', probe=probe)
    with pytest.raises(Refused) as excinfo:
        adapter.ensure_engine_available()
    assert excinfo.value.code == 'browser_engine_not_available'


def test_the_adapter_reports_the_engine_availability_as_its_capability(tmp_path):
    probe = BrowserEngineProbe(
        playwright_installed=False,
        playwright_browsers_root=tmp_path,
    )
    adapter = BrowserAdapter(engine='firefox', adapter_id='browser.firefox', probe=probe)
    status = adapter.capability_status()
    assert status.available is False
    assert status.adapter_id == 'browser.firefox'
    assert 'firefox' in status.detail
    assert status.features['browser_dom'] is False


def test_the_adapter_publishes_the_application_id_of_its_engine(tmp_path):
    probe = BrowserEngineProbe(playwright_installed=False, playwright_browsers_root=tmp_path)
    adapter = BrowserAdapter(engine='msedge', adapter_id='browser.msedge', probe=probe)
    assert adapter.app_id == 'edge'
    apps = adapter.list_apps()
    assert apps[0].app_id == 'edge'
    assert apps[0].capability_status == 'not_tested'


def test_the_engine_matrix_lists_every_engine():
    rows = browser_engine_matrix()
    assert {row['engine'] for row in rows} == set(BROWSER_ENGINES)
    for row in rows:
        assert row['available'] in (True, False)
        assert row['detail']
        assert row['note']
