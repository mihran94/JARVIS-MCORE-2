"""Playwright browser adapter.

The browser is the most reliable control surface, so it is preferred over
screen-guided input wherever a DOM is available. The context is isolated: no personal
cookies, no persistent profile, no extension access.

Four engines are supported explicitly:

===============  ==========================================================
engine           what it drives
===============  ==========================================================
``chromium``       Playwright's own bundled Chromium build
``chrome``         the owner's installed Google Chrome, through its channel
``msedge``         the owner's installed Microsoft Edge, through its channel
``firefox``        Playwright's own patched Firefox build
===============  ==========================================================

An engine that is not installed is refused. It is never silently substituted with
another one, because a substituted browser is a different application and would
answer to a different owner approval.

Origins are allow-listed by the owning session, so a navigation to an unapproved
origin is refused before the request is made.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...control.exercises import EVIDENCE_ISOLATED_BROWSER
from ...control.inventory import AppInfo, CapabilityStatus, canonical_browser_id
from ...control.models import (
    ActionOutcome,
    ControlAction,
    ControlTarget,
    Geometry,
    Observation,
)
from ...core.errors import Refused
from ...core.ids import new_id
from .base import UnsupportedTarget


@dataclass(frozen=True)
class BrowserEngineSpec:
    """One supported browser engine."""

    engine: str
    label: str
    app_id: str
    #: The Playwright browser type that launches this engine.
    browser_type: str
    #: The installed-brand channel, when the engine is the owner's own browser.
    channel: str | None
    #: ``playwright_build`` (Playwright ships it) or ``system`` (the owner
    #: installed it and Playwright only drives it).
    install: str
    note: str


BROWSER_ENGINE_SPECS: tuple[BrowserEngineSpec, ...] = (
    BrowserEngineSpec(
        engine='chromium',
        label='Playwright Chromium',
        app_id='chromium',
        browser_type='chromium',
        channel=None,
        install='playwright_build',
        note="Playwright's own Chromium build; it is never the owner's installed Chrome",
    ),
    BrowserEngineSpec(
        engine='chrome',
        label='Google Chrome',
        app_id='chrome',
        browser_type='chromium',
        channel='chrome',
        install='system',
        note="the owner's installed Google Chrome, driven through the Playwright channel",
    ),
    BrowserEngineSpec(
        engine='msedge',
        label='Microsoft Edge',
        app_id='edge',
        browser_type='chromium',
        channel='msedge',
        install='system',
        note="the owner's installed Microsoft Edge, driven through the Playwright channel",
    ),
    BrowserEngineSpec(
        engine='firefox',
        label='Playwright Firefox',
        app_id='firefox',
        browser_type='firefox',
        channel=None,
        install='playwright_build',
        note=(
            "Playwright's own patched Firefox build; the owner's installed Firefox is "
            'not driven by it'
        ),
    ),
)

BROWSER_ENGINES: tuple[str, ...] = tuple(spec.engine for spec in BROWSER_ENGINE_SPECS)

BROWSER_ENGINE_BY_NAME: dict[str, BrowserEngineSpec] = {spec.engine: spec for spec in BROWSER_ENGINE_SPECS}

#: Where the owner's own browsers are usually installed.
DEFAULT_SYSTEM_BROWSER_PATHS: dict[str, tuple[str, ...]] = {
    'chrome': (
        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
        r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
        os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe'),
    ),
    'msedge': (
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    ),
}


@dataclass(frozen=True)
class EngineAvailability:
    """Whether one engine can actually be launched on this machine, right now."""

    engine: str
    app_id: str
    label: str
    available: bool
    detail: str
    evidence: str | None = None
    source: str = 'unknown'


class BrowserEngineProbe:
    """An honest per-engine availability probe.

    It answers exactly one question per engine: can this machine launch it now? The
    answer names the evidence it found (a path, a directory) or says plainly that
    the engine is missing. Nothing is assumed from the fact that Playwright is
    installed: a Playwright install without a browser build cannot launch anything.
    """

    def __init__(
        self,
        *,
        playwright_installed: bool | None = None,
        playwright_browsers_root: Path | None = None,
        system_paths: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        self._playwright_installed = playwright_installed
        self._browsers_root = playwright_browsers_root
        self._system_paths = dict(system_paths) if system_paths is not None else dict(DEFAULT_SYSTEM_BROWSER_PATHS)

    # ------------------------------------------------------------------ probes
    def playwright_installed(self) -> bool:
        if self._playwright_installed is not None:
            return bool(self._playwright_installed)
        import importlib.util

        try:
            return importlib.util.find_spec('playwright.sync_api') is not None
        except (ImportError, ValueError):
            return False

    def browsers_root(self) -> Path:
        if self._browsers_root is not None:
            return Path(self._browsers_root)
        configured = os.environ.get('PLAYWRIGHT_BROWSERS_PATH')
        if configured:
            return Path(configured)
        if sys.platform == 'win32':
            return Path(os.path.expandvars(r'%LOCALAPPDATA%\ms-playwright'))
        if sys.platform == 'darwin':
            return Path.home() / 'Library' / 'Caches' / 'ms-playwright'
        return Path.home() / '.cache' / 'ms-playwright'

    def probe(self, engine: str) -> EngineAvailability:
        """Report whether one engine is installed, and why."""
        spec = BROWSER_ENGINE_BY_NAME.get((engine or '').strip().lower())
        if spec is None:
            return EngineAvailability(
                engine=engine,
                app_id='',
                label='',
                available=False,
                detail=f'unknown browser engine {engine!r}; supported: {", ".join(BROWSER_ENGINES)}',
                source='unknown',
            )
        if not self.playwright_installed():
            return EngineAvailability(
                engine=spec.engine,
                app_id=spec.app_id,
                label=spec.label,
                available=False,
                detail='playwright is not installed',
                source='playwright',
            )
        if spec.install == 'playwright_build':
            root = self.browsers_root()
            found = self._find_build(root, spec.engine)
            if found is None:
                return EngineAvailability(
                    engine=spec.engine,
                    app_id=spec.app_id,
                    label=spec.label,
                    available=False,
                    detail=f'playwright has no {spec.engine} build installed (looked in {root})',
                    source='playwright_registry',
                )
            return EngineAvailability(
                engine=spec.engine,
                app_id=spec.app_id,
                label=spec.label,
                available=True,
                detail=f"playwright's {spec.engine} build is installed",
                evidence=str(found),
                source='playwright_registry',
            )
        for candidate in self._system_paths.get(spec.engine, ()):
            path = Path(candidate)
            if path.is_file():
                return EngineAvailability(
                    engine=spec.engine,
                    app_id=spec.app_id,
                    label=spec.label,
                    available=True,
                    detail='the browser is installed on this machine',
                    evidence=str(path),
                    source='filesystem',
                )
        return EngineAvailability(
            engine=spec.engine,
            app_id=spec.app_id,
            label=spec.label,
            available=False,
            detail='the browser is not installed on this machine',
            source='filesystem',
        )

    def _find_build(self, root: Path, engine: str) -> Path | None:
        if not root.is_dir():
            return None
        try:
            entries = sorted(root.iterdir())
        except OSError:
            return None
        for entry in entries:
            if entry.is_dir() and entry.name.startswith(f'{engine}-'):
                return entry
        return None


class BrowserAdapter:
    """DOM-level control of an isolated browser context."""

    #: An isolated browser context proves the DOM adapter, never the owner's browser.
    evidence_kind = EVIDENCE_ISOLATED_BROWSER

    #: The version of this implementation, recorded with every exercise.
    adapter_version = '1.0.0'

    def __init__(
        self,
        *,
        engine: str = 'chromium',
        headless: bool = True,
        adapter_id: str | None = None,
        probe: BrowserEngineProbe | None = None,
    ) -> None:
        self.engine = (engine or 'chromium').strip().lower()
        self.headless = headless
        self.adapter_id = adapter_id or 'browser'
        self.probe = probe or BrowserEngineProbe()
        self.app_id = canonical_browser_id(self.engine)
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._lock = threading.RLock()

    # ------------------------------------------------------------- capabilities
    def engine_availability(self) -> EngineAvailability:
        return self.probe.probe(self.engine)

    def capability_status(self) -> CapabilityStatus:
        availability = self.engine_availability()
        features = {'pointer': False, 'keyboard': False, 'text': False, 'browser_dom': False}
        if availability.available:
            features = {'pointer': True, 'keyboard': True, 'text': True, 'browser_dom': True}
        return CapabilityStatus(
            adapter_id=self.adapter_id,
            available=availability.available,
            detail=f'{self.engine}: {availability.detail}',
            features=features,
        )

    def ensure_engine_available(self) -> EngineAvailability:
        """Refuse an engine that is not installed, rather than substituting another."""
        availability = self.engine_availability()
        if not availability.available:
            raise Refused(
                f'Browser engine {self.engine!r} is not available: {availability.detail}',
                code='browser_engine_not_available',
            )
        return availability

    # ------------------------------------------------------------------ browser
    def _ensure_browser(self) -> Any:
        with self._lock:
            if self._context is not None:
                return self._context
            self.ensure_engine_available()
            spec = BROWSER_ENGINE_BY_NAME.get(self.engine)
            if spec is None:
                raise Refused(f'Unknown browser engine {self.engine!r}', code='browser_engine_not_available')
            from playwright.sync_api import sync_playwright

            self._playwright = sync_playwright().start()
            launcher = getattr(self._playwright, spec.browser_type, None)
            if launcher is None:
                raise Refused(
                    f'Playwright cannot launch a {spec.browser_type} browser',
                    code='browser_engine_not_available',
                )
            options: dict[str, Any] = {'headless': self.headless}
            if spec.channel:
                options['channel'] = spec.channel
            self._browser = launcher.launch(**options)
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
        availability = self.engine_availability()
        spec = BROWSER_ENGINE_BY_NAME.get(self.engine)
        return [
            AppInfo(
                app_id=self.app_id,
                name=f'{spec.label if spec else self.engine} (isolated context)',
                installed=availability.available,
                capability_status='not_tested',
                adapter_available=True,
                note=(
                    f'{spec.note if spec else self.engine}; {availability.detail}; '
                    'not exercised on this machine'
                ),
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

    def _page_for(self, target: ControlTarget, *, initial: bool = False) -> Any:
        context = self._ensure_browser()
        matches = [page for page in context.pages if target.url and page.url == target.url]
        if len(matches) == 1:
            return matches[0]
        if not matches and initial:
            # Only the initial isolated blank document can be used to navigate
            # to a new address. Never choose an unrelated existing tab.
            if not context.pages:
                return context.new_page()
            if len(context.pages) == 1 and context.pages[0].url == 'about:blank':
                return context.pages[0]
        raise UnsupportedTarget('no unique browser page matches the reviewed target')

    @staticmethod
    def _wait_for_document(page: Any) -> None:
        """Wait for the current document to finish loading.

        A submission navigates the page, so a read that arrives while the new
        document is still loading would read the old one. The wait is best
        effort: a page that never settles is reported by the read itself.
        """
        try:
            page.wait_for_load_state('load', timeout=5000)
        except Exception:
            return

    # -------------------------------------------------------------- observation
    def observe(self, target: ControlTarget) -> Observation:
        page = self._page_for(target, initial=True)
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
        kind = action.kind.value
        try:
            page = self._page_for(action.target, initial=kind == 'browser_navigate')
            if page.url != observation.target.url:
                raise UnsupportedTarget('the browser document changed after it was reviewed')
        except UnsupportedTarget as exc:
            return ActionOutcome(ok=False, error_code='no_page', detail=str(exc))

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
                # The read happens on the document the page holds now, so a read
                # that follows a submission reads the new document.
                self._wait_for_document(page)
                text = page.inner_text(selector, timeout=5000) if selector else page.inner_text('body')
                return ActionOutcome(ok=True, detail='read', evidence={'text': text[:400]})
            if kind == 'browser_submit':
                selector = action.selector or (action.target.selector if action.target else None)
                if not selector:
                    return ActionOutcome(ok=False, error_code='missing_selector', detail='submit needs a selector')
                page.click(selector, timeout=5000)
                # A submission may navigate. The action is not finished until the
                # document it produced has loaded, so the read-back that follows
                # it reads the page the submission produced.
                self._wait_for_document(page)
                return ActionOutcome(ok=True, detail='submitted', evidence={'selector': selector, 'url': page.url})
        except Exception as exc:
            return ActionOutcome(ok=False, error_code='browser_action_failed', detail=f'{type(exc).__name__}: {exc}')
        return ActionOutcome(ok=False, error_code='unsupported_action', detail=f'{kind} is not a browser action')

    # ------------------------------------------------------------------- safety
    def release_all(self) -> None:
        """Nothing is held by the DOM adapter; kept for interface parity."""
        return None

    def owner_intervened(self) -> bool:
        return False
