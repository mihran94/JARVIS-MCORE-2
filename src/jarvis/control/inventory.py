"""Installed application inventory and the per-application capability matrix.

Coverage is a goal, not a guarantee. Every application is classified:

``supported``   a reviewed adapter exists and was exercised
``limited``    usable but with a named restriction
``blocked``    must not be driven (secure desktop, elevated, credential surfaces)
``not_tested``  present but never exercised, therefore never claimed as working
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

CAPABILITY_SUPPORTED = 'supported'
CAPABILITY_LIMITED = 'limited'
CAPABILITY_BLOCKED = 'blocked'
CAPABILITY_NOT_TESTED = 'not_tested'

#: Process names that must never be driven by the control engine.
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
        'winsp.exe',
        'spoolsv',
        'services',
        'smss',
    }
)

#: Windows credential entry surfaces that must never receive typed input.
CREDENTIAL_WINDOW_PATTERN = re.compile(
    r'(?i)(credential|password|sign[- ]?in|logon|unlock|pin entry|security|certificate)'
)

#: Known applications: canonical id, display names, capability status, note.
_KNOWN: tuple[tuple[str, tuple[str, ...], str, str], ...] = (
    ('chrome', ('chrome', 'google chrome'), CAPABILITY_SUPPORTED, 'DOM adapter via Playwright; own profile only'),
    ('edge', ('msedge', 'microsoft edge'), CAPABILITY_SUPPORTED, 'DOM adapter via Playwright; own profile only'),
    ('firefox', ('firefox', 'mozilla firefox'), CAPABILITY_SUPPORTED, 'DOM adapter via Playwright; own profile only'),
    ('vscode', ('code', 'visual studio code'), CAPABILITY_SUPPORTED, 'UIA and command-palette adapter'),
    ('antigravity', ('antigravity', 'google antigravity'), CAPABILITY_LIMITED, 'not installed or not exercised here'),
    ('notepad', ('notepad',), CAPABILITY_SUPPORTED, 'UIA text control; safe test application'),
    ('explorer', ('explorer',), CAPABILITY_LIMITED, 'shell browsing only; elevated windows are blocked'),
    ('word', ('winword',), CAPABILITY_LIMITED, 'UI Automation only; document content is not read'),
    ('excel', ('excel',), CAPABILITY_LIMITED, 'UI Automation only; document content is not read'),
    ('powerpoint', ('powerpnt',), CAPABILITY_LIMITED, 'UI Automation only; document content is not read'),
    ('chatgpt', ('chatgpt',), CAPABILITY_LIMITED, 'prefer the official API over driving the site'),
    ('gemini', ('gemini',), CAPABILITY_LIMITED, 'prefer the official API over driving the site'),
    ('minimax', ('minimax',), CAPABILITY_LIMITED, 'prefer the official API or CLI over driving the site'),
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
    note: str = ''
    source: str = 'unknown'


class CapabilityStatus(BaseModel):
    model_config = ConfigDict(extra='forbid')

    adapter_id: str
    available: bool
    detail: str
    features: dict[str, bool] = Field(default_factory=dict)


def slugify(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', name.lower())[:48]


def classify(app_id: str, display_name: str, process_name: str | None, window_title: str | None = None) -> tuple[str, str]:
    """Return ``(capability_status, note)`` for an application."""
    haystack = ' '.join(part for part in (app_id, display_name, process_name) if part).lower()
    if process_name and process_name.lower() in BLOCKED_PROCESS_NAMES:
        return CAPABILITY_BLOCKED, 'operating-system or credential surface; never driven'
    if window_title and CREDENTIAL_WINDOW_PATTERN.search(window_title):
        return CAPABILITY_BLOCKED, 'credential surface; typed input is refused'
    for _known_id, names, status, note in _KNOWN:
        if any(name.lower() in haystack for name in names):
            return status, note
    if not app_id:
        return CAPABILITY_NOT_TESTED, 'unrecognised application; not exercised'
    return CAPABILITY_NOT_TESTED, 'present but never exercised, therefore not claimed as working'


def _windows_installed_apps() -> list[AppInfo]:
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
                        app_id = slugify(exe_path or display)
                        status, note = classify(app_id, display, os.path.basename(exe_path) if exe_path else None)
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
                                note=note,
                                source='registry',
                            ),
                        )
                except OSError:
                    continue
        finally:
            key.Close()
    return list(found.values())


def _well_known_apps() -> list[AppInfo]:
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
        status, note = classify(app_id, name, os.path.basename(exe) if exe else None)
        apps.append(
            AppInfo(
                app_id=app_id,
                name=name,
                exe_path=exe,
                installed=exe is not None,
                capability_status=status if exe else CAPABILITY_NOT_TESTED,
                note=note if exe else 'not installed on this machine',
                source='filesystem',
            )
        )
    return apps


def build_inventory(*, include_registry: bool = True) -> list[AppInfo]:
    """Installed application inventory with a capability status for each."""
    apps: dict[str, AppInfo] = {}
    for app in _well_known_apps():
        apps[app.app_id] = app
    if include_registry:
        for app in _windows_installed_apps():
            apps.setdefault(app.app_id, app)
    return sorted(apps.values(), key=lambda item: (not item.installed, item.name.lower()))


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
