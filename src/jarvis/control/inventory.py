"""Installed application inventory and the per-application capability matrix.

Coverage is a goal, not a guarantee. Every application is classified:

``supported``   a reviewed adapter exists and was exercised against it on this machine
``limited``     the adapter is deliberately restricted, whatever the exercise state
``blocked``     must not be driven (secure desktop, elevated, credential surfaces)
``not_tested``  present but never exercised, therefore never claimed as working
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .exercises import CapabilityEvidence, ExerciseLedger, active_ledger

CAPABILITY_SUPPORTED = 'supported'
CAPABILITY_LIMITED = 'limited'
CAPABILITY_BLOCKED = 'blocked'
CAPABILITY_NOT_TESTED = 'not_tested'

#: Process names that must never be driven by the control engine.
#:
#: These are executable stems, without the ``.exe`` suffix, because that is how a live
#: process is compared. A name written with its suffix would never match.
BLOCKED_PROCESS_NAMES: frozenset[str] = frozenset(
    {
        'lsass',
        'csrss',
        'winlogon',
        'consent',
        'credentialui',
        'logonui',
        'securityhealthsystray',
        'securityhealthhost',
        'winsp',
        'spoolsv',
        'services',
        'smss',
    }
)

#: Windows credential entry surfaces that must never receive typed input.
CREDENTIAL_WINDOW_PATTERN = re.compile(
    r'(?i)(credential|password|sign[- ]?in|logon|unlock|pin entry|security|certificate)'
)

#: Applications for which a reviewed adapter exists.
#:
#: The adapter being implemented is not the same as the adapter being exercised. The
#: blueprint is explicit that an untested application is never reported as working, so
#: this table records the *adapter*, and the status is decided separately by whether the
#: adapter was actually exercised against that application on this machine.
#:
#: Format: canonical id, executable names (without the .exe suffix), adapter note.
#:
#: Matching is on the whole executable name, never on a substring of a display name.
#: A substring match would publish "Code::Blocks" as ``vscode`` and "Notepad++" as
#: ``notepad``, which would both advertise an application under another application's
#: identity and silently drop the real one from the inventory.
_KNOWN: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ('chrome', ('chrome',), 'DOM adapter via Playwright; the installed Chrome, own profile only'),
    ('edge', ('msedge',), 'DOM adapter via Playwright; the installed Edge, own profile only'),
    (
        'firefox',
        ('firefox',),
        "the installed Firefox is not driven; Playwright drives its own Firefox build",
    ),
    ('chromium', ('chromium',), "Playwright's own Chromium build; never the owner's Chrome"),
    ('vscode', ('code',), 'UIA and command-palette adapter'),
    ('antigravity', ('antigravity',), 'UIA adapter'),
    ('notepad', ('notepad',), 'UIA text control; safe test application'),
    ('explorer', ('explorer',), 'shell browsing only; elevated windows are blocked'),
    ('word', ('winword',), 'UI Automation only; document content is not read'),
    ('excel', ('excel',), 'UI Automation only; document content is not read'),
    ('powerpoint', ('powerpnt',), 'UI Automation only; document content is not read'),
    ('chatgpt', ('chatgpt',), 'prefer the official API over driving the site'),
    ('gemini', ('gemini',), 'prefer the official API over driving the site'),
    ('minimax', ('minimax',), 'prefer the official API or CLI over driving the site'),
)

#: Display names that identify a known application when no executable name is
#: available. Matched whole, case-insensitively, never as a fragment.
_KNOWN_DISPLAY_NAMES: dict[str, str] = {
    'google chrome': 'chrome',
    'microsoft edge': 'edge',
    'mozilla firefox': 'firefox',
    'visual studio code': 'vscode',
    'google antigravity': 'antigravity',
    'file explorer': 'explorer',
    'windows explorer': 'explorer',
    'microsoft word': 'word',
    'microsoft excel': 'excel',
    'microsoft powerpoint': 'powerpoint',
}

#: Applications whose adapter was exercised against the real application on this machine.
#:
#: Empty by design. A reviewed adapter existing is not evidence that it works; only an
#: actual round trip against the live application is. An application is added here only
#: after an owner-observed run against it, and it is never widened by name matching.
EXERCISED_APPS: frozenset[str] = frozenset()

#: The known applications by their canonical id, with the note each one carries.
#:
#: A declared application adapter names the application it covers by that id, so
#: the known table is consulted with the id as well as with a display name.
_KNOWN_BY_ID: dict[str, str] = {known_id: note for known_id, _executables, note in _KNOWN}

#: Applications that cannot be driven even with an approved session, because the
#: adapter is deliberately restricted. This is a property of the adapter, not of whether
#: it was exercised.
_ALWAYS_LIMITED: frozenset[str] = frozenset(
    {
        'explorer',
        'word',
        'excel',
        'powerpoint',
        'chatgpt',
        'gemini',
        'minimax',
    }
)


#: Known applications for which a reviewed adapter exists.
#:
#: These are the only applications a control session can meaningfully be scoped to:
#: a scope grant that names an application with no adapter would authorise nothing.
#: The AI websites are deliberately absent: for those the official API or CLI is the
#: supported path, not driving the site.
_ADAPTER_APPS: frozenset[str] = frozenset(
    {
        'chrome',
        'edge',
        'firefox',
        'chromium',
        'vscode',
        'antigravity',
        'notepad',
        'explorer',
        'word',
        'excel',
        'powerpoint',
    }
)


class AppInfo(BaseModel):
    model_config = ConfigDict(extra='forbid')

    app_id: str
    name: str
    exe_path: str | None = None
    publisher: str | None = None
    version: str | None = None
    installed: bool = False
    capability_status: str = CAPABILITY_NOT_TESTED
    #: True when a reviewed adapter exists for this application, so a control session
    #: scoped to it can actually drive something.
    adapter_available: bool = False
    note: str = ''
    source: str = 'unknown'
    #: The fact that produced the capability status. A status is never a bare
    #: assertion: it always names where it came from.
    evidence: CapabilityEvidence | None = None


class CapabilityStatus(BaseModel):
    model_config = ConfigDict(extra='forbid')

    adapter_id: str
    available: bool
    detail: str
    features: dict[str, bool] = Field(default_factory=dict)


def slugify(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', name.lower())[:48]


def display_slug(name: str) -> str:
    """A slug for an application's display name that keeps distinguishing marks.

    ``slugify`` would turn "Notepad++" into "notepad", which is the id of a different
    application. The ``+`` is therefore preserved, so "Notepad++" keeps its own id.
    """
    return re.sub(r'[^a-z0-9+]+', '', name.lower())[:48]


def _process_stem(process_name: str | None) -> str:
    """The executable name without its directory or ``.exe`` suffix, lowercased."""
    process = (process_name or '').strip().lower()
    stem = os.path.basename(process)
    if stem.endswith('.exe'):
        stem = stem[:-4]
    return stem


def _known_by_executable(process_name: str | None) -> tuple[str | None, str]:
    """Resolve a known application from its whole executable name."""
    stem = _process_stem(process_name)
    if not stem:
        return None, ''
    for known_id, executables, note in _KNOWN:
        if stem in executables:
            return known_id, note
    return None, ''


def _known_by_display_name(display_name: str | None) -> tuple[str | None, str]:
    """Resolve a known application from its whole display name."""
    name = (display_name or '').strip().lower()
    if not name:
        return None, ''
    known_id = _KNOWN_DISPLAY_NAMES.get(name)
    if known_id is None:
        return None, ''
    for candidate_id, _executables, note in _KNOWN:
        if candidate_id == known_id:
            return known_id, note
    return None, ''


def _inventory_app_id(display_name: str, process_name: str | None = None) -> str:
    """The id an installed program publishes in the inventory.

    A known application keeps its canonical id. Otherwise the display name is used,
    because the registry's ``DisplayIcon`` usually points at a shared uninstaller such
    as ``uninst.exe``: keying on that would collapse many different applications onto
    one id.
    """
    known_id, _note = _known_by_executable(process_name)
    if known_id is None:
        known_id, _note = _known_by_display_name(display_name)
    if known_id is not None:
        return known_id
    return display_slug(display_name)


def canonical_app_id(process_name: str | None = None, window_title: str | None = None) -> str:
    """Resolve a running window to the same application id the inventory publishes.

    The inventory publishes short canonical ids such as ``notepad`` and ``chrome``, and
    the owner approves an application by selecting one of those ids in the HUD. A live
    window, however, is identified by its process name (``notepad.exe``). If the two
    spellings differ, an owner-approved session would never match the real window and
    every action would be refused as out of scope.

    So the process name is resolved in three steps:

    1. through the known-application table, onto its canonical id;
    2. through the installed-program index, which maps a program's process name and
       its display name onto the id that program publishes;
    3. otherwise, onto a stable process-derived id.

    Step 2 is what makes an application outside the known table selectable: the
    inventory publishes that program's id, and the adapter finds the same program by
    its process name.
    """
    known_id, _note = _known_by_executable(process_name)
    if known_id is not None:
        return known_id
    stem = _process_stem(process_name)
    if stem:
        indexed = _installed_process_index().get(stem)
        if indexed:
            return indexed
    if not stem and window_title:
        return display_slug(window_title)
    return display_slug(stem or (process_name or '') or window_title or '')


#: Playwright engine names mapped onto the browser ids the inventory publishes, so a
#: tab in the isolated Playwright context and the owner's own browser window are
#: approved under one name.
PLAYWRIGHT_ENGINE_IDS: dict[str, str] = {
    'chromium': 'chromium',
    'chrome': 'chrome',
    'msedge': 'edge',
    'firefox': 'firefox',
    'webkit': 'webkit',
}


def canonical_browser_id(engine: str) -> str:
    """Resolve a Playwright engine to the application id the inventory publishes."""
    return PLAYWRIGHT_ENGINE_IDS.get(engine.strip().lower(), slugify(engine))


def classify(
    app_id: str,
    display_name: str,
    process_name: str | None,
    window_title: str | None = None,
    *,
    ledger: ExerciseLedger | None = None,
) -> tuple[str, str]:
    """Return ``(capability_status, note)`` for an application."""
    status, note, _evidence = classify_detailed(
        app_id, display_name, process_name, window_title, ledger=ledger
    )
    return status, note


def classify_detailed(
    app_id: str,
    display_name: str,
    process_name: str | None,
    window_title: str | None = None,
    *,
    ledger: ExerciseLedger | None = None,
    known_id: str | None = None,
) -> tuple[str, str, CapabilityEvidence]:
    """Return ``(capability_status, note, evidence)`` for an application.

    The status is never inferred from the application merely being recognised:

    * ``blocked``    - an operating-system or credential surface. Never driven. The
      credential check covers the display name too, so a password manager is blocked
      rather than published as an ordinary application.
    * ``limited``    - the adapter is deliberately restricted, whatever the exercise
      state: the restriction is a property of the adapter, not of the run.
    * ``supported``  - a reviewed adapter exists *and* was really exercised against
      this application on this machine. Only a live exercise counts: a simulated one
      proves the plumbing, never the application.
    * ``not_tested`` - present but never exercised, therefore never claimed as
      working. The note names the adapter that exists for it.

    The third value is the evidence that produced the status, so a status is never a
    bare assertion.

    The ``known_id`` keyword names the known application directly, for a caller
    that already knows it - a declared application adapter, for instance - instead
    of having it resolved from a display name or an executable name.
    """
    if process_name and _process_stem(process_name) in BLOCKED_PROCESS_NAMES:
        return (
            CAPABILITY_BLOCKED,
            'operating-system or credential surface; never driven',
            CapabilityEvidence(
                kind='blocked_surface',
                source='blocked_process_list',
                detail='the executable is on the blocked-process list',
            ),
        )
    if window_title and CREDENTIAL_WINDOW_PATTERN.search(window_title):
        return (
            CAPABILITY_BLOCKED,
            'credential surface; typed input is refused',
            CapabilityEvidence(
                kind='blocked_surface',
                source='window_title',
                detail='the window title matches the credential-surface pattern',
            ),
        )
    if display_name and CREDENTIAL_WINDOW_PATTERN.search(display_name):
        return (
            CAPABILITY_BLOCKED,
            'credential surface; typed input is refused',
            CapabilityEvidence(
                kind='blocked_surface',
                source='display_name',
                detail='the display name matches the credential-surface pattern',
            ),
        )

    if known_id is None:
        known_id, note = _known_by_executable(process_name)
        if known_id is None:
            known_id, note = _known_by_display_name(display_name)
    else:
        note = _KNOWN_BY_ID.get(known_id, '')

    proven = set(EXERCISED_APPS)
    if ledger is not None:
        proven |= set(ledger.proven_app_ids())

    if known_id is None:
        # An application outside the known table can still have been exercised.
        # The evidence is shown, and the status is not upgraded by it: only a
        # live exercise may say supported.
        evidence = ledger.evidence_for(app_id) if ledger is not None and app_id else None
        if evidence is not None:
            if app_id in proven:
                return CAPABILITY_SUPPORTED, 'exercised on this machine', evidence
            return (
                CAPABILITY_NOT_TESTED,
                f'only a {evidence.kind} exercise, so it is not claimed as working',
                evidence,
            )
        if not app_id:
            return (
                CAPABILITY_NOT_TESTED,
                'unrecognised application; not exercised',
                CapabilityEvidence(
                    kind='not_exercised',
                    source='inventory',
                    detail='the application was not recognised',
                ),
            )
        return (
            CAPABILITY_NOT_TESTED,
            'present but never exercised, therefore not claimed as working',
            CapabilityEvidence(
                kind='not_exercised',
                source='inventory',
                detail='no reviewed adapter was exercised against it',
            ),
        )

    if known_id in _ALWAYS_LIMITED:
        return (
            CAPABILITY_LIMITED,
            f'{note}; not exercised on this machine',
            CapabilityEvidence(
                kind='adapter_restricted',
                source='known_table',
                detail='the adapter for this application is deliberately restricted',
            ),
        )

    evidence = ledger.evidence_for(known_id) if ledger is not None else None
    if known_id in proven:
        if evidence is None:
            evidence = CapabilityEvidence(
                kind='live_exercise',
                source='known_table',
                detail='an owner-observed run against this application was recorded',
            )
        return CAPABILITY_SUPPORTED, f'{note}; exercised on this machine', evidence
    if evidence is not None:
        return (
            CAPABILITY_NOT_TESTED,
            f'{note}; only a {evidence.kind} exercise, so it is not claimed as working',
            evidence,
        )
    return (
        CAPABILITY_NOT_TESTED,
        f'{note}; not exercised on this machine',
        CapabilityEvidence(
            kind='not_exercised',
            source='known_table',
            detail='the adapter exists but was never exercised against this application',
        ),
    )


def classify_declared_application(
    app_id: str,
    display_name: str,
    *,
    ledger: ExerciseLedger | None = None,
) -> tuple[str, str, CapabilityEvidence]:
    """Classify a declared application adapter by the application id it names.

    A declared adapter names the application it covers by that application's
    canonical id, so the known table is consulted with the id rather than with a
    display name. The rules are the inventory's own: a deliberately restricted
    adapter stays restricted whatever was exercised, a credential surface stays
    blocked, and only a live exercise may say supported.
    """
    if display_name and CREDENTIAL_WINDOW_PATTERN.search(display_name):
        return (
            CAPABILITY_BLOCKED,
            'credential surface; typed input is refused',
            CapabilityEvidence(
                kind='blocked_surface',
                source='display_name',
                detail='the display name matches the credential-surface pattern',
            ),
        )
    known = app_id if app_id in _KNOWN_BY_ID else None
    return classify_detailed(app_id, display_name, None, None, ledger=ledger, known_id=known)


def _windows_installed_apps(ledger: ExerciseLedger | None = None) -> list[AppInfo]:
    """Read installed programs from the registry. Read-only; never touches the old project."""
    if os.name != 'nt':
        return []
    try:
        import winreg
    except ImportError:  # pragma: no cover - Windows only
        return []

    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'),
        (winreg.HKEY_CURRENT_USER, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
    )
    found: dict[str, AppInfo] = {}
    for hive, path in roots:
        try:
            key = winreg.OpenKey(hive, path)
        except OSError:
            continue
        try:
            index = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(key, sub_name) as sub:
                        def value(name: str) -> str:
                            try:
                                return str(winreg.QueryValueEx(sub, name)[0])
                            except OSError:
                                return ''

                        display = value('DisplayName')
                        if not display:
                            continue
                        exe_path = value('DisplayIcon').split(',')[0] or None
                        process = os.path.basename(exe_path) if exe_path else None
                        # The id is derived from the program's own name, not from the
                        # shared uninstaller the registry usually points at, so it stays
                        # unique per application and matches the id the live adapter
                        # resolves from the same program's process name.
                        app_id = _inventory_app_id(display, process)
                        status, note, evidence = classify_detailed(
                            app_id, display, process, ledger=ledger
                        )
                        found.setdefault(
                            app_id,
                            AppInfo(
                                app_id=app_id,
                                name=display,
                                exe_path=exe_path,
                                publisher=value('Publisher') or None,
                                version=value('DisplayVersion') or None,
                                installed=True,
                                capability_status=status,
                                adapter_available=app_id in _ADAPTER_APPS,
                                note=note,
                                source='registry',
                                evidence=evidence,
                            ),
                        )
                except OSError:
                    continue
        finally:
            key.Close()
    return list(found.values())


def _well_known_apps(ledger: ExerciseLedger | None = None) -> list[AppInfo]:
    """Applications the control engine can drive, checked against the filesystem."""
    candidates: list[tuple[str, str, tuple[str, ...]]] = [
        ('chrome', 'Google Chrome', (
            r'C:\Program Files\Google\Chrome\Application\chrome.exe',
            r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
        )),
        ('edge', 'Microsoft Edge', (
            r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
            r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
        )),
        ('firefox', 'Mozilla Firefox', (
            r'C:\Program Files\Mozilla Firefox\firefox.exe',
        )),
        ('vscode', 'Visual Studio Code', (
            r'C:\Program Files\Microsoft VS Code\Code.exe',
            os.path.expandvars(r'%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe'),
        )),
        ('notepad', 'Notepad', (r'C:\Windows\System32\notepad.exe',)),
        ('antigravity', 'Google Antigravity', (
            os.path.expandvars(r'%LOCALAPPDATA%\Programs\Antigravity\Antigravity.exe'),
            r'C:\Program Files\Google\Antigravity\Antigravity.exe',
        )),
    ]
    apps: list[AppInfo] = []
    for app_id, name, paths in candidates:
        exe = next((p for p in paths if os.path.isfile(p)), None)
        status, note, evidence = classify_detailed(
            app_id, name, os.path.basename(exe) if exe else None, ledger=ledger
        )
        apps.append(
            AppInfo(
                app_id=app_id,
                name=name,
                exe_path=exe,
                installed=exe is not None,
                capability_status=status if exe else CAPABILITY_NOT_TESTED,
                adapter_available=app_id in _ADAPTER_APPS,
                # The classification note is kept even when the application is not
                # installed here: it names the limits of the adapter, which the
                # register publishes beside the evidence.
                note=note if exe else f'{note}; not installed on this machine',
                source='filesystem',
                evidence=evidence,
            )
        )
    return apps


def build_inventory(
    *,
    include_registry: bool = True,
    ledger: ExerciseLedger | None = None,
) -> list[AppInfo]:
    """Installed application inventory with a capability status for each.

    The ledger is the evidence of what was really exercised. When it is not given,
    the ledger bound to this process is used, so the inventory published by the API
    reflects the exercises the running engine actually performed.
    """
    if ledger is None:
        ledger = active_ledger()
    apps: dict[str, AppInfo] = {}
    for app in _well_known_apps(ledger):
        apps[app.app_id] = app
    if include_registry:
        for app in _windows_installed_apps(ledger):
            apps.setdefault(app.app_id, app)
    return sorted(apps.values(), key=lambda item: (not item.installed, item.name.lower()))


#: Cache of process stem -> inventory application id, so a running window resolves to
#: the same id the inventory publishes without re-reading the registry for every window.
_INSTALLED_INDEX: dict[str, str] | None = None


#: Executable names that are shared by many installers and therefore identify no
#: particular application. They are never used as an alias.
_GENERIC_EXE_STEMS: frozenset[str] = frozenset(
    {
        'uninst',
        'uninstall',
        'uninstaller',
        'setup',
        'installer',
        'install',
        'update',
        'updater',
        'remove',
        'cleanup',
    }
)


def _installed_process_index() -> dict[str, str]:
    """Map a process name stem onto the application id the inventory publishes.

    Two aliases are registered for each installed program: the stem of the executable
    it was registered with, and the slug of its display name. The second alias is what
    lets a running window whose process name differs from the registered executable
    still resolve to the id the HUD published for that program.

    Generic installer stems are skipped: many programs register ``uninst.exe``, so such
    a stem identifies no particular application and must not shadow a real one.

    Built from the raw registry scan and the well-known table, never through
    ``build_inventory`` itself, so resolving an id cannot recurse back into the scan.
    """
    global _INSTALLED_INDEX
    if _INSTALLED_INDEX is None:
        # The empty mapping is installed first as a re-entrancy guard.
        _INSTALLED_INDEX = {}
        index: dict[str, str] = {}
        entries: list[AppInfo] = list(_well_known_apps())
        if os.name == 'nt':
            entries.extend(_windows_installed_apps())
        for app in entries:
            aliases = {display_slug(app.name)}
            exe = app.exe_path
            if exe:
                stem = _process_stem(exe)
                if stem and stem not in _GENERIC_EXE_STEMS:
                    aliases.add(stem)
            for alias in aliases:
                if alias and alias not in index:
                    index[alias] = app.app_id
        _INSTALLED_INDEX = index
    return _INSTALLED_INDEX


def adapter_capabilities() -> dict[str, Any]:
    """What the running machine can actually do, for the HUD and the doctor."""
    status: dict[str, Any] = {
        'platform': sys.platform,
        'uia': False,
        'screen_capture': False,
        'browser_dom': False,
        'clipboard': False,
    }
    try:
        import pywinauto  # noqa: F401

        status['uia'] = True
    except ImportError:
        status['uia'] = False
    try:
        import mss  # noqa: F401

        status['screen_capture'] = True
    except ImportError:
        status['screen_capture'] = False
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401

        status['browser_dom'] = True
    except ImportError:
        status['browser_dom'] = False
    try:
        import win32clipboard  # noqa: F401

        status['clipboard'] = True
    except ImportError:
        status['clipboard'] = False
    try:
        import pytesseract  # noqa: F401

        status['ocr'] = True
    except ImportError:
        status['ocr'] = False
    return status


def default_workspace() -> Path:
    return Path(os.path.expandvars(r'%LOCALAPPDATA%\JarvisMCore2\control'))
