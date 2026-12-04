"""Playwright browser adapter.

The browser is the most reliable control surface, so it is preferred over screen-guided
input wherever a DOM is available. The context is isolated: no personal cookies, no
persistent profile, no extension access.

Origins are allow-listed by the owning session, so a navigation to an unapproved origin
is refused before the request is made.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from ...control.inventory import AppInfo, CapabilityStatus, canonical_browser_id
from ...control.models import (
    ActionOutcome,
    ControlAction,
    ControlTarget,
    Geometry,
    Observation,
)
from ...core.ids import new_id
from .base import UnsupportedTarget


def _origin(url: str) -> str | None:
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.scheme and parts.netloc:
        return f'{parts.scheme}://{parts.netloc}'
    return None


class BrowserAdapter:
    """DOM-level control of an isolated browser context."""

    adapter_id = 'browser'

    def __init__(self, *, engine: str = 'chromium', headless: bool = True) -> None:
        self.engine = engine
        self.headless = headless
        self.app_id = canonical_browser_id(engine)
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._lock = threading.RLock()

    # ------------------------------------------------------------- capabilities
    def capability_status(self) -> CapabilityStatus:
        available = False
        detail = 'playwright is not installed'
        features = {'pointer': False, 'keyboard': False, 'text': False, 'browser_dom': False}
        try:
            import importlib.util

            if importlib.util.find_spec('playwright.sync_api') is not None:
                available = True
                detail = 'playwright is installed; a browser must be launched on first use'
                features = {'pointer': True, 'keyboard': True, 'text': True, 'browser_dom': True}
        except (ImportError, ValueError):
            pass
        return CapabilityStatus(adapter_id=self.adapter_id, available=available, detail=detail, features=features)

    # ------------------------------------------------------------------ browser
    def _ensure_browser(self) -> Any:
        with self._lock:
            if self._context is not None:
                return self._context
            from playwright.sync_api import sync_playwright

            self._playwright = sync_playwright().start()
            launcher = getattr(self._playwright, self.engine, self._playwright.chromium)
            self._browser = launcher.launch(headless=self.headless)
            # A fresh context: no personal cookies, no extensions, no stored state.
            self._context = self._browser.new_context()
            return self._context

    def close(self) -> None:
        with self._lock:
            for closer in (self._context, self._browser):
                try:
                    if closer is not None:
                        closer.close()
                except Exception:
                    pass
            try:
                if self._playwright is not None:
                    self._playwright.stop()
            except Exception:
                pass
            self._playwright = None
            self._browser = None
            self._context = None

    # ------------------------------------------------------------------ targets
    def list_apps(self) -> list[AppInfo]:
        return [
            AppInfo(
                app_id=self.app_id,
                name=f'Playwright {self.engine}',
                installed=True,
                capability_status='not_tested',
                adapter_available=True,
                note='isolated context, no personal cookies; not exercised on this machine',
                source='playwright',
            )
        ]

    def list_targets(self) -> list[ControlTarget]:
        try:
            context = self._ensure_browser()
            pages = context.pages
        except Exception:
            return []
        targets: list[ControlTarget] = []
        for page in pages:
            try:
                url = page.url
                targets.append(
                    ControlTarget(
                        target_id=new_id('tab'),
                        app_id=self.app_id,
                        kind='tab',
                        window_title=page.title()[:120],
                        geometry=Geometry(left=0, top=0, width=1280, height=720),
                        foreground=True,
                        url=url,
                    )
                )
            except Exception:
                continue
        return targets

    def _page_for(self, target: ControlTarget) -> Any:
        context = self._ensure_browser()
        for page in context.pages:
            try:
                if page.url == target.url or target.url is None:
                    return page
            except Exception:
                continue
        if context.pages:
            return context.pages[-1]
        raise UnsupportedTarget('no browser page matches the target')

    # -------------------------------------------------------------- observation
    def observe(self, target: ControlTarget) -> Observation:
        page = self._page_for(target)
        focused = None
        try:
            focused = page.evaluate(
                "() => { const a = document.activeElement; return a ? (a.tagName + (a.id ? '#'+a.id : '')) : null; }"
            )
        except Exception:
            focused = None
        return Observation(
            observation_id=new_id('obs'),
            target=target.model_copy(update={'url': page.url}),
            observed_at=time.time(),
            generation=0,
            dpi_scale=1.0,
            focused_control=focused,
            tree_digest=None,
            note=None,
        )

    # -------------------------------------------------------------------- input
    def perform(self, action: ControlAction, observation: Observation) -> ActionOutcome:
        try:
            page = self._page_for(action.target)
        except UnsupportedTarget as exc:
            return ActionOutcome(ok=False, error_code='no_page', detail=str(exc))

        kind = action.kind.value
        try:
            if kind == 'browser_navigate':
                if not action.url:
                    return ActionOutcome(ok=False, error_code='missing_url', detail='navigation needs a url')
                page.goto(action.url, wait_until='load')
                return ActionOutcome(ok=True, detail='navigated', evidence={'url': page.url})
            if kind == 'browser_click':
                selector = action.selector or (action.target.selector if action.target else None)
                if not selector:
                    return ActionOutcome(ok=False, error_code='missing_selector', detail='click needs a selector')
                page.click(selector, timeout=5000)
                return ActionOutcome(ok=True, detail='clicked', evidence={'selector': selector})
            if kind == 'browser_type':
                selector = action.selector or (action.target.selector if action.target else None)
                if not selector:
                    return ActionOutcome(ok=False, error_code='missing_selector', detail='type needs a selector')
                page.fill(selector, action.text or '', timeout=5000)
                return ActionOutcome(ok=True, detail='typed', evidence={'selector': selector})
            if kind == 'browser_scroll':
                page.mouse.wheel(0, int(action.scroll_amount or 0))
                return ActionOutcome(ok=True, detail='scrolled')
            if kind == 'browser_read':
                selector = action.selector or (action.target.selector if action.target else None)
                text = page.inner_text(selector, timeout=5000) if selector else page.inner_text('body')
                return ActionOutcome(ok=True, detail='read', evidence={'text': text[:400]})
            if kind == 'browser_submit':
                selector = action.selector or (action.target.selector if action.target else None)
                if not selector:
                    return ActionOutcome(ok=False, error_code='missing_selector', detail='submit needs a selector')
                page.click(selector, timeout=5000)
                return ActionOutcome(ok=True, detail='submitted', evidence={'selector': selector})
        except Exception as exc:
            return ActionOutcome(ok=False, error_code='browser_action_failed', detail=f'{type(exc).__name__}: {exc}')
        return ActionOutcome(ok=False, error_code='unsupported_action', detail=f'{kind} is not a browser action')

    # ------------------------------------------------------------------- safety
    def release_all(self) -> None:
        """Nothing is held by the DOM adapter; kept for interface parity."""
        return None

    def owner_intervened(self) -> bool:
        return False
