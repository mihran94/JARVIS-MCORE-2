from types import SimpleNamespace

import pytest

from jarvis.control.adapters.browser import BrowserAdapter
from jarvis.control.models import ControlTarget
from jarvis.control.adapters.base import UnsupportedTarget


def test_an_unrelated_tab_is_not_selected(monkeypatch):
    browser = BrowserAdapter()
    page = SimpleNamespace(url='http://127.0.0.1:8000/unrelated')
    monkeypatch.setattr(browser, '_ensure_browser', lambda: SimpleNamespace(pages=[page]))
    target = ControlTarget(kind='tab', target_id='reviewed', app_id='chromium',
                           url='http://127.0.0.1:8000/reviewed')
    with pytest.raises(UnsupportedTarget):
        browser.observe(target)


def test_duplicate_matching_tabs_are_ambiguous(monkeypatch):
    browser = BrowserAdapter()
    url = 'http://127.0.0.1:8000/reviewed'
    monkeypatch.setattr(browser, '_ensure_browser', lambda: SimpleNamespace(
        pages=[SimpleNamespace(url=url), SimpleNamespace(url=url)]))
    target = ControlTarget(kind='tab', target_id='reviewed', app_id='chromium', url=url)
    with pytest.raises(UnsupportedTarget):
        browser.observe(target)
