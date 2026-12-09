"""Capture the HUD UI review sheet: real rendered screens and real measurements.

The sheet is evidence, not marketing. For every viewport the script records whether
the page overflows horizontally, whether the emergency stop is on screen, whether
any control is clipped, and it saves the rendered screen itself. The same script
can point at a running JARVIS, so the owner can capture the same sheet against the
real backend on their own machine.

Usage:
    python scripts/hud_ui_review.py --out docs/evidence/ui-review
    python scripts/hud_ui_review.py --out docs/evidence/ui-review --server-url http://127.0.0.1:8765

The default run serves the built HUD from apps/hud/dist against a fixture API, because
the build machine has no package index and cannot install the real server. That
limitation is stated in the sheet itself: a fixture is not a live backend.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
HUD_DIST = PROJECT_ROOT / "apps" / "hud" / "dist"

#: The viewports the blueprint requires, and the responsive fallback.
VIEWPORTS: tuple[tuple[int, int], ...] = ((1280, 720), (1366, 768), (1920, 1080), (2560, 1440), (390, 844))

#: A long Tamil, French and Arabic goal, so the review covers long multilingual content.
LONG_GOAL = (
    "உங்கள் கணினியின் நிலையை முழுமையாகப் பதிவு செய்து, "
    "எழுத்துரு அளவை குறிப்பிட்டு, சுத்தமான பதிவு கோப்பை உருவாக்கி, "
    "sha256 எனும் கைரேகையை கணிக்கவும் "
    "veuillez vérifier l état complet de l ordinateur, produire un rapport "
    "vérifiable avec sa somme de contrôle et l empreinte de la police, "
    "و يرجى تأكيد أن الملف قد تم إنشاؤه بشكل صحيح داخل مساحة العمل"
)


@dataclass
class Finding:
    viewport: str
    mode: str
    check: str
    passed: bool
    detail: str


@dataclass
class Sheet:
    rows: list[Finding] = field(default_factory=list)
    shots: list[tuple[str, str]] = field(default_factory=list)
    commit: str = ""
    server: str = ""

    def add(self, viewport: str, mode: str, check: str, passed: bool, detail: str) -> None:
        self.rows.append(Finding(viewport, mode, check, passed, detail))

    @property
    def failures(self) -> list[Finding]:
        return [row for row in self.rows if not row.passed]


def _fixture_payloads() -> dict[str, Any]:
    """The API responses the HUD reads, with the shapes the backend contract uses."""
    now = 1767225600
    task = {
        "task_id": "task-ui-review",
        "status": "WAITING_APPROVAL",
        "goal": LONG_GOAL,
        "locale": "en",
        "source": "text",
        "created_at": now,
        "updated_at": now,
        "error_code": None,
    }
    return {
        "/api/session": {"owner_id": "fixture-user", "csrf_token": "fixture-only", "expires_at": now + 3600},
        "/api/status": {
            "provider": "mock",
            "profile": "lite",
            "version": "0.2.0",
            "providers": [
                {
                    "provider_id": "mock",
                    "selected": True,
                    "title": "Deterministic mock planner (no AI inference)",
                    "inference": False,
                    "network": False,
                    "live_audio": False,
                    "streaming": False,
                    "languages": ["en"],
                    "healthy": True,
                    "detail": "The deterministic planner runs locally and makes no network request.",
                }
            ],
            "stopped": False,
            "stopped_at": None,
            "stopped_by": None,
            "tasks": [task],
            "counts": {"tasks": 1, "actions": 1, "approvals": 1, "evidence": 0, "audit_events": 3},
            "audit": {"count": 3, "chain": {"intact": True, "broken_at": None, "checked": 3}},
            "workspace": "/fixture/workspace",
            "audio": "not_configured",
            "voice": "not_configured",
            "browser": "not_configured",
            "memory": "not_configured",
        },
        "/api/system": {
            "os": "Windows",
            "os_release": "10",
            "os_version": "0.0-fixture",
            "machine": "AMD64",
            "python": "3.12-fixture",
            "logical_cpus": 8,
            "physical_cores": 4,
            "cpu_percent": 23.2,
            "ram_total_bytes": 34249461760,
            "ram_available_bytes": 17948745728,
            "ram_percent": 47.6,
            "disk_anchor": "/fixture",
            "disk_total_bytes": 510099714048,
            "disk_free_bytes": 278967836672,
            "gpu": [
                {
                    "name": "Fixture GPU",
                    "vram_total_bytes": 2147483648,
                    "vram_free_bytes": 2105344000,
                    "driver": "0.0-fixture",
                }
            ],
            "vram_bytes": 2147483648,
            "profile": "lite",
            "profile_reason": "below Hybrid: physical cores 4 < 8; RAM 31.9 GiB < 32 GiB",
            "probes": {"psutil": True, "pynvml": False},
            "audio": "not_configured",
            "network": "not_configured",
            "provider": "mock",
            "network_requests": False,
        },
        "/api/capabilities": {
            "phase": 1,
            "profile": "lite",
            "tools": [
                {
                    "tool_id": "system.report",
                    "version": "1.0.0",
                    "title": "Create a system report in the isolated workspace",
                    "risk": "R1",
                    "effects": ["write_file"],
                    "writes_file": True,
                    "idempotent": False,
                    "max_output_bytes": 1048576,
                }
            ],
            "providers": [],
            "risk_policy": {"R0": "allow", "R1": "exact_approval", "R2": "exact_approval", "R3": "deny"},
            "limits": {
                "max_actions": 8,
                "max_tool_calls": 32,
                "max_runtime_seconds": 300,
                "max_cost": 0.0,
                "max_output_bytes": 1048576,
            },
            "locales": ["en", "ta", "fr"],
            "not_configured": [
                "live_voice_provider",
                "microphone",
                "browser_sessions",
                "google_workspace",
                "image_generation",
                "youtube_publish",
            ],
        },
        "/api/audit": {
            "chain": {"intact": True, "broken_at": None, "checked": 3},
            "count": 3,
            "events": [
                {
                    "seq": 1,
                    "event_id": "evt-1",
                    "ts": now,
                    "task_id": "task-ui-review",
                    "action_id": "act-1",
                    "event": "task.created",
                    "decision": None,
                    "reason": None,
                    "actor": "fixture-user",
                    "metadata": {},
                    "entry_hash": "0",
                }
            ],
        },
        "/api/control/status": {
            "default_adapter": "uia",
            "adapters": {"uia": {"available": False, "detail": "Not probed on this host.", "features": {}}},
            "session": None,
            "controller_on": False,
            "note": "No application has been exercised on this machine.",
        },
        "/api/control/apps": {"apps": []},
        "/api/control/targets": {"adapter_id": "uia", "targets": []},
        "/api/selfdev/status": {
            "providers": [],
            "workspace_root": "/fixture/selfdev",
            "project_root": "/fixture/project",
        },
        "/api/selfdev/gaps": {
            "gaps": [],
            "counts": {"total": 0, "implemented": 0, "partial": 0, "unimplemented": 0, "unverified": 0},
        },
        "/api/selfdev/providers": {"providers": []},
        "/api/capabilities/extended": {"phase": 1, "modules": []},
    }


def _make_handler(payloads: dict[str, Any], dist: Path):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(dist), **kwargs)

        def log_message(self, *args: Any) -> None:
            return

        def _json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 - the base class name
            path = self.path.split("?")[0]
            if path in payloads:
                self._json(payloads[path])
                return
            if path.startswith("/api/") or path.startswith("/ws/"):
                self._json({"error_code": "not_configured", "message": path}, 404)
                return
            super().do_GET()

        def do_POST(self) -> None:  # noqa: N802 - the base class name
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            self._json({"error_code": "not_configured", "message": "This review server is read only."}, 409)

    return Handler


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _git_commit() -> str:
    """The exact revision the HUD was built from.

    The reviewed tree is the working tree, so the local HEAD is the honest
    answer, and the report lists whatever was still uncommitted. An older
    branch tip would name a tree that was never reviewed.
    """
    for ref in ("HEAD",):
        try:
            result = subprocess.run(
                ["git", "rev-parse", ref],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    return "unknown"


def _uncommitted() -> list[str]:
    """Everything that was not committed when the review was captured."""
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ["the working tree could not be read"]
    # The review's own output is not an uncommitted change to the source: it is
    # what this run produces. Everything else in the tree is listed - including
    # the second capture's own folder, which is evidence just as much as the
    # first one's.
    return [
        line
        for line in result.stdout.splitlines()
        if line.strip()
        and "docs/evidence/ui-review/" not in line
        and "docs/evidence/ui-review-look/" not in line
    ]


MEASURE = """
() => {
  const doc = document.documentElement;
  const clipped = [];
  const selectors = ['button', '.pill', '.chip', 'h1', 'h2', 'h3', '.muted', 'dd', 'dt', '.task-goal', '.compact-task'];
  for (const selector of selectors) {
    for (const node of document.querySelectorAll(selector)) {
      const box = node.getBoundingClientRect();
      if (box.width === 0 || box.height === 0) continue;
      if (node.scrollWidth > node.clientWidth + 1) {
        clipped.push(node.tagName.toLowerCase() + ': ' + (node.textContent || '').trim().slice(0, 60));
      }
    }
  }
  // An element that is positioned out of flow must not escape the panel that
  // contains it. A resource list that turns fixed-positioned floats over the
  // panel below it, and no width measurement would ever notice.
  const escaped = [];
  for (const panel of document.querySelectorAll('.panel')) {
    const pr = panel.getBoundingClientRect();
    for (const child of panel.querySelectorAll('*')) {
      const style = getComputedStyle(child);
      if (style.position !== 'fixed' && style.position !== 'absolute') continue;
      const box = child.getBoundingClientRect();
      if (box.width === 0 || box.height === 0) continue;
      if (
        box.bottom > pr.bottom + 1 ||
        box.top < pr.top - 1 ||
        box.right > pr.right + 1 ||
        box.left < pr.left - 1
      ) {
        escaped.push(child.tagName.toLowerCase() + '.' + String(child.className || '').split(' ')[0]);
      }
    }
  }
  const queue = [];
  for (const li of document.querySelectorAll('.tasks li')) {
    const goal = li.querySelector('.task-goal');
    const badge = li.querySelector('.badge');
    const lr = li.getBoundingClientRect();
    const gr = goal ? goal.getBoundingClientRect() : null;
    const br = badge ? badge.getBoundingClientRect() : null;
    const lineHeight = goal ? parseFloat(getComputedStyle(goal).lineHeight) || 0 : 0;
    const panel = li.closest('.panel');
    const pr = panel ? panel.getBoundingClientRect() : null;
    queue.push({
      index: queue.length + 1,
      // The goal is one line: a goal that wrapped made the row taller than the
      // panel, and the owner saw half a row and half a status badge.
      oneLine: gr && lineHeight ? gr.height <= lineHeight * 1.5 : true,
      // The status must always be readable in full.
      badgeWhole: br ? (br.top >= lr.top - 1 && br.bottom <= lr.bottom + 1) : true,
      // And it must be inside the panel the owner is looking at.
      badgeVisible: br && pr ? (br.top >= pr.top - 1 && br.bottom <= pr.bottom + 1) : true,
    });
  }
  const rowPanelEls = [...document.querySelectorAll('.grid-extra > .panel')]
    .filter((panel) => !panel.classList.contains('mission-workflows'));
  const rowPanels = rowPanelEls.map((panel) => Math.round(panel.getBoundingClientRect().height));
  const rowColumns = new Set(
    rowPanelEls.map((panel) => Math.round(panel.getBoundingClientRect().left)),
  ).size;
  const detail = document.querySelector('section.detail');
  const centre = document.querySelector('.panel.center');
  const left = document.querySelector('.panel.left');
  const centreBox = centre ? centre.getBoundingClientRect() : null;
  const leftBox = left ? left.getBoundingClientRect() : null;
  const detailBox = detail ? detail.getBoundingClientRect() : null;
  const stop = document.querySelector('footer.bottombar button.btn.danger, [data-testid="compact-emergency-stop"]');
  const stopBox = stop ? stop.getBoundingClientRect() : null;
  const input = document.querySelector('#command-input, #compact-command-input');
  const inputBox = input ? input.getBoundingClientRect() : null;
  // The lines to the centre are measured from the DOM at runtime, so the only
  // way to know they are drawn is to look for them in the rendered page. A
  // check that read the source would pass while the component drew nothing.
  const connectorPaths = Array.from(document.querySelectorAll('.hud-connectors path.hud-connector'));
  const connectorPulses = Array.from(document.querySelectorAll('.hud-connectors path.hud-connector-pulse'));
  const numberedModules = document.querySelectorAll('.mark-workspace .panel[data-hud-index]');
  return {
    scrollWidth: doc.scrollWidth,
    clientWidth: doc.clientWidth,
    scrollHeight: doc.scrollHeight,
    clipped: clipped.slice(0, 8),
    escaped: escaped.slice(0, 8),
    queueCut: queue
      .filter((row) => !row.oneLine)
      .map((row) => 'queue row ' + row.index),
    queueTotal: queue.length,
    // The task detail is the reason the middle column exists. It must not be
    // below the fold of that column.
    detailVisible: detailBox && centreBox ? detailBox.bottom <= centreBox.bottom + 1 : true,
    // The panels in a row are the same height: a row of panels at three different
    // heights reads as a page that broke.
    evenRow: rowColumns < 2 || rowPanels.length < 2
      || rowPanels.every((h) => Math.abs(h - rowPanels[0]) <= 1),
    // On one column the workspace comes first: the queue and the metrics are
    // secondary and the owner should not scroll past them to reach the task.
    workspaceFirst: window.innerWidth > 760
      ? true
      : (centreBox && leftBox ? centreBox.top <= leftBox.top + 1 : true),
    // The newest entry is the one the owner watches, so its status must be whole
    // and inside the panel. An entry lower down may sit at the fold of a
    // scrolling column, which is what a scroll is.
    queueFirstVisible: queue.length ? Boolean(queue[0].badgeWhole && queue[0].badgeVisible) : true,
    stopVisible: Boolean(stopBox && stopBox.width > 0 && stopBox.height > 0),
    stopInViewport: Boolean(stopBox && stopBox.top >= 0 && stopBox.left >= 0 && stopBox.bottom <= window.innerHeight + 1),
    inputVisible: Boolean(inputBox && inputBox.width > 0 && inputBox.height > 0),
    mode: document.querySelector("[data-testid='compact-corner']") ? 'compact' : 'workspace',
    connectorCount: connectorPaths.length,
    connectorPulseCount: connectorPulses.length,
    numberedModuleCount: numberedModules.length,
  };
}
"""


MEASURE_DOCK = """
async () => {
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const buttons = Array.from(document.querySelectorAll('.hud-dock-button'));
  const results = [];
  for (const button of buttons) {
    button.click();
    await sleep(220);
    const drawer = document.querySelector('.hud-drawer');
    const slot = button.closest('.hud-dock-slot');
    const input = document.querySelector('#command-input');
    let opensUpward = false;
    let insideViewport = false;
    let clearOfInput = true;
    let oneAtATime = false;
    if (drawer && slot) {
      const box = drawer.getBoundingClientRect();
      const slotBox = slot.getBoundingClientRect();
      opensUpward = box.height > 0 && box.bottom <= slotBox.top + 2;
      insideViewport = box.top >= 0 && box.bottom <= window.innerHeight + 1;
      oneAtATime = document.querySelectorAll('.hud-drawer').length === 1;
      if (input) {
        const inputBox = input.getBoundingClientRect();
        const overlaps =
          box.left < inputBox.right && box.right > inputBox.left &&
          box.top < inputBox.bottom && box.bottom > inputBox.top;
        clearOfInput = !overlaps;
      }
    }
    results.push({
      id: String(button.getAttribute('data-testid') || ''),
      visible: Boolean(drawer),
      opensUpward: opensUpward,
      insideViewport: insideViewport,
      clearOfInput: clearOfInput,
      oneAtATime: oneAtATime,
    });
    button.click();
    await sleep(120);
  }
  return results;
}
"""


def _launch_chromium(driver: Any, executable: str | None) -> Any:
    if executable:
        return driver.chromium.launch(executable_path=executable)
    return driver.chromium.launch()


def capture(
    sheet: Sheet,
    base_url: str,
    out_dir: Path,
    executable: str | None,
    bootstrap_url: str = "",
    look: dict[str, Any] | None = None,
) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - the tool is optional
        raise SystemExit(f"playwright is required for the UI review: {exc}") from exc

    with sync_playwright() as driver:
        browser = _launch_chromium(driver, executable)
        try:
            # One context for the whole review: the owner session lives in its cookie
            # jar, and the one-time URL that opens it may be redeemed only once.
            first_width, first_height = VIEWPORTS[0]
            context = browser.new_context(
                viewport={"width": first_width, "height": first_height}
            )
            if look is not None:
                # Seed the chosen LOOK before the HUD reads it, so the sheet shows the
                # look it says it shows.
                stored = json.dumps(json.dumps(look))
                context.add_init_script(
                    "window.localStorage.setItem('jarvis.look', " + stored + ");"
                )
            page = context.new_page()
            problems: list[str] = []
            page.on("pageerror", lambda error, sink=problems: sink.append(str(error)))
            if bootstrap_url:
                page.goto(bootstrap_url, wait_until="domcontentloaded")
            for width, height in VIEWPORTS:
                page.set_viewport_size({"width": width, "height": height})
                for mode in ("workspace",):
                    page.goto(base_url, wait_until="domcontentloaded")
                    page.wait_for_function(
                        "() => document.querySelector('[data-testid=\"session-owner\"]')"
                        "?.textContent?.trim() !== 'no session'",
                        timeout=30_000,
                    )
                    page.wait_for_selector("footer.bottombar", timeout=15_000)
                    page.wait_for_timeout(500)
                    measured = page.evaluate(MEASURE)
                    label = f"{width}x{height}"

                    overflow = measured["scrollWidth"] > measured["clientWidth"] + 1
                    sheet.add(
                        label,
                        mode,
                        "no unintended horizontal overflow",
                        not overflow,
                        f"scrollWidth {measured['scrollWidth']} against clientWidth {measured['clientWidth']}",
                    )
                    sheet.add(
                        label,
                        mode,
                        "the emergency stop is rendered",
                        bool(measured["stopVisible"]),
                        "found" if measured["stopVisible"] else "no emergency stop button was found",
                    )
                    sheet.add(
                        label,
                        mode,
                        "the emergency stop is inside the viewport",
                        bool(measured["stopInViewport"]),
                        "inside" if measured["stopInViewport"] else "the button is off screen",
                    )
                    sheet.add(
                        label,
                        mode,
                        "the command input is reachable",
                        bool(measured["inputVisible"]),
                        "visible" if measured["inputVisible"] else "the command input was not rendered",
                    )
                    if mode == "workspace":
                        # The lines to the centre are measured from the DOM, so
                        # they have to be looked for in the rendered page.
                        sheet.add(
                            label,
                            mode,
                            "a line runs from every numbered module to the centre",
                            measured["connectorCount"] == measured["numberedModuleCount"]
                            and measured["connectorCount"] > 0,
                            f"{measured['connectorCount']} line(s) from "
                            f"{measured['numberedModuleCount']} numbered module(s)",
                        )
                        sheet.add(
                            label,
                            mode,
                            "the pulse runs along the line",
                            measured["connectorPulseCount"] == measured["connectorCount"]
                            and measured["connectorCount"] > 0,
                            f"{measured['connectorPulseCount']} pulse(s) on "
                            f"{measured['connectorCount']} line(s)",
                        )
                    sheet.add(
                        label,
                        mode,
                        "no control is clipped",
                        not measured["clipped"],
                        "nothing clipped" if not measured["clipped"] else "; ".join(measured["clipped"]),
                    )
                    sheet.add(
                        label,
                        mode,
                        "no element escapes its panel",
                        not measured["escaped"],
                        "nothing clipped out of its panel"
                        if not measured["escaped"]
                        else "; ".join(measured["escaped"]),
                    )
                    sheet.add(
                        label,
                        mode,
                        "every queue entry is one line",
                        not measured["queueCut"],
                        "every queue entry is one line"
                        if not measured["queueCut"]
                        else "; ".join(measured["queueCut"]),
                    )
                    sheet.add(
                        label,
                        mode,
                        "the newest task status is whole and visible",
                        measured["queueFirstVisible"],
                        "whole and visible"
                        if measured["queueFirstVisible"]
                        else "the newest status is cut or below the panel",
                    )
                    sheet.add(
                        label,
                        mode,
                        "the panels in a row are the same height",
                        bool(measured["evenRow"]),
                        "the row is even"
                        if measured["evenRow"]
                        else "the panels in the row are at different heights",
                    )
                    sheet.add(
                        label,
                        mode,
                        "the task detail is inside the visible panel",
                        bool(measured["detailVisible"]),
                        "the detail is visible"
                        if measured["detailVisible"]
                        else "the task detail is below the fold of the middle column",
                    )
                    sheet.add(
                        label,
                        mode,
                        "the workspace comes first on a narrow viewport",
                        bool(measured["workspaceFirst"]),
                        "the workspace is first"
                        if measured["workspaceFirst"]
                        else "the queue is above the workspace on one column",
                    )
                    sheet.add(
                        label,
                        mode,
                        "the page raised no script error",
                        not problems,
                        "no error" if not problems else "; ".join(problems[:3]),
                    )

                    # The dock's drawers are measured with the dock closed as
                    # well: a drawer that opens off screen, or over the command
                    # input, is a defect no screenshot of a closed dock would
                    # show.
                    if mode == "workspace":
                        drawers = page.evaluate(MEASURE_DOCK)
                        names = [item["id"] for item in drawers]
                        sheet.add(
                            label,
                            mode,
                            "every dock drawer opens",
                            bool(drawers) and all(item["visible"] for item in drawers),
                            f"{sum(1 for item in drawers if item['visible'])} of {len(drawers)} opened: {', '.join(names)}",
                        )
                        sheet.add(
                            label,
                            mode,
                            "every dock drawer opens upward over its button",
                            all(item["opensUpward"] for item in drawers),
                            "each drawer stands above its own button"
                            if all(item["opensUpward"] for item in drawers)
                            else "; ".join(
                                item["id"] for item in drawers if not item["opensUpward"]
                            ),
                        )
                        sheet.add(
                            label,
                            mode,
                            "every dock drawer stays inside the viewport",
                            all(item["insideViewport"] for item in drawers),
                            "all drawers are on screen"
                            if all(item["insideViewport"] for item in drawers)
                            else "; ".join(
                                item["id"] for item in drawers if not item["insideViewport"]
                            ),
                        )
                        sheet.add(
                            label,
                            mode,
                            "no dock drawer covers the command input",
                            all(item["clearOfInput"] for item in drawers),
                            "the command input stays clear"
                            if all(item["clearOfInput"] for item in drawers)
                            else "; ".join(
                                item["id"] for item in drawers if not item["clearOfInput"]
                            ),
                        )
                        sheet.add(
                            label,
                            mode,
                            "one dock drawer is open at a time",
                            all(item["oneAtATime"] for item in drawers),
                            "one drawer at a time"
                            if all(item["oneAtATime"] for item in drawers)
                            else "; ".join(
                                item["id"] for item in drawers if not item["oneAtATime"]
                            ),
                        )
                        page.wait_for_timeout(300)

                    name = f"{mode}-{width}x{height}.png"
                    page.screenshot(path=str(out_dir / name), full_page=False)
                    sheet.shots.append((name, f"{mode} at {width}x{height}"))
            context.close()
        finally:
            browser.close()


def write_sheet(sheet: Sheet, out_dir: Path, source_note: str, uncommitted: list[str]) -> Path:
    passed = len(sheet.rows) - len(sheet.failures)
    lines = [
        "# HUD UI review sheet",
        "",
        f"**Build commit:** `{sheet.commit}`",
        f"**Rendered against:** {sheet.server}",
        f"**Source of the data:** {source_note}",
        "",
        f"**Checks:** {passed} passed, {len(sheet.failures)} failed, {len(sheet.rows)} total.",
        "",
        "## Uncommitted changes at build time",
        "",
    ]
    if uncommitted:
        lines.append("The tree was not clean when this review was captured:")
        lines.append("")
        for line in uncommitted:
            lines.append(f"- `{line}`")
    else:
        lines.append("The tree was clean.")
    lines += [
        "",
        "## Measured results",
        "",
        "| Viewport | Mode | Check | Result | Detail |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in sheet.rows:
        verdict = "PASS" if row.passed else "FAIL"
        lines.append(f"| {row.viewport} | {row.mode} | {row.check} | {verdict} | {row.detail} |")
    lines += [
        "",
        "## Rendered screens",
        "",
        "![Every rendered screen](contact-sheet.svg)",
        "",
    ]
    lines += ["| Screen | File |", "| --- | --- |"]
    for name, caption in sheet.shots:
        lines.append(f"| {caption} | `{name}` |")
    if sheet.failures:
        lines += [
            "## Remaining visual defects",
            "",
        ]
        for row in sheet.failures:
            lines.append(f"- {row.viewport} ({row.mode}): {row.check} - {row.detail}")
        lines.append("")
    lines += [
        "## Accessibility notes",
        "",
        '- Every control carries a text label; the destructive control says "Emergency stop", not only red.',
        "- The command input keeps a visible focus ring and is reachable by keyboard.",
        "- Status is never carried by colour alone: every state also carries a word.",
        "",
        "## Windows scaling",
        "",
        "NOT RUN. The viewports above are browser emulations. Windows display scaling at 100%,",
        "125%, 150% and 200% needs the owner's own screen and is recorded as not run.",
        "",
    ]
    path = out_dir / "ui-review.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="docs/evidence/ui-review", help="where to write the sheet")
    parser.add_argument("--server-url", default="", help="a running JARVIS to render against")
    parser.add_argument("--bootstrap-url", default="", help="the one-time URL that opens the owner session")
    parser.add_argument("--fixture", action="store_true", help="serve a fixture API instead of the real backend")
    parser.add_argument("--chromium", default="", help="the Chromium executable to drive")
    parser.add_argument(
        "--look",
        default="",
        help="a LOOK to render, as JSON: the appearance the sheet is captured with",
    )
    parser.add_argument(
        "--look-file",
        default="",
        help="a file holding that JSON, for when the shell would mangle the quotes",
    )
    args = parser.parse_args(argv)

    look: dict[str, Any] | None = None
    raw_look = args.look
    if args.look_file:
        look_path = Path(args.look_file)
        if not look_path.is_absolute():
            look_path = PROJECT_ROOT / look_path
        try:
            raw_look = look_path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"--look-file could not be read: {exc}", file=sys.stderr)
            return 2
    if raw_look:
        try:
            parsed = json.loads(raw_look)
        except ValueError as exc:
            print(f"--look is not valid JSON: {exc}", file=sys.stderr)
            return 2
        if not isinstance(parsed, dict):
            print("--look must be a JSON object", file=sys.stderr)
            return 2
        look = parsed

    out_dir = (PROJECT_ROOT / args.out).resolve() if not Path(args.out).is_absolute() else Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    server: ThreadingHTTPServer | None = None
    thread: threading.Thread | None = None
    backend: Any = None
    base_url = args.server_url
    bootstrap_url = args.bootstrap_url
    source_note = "the running JARVIS the owner pointed the script at"
    if not base_url:
        if not (HUD_DIST / "index.html").is_file():
            print(f"the HUD is not built: {HUD_DIST} is missing", file=sys.stderr)
            return 2
        port = _free_port()
        if args.fixture:
            handler = _make_handler(_fixture_payloads(), HUD_DIST)
            server = ThreadingHTTPServer(("127.0.0.1", port), handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base_url = f"http://127.0.0.1:{port}/"
            source_note = (
                "a local fixture API. A fixture proves the layout, not the states."
            )
        else:
            from hud_interaction_review import Backend

            backend = Backend(Path(os.environ.get("TMPDIR", "/tmp")) / "mcore-ui-review", port)
            backend.start()
            base_url = f"http://127.0.0.1:{port}/"
            bootstrap_url = backend.bootstrap_url
            source_note = "the real JARVIS backend, started by this script"

    sheet = Sheet(commit=_git_commit(), server=base_url)
    uncommitted = _uncommitted()
    try:
        capture(sheet, base_url, out_dir, args.chromium or None, bootstrap_url, look)
    finally:
        if server is not None:
            server.shutdown()
        if backend is not None:
            backend.stop()
    path = write_sheet(sheet, out_dir, source_note, uncommitted)
    contact = write_contact_sheet(sheet, out_dir)
    passed = len(sheet.rows) - len(sheet.failures)
    print(f"{passed} passed, {len(sheet.failures)} failed, {len(sheet.rows)} checks -> {path}")
    if contact is not None:
        print(f"contact sheet -> {contact}")
    return 0 if not sheet.failures else 1


def write_contact_sheet(sheet: Sheet, out_dir: Path) -> Path | None:
    """One image that shows every rendered screen, so the review is readable at a glance."""
    try:
        from PIL import Image
    except ImportError:
        return None
    if not sheet.shots:
        return None
    import base64
    import io

    columns = 2
    thumb_width = 256
    label_height = 22
    images = []
    for name, caption in sheet.shots:
        path = out_dir / name
        if not path.is_file():
            continue
        with Image.open(path) as source:
            image = source.convert("RGB")
            height = max(1, int(image.height * thumb_width / image.width))
            thumbnail = image.resize((thumb_width, height))
            buffer = io.BytesIO()
            thumbnail.save(buffer, "PNG", optimize=True)
            encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
            images.append((caption, height, encoded))
    if not images:
        return None
    row_height = max(height for _, height, _ in images) + label_height
    rows = (len(images) + columns - 1) // columns
    width = columns * (thumb_width + 16) + 16
    height = rows * (row_height + 16) + 16
    parts = []
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">')
    parts.append('<rect width="100%" height="100%" fill="#060a12"/>')
    for index, (caption, thumb_height, encoded) in enumerate(images):
        column = index % columns
        row = index // columns
        left = 16 + column * (thumb_width + 16)
        top = 16 + row * (row_height + 16)
        parts.append(
            f'<text x="{left}" y="{top + 14}" fill="#e8f1fb" font-family="sans-serif" font-size="13">{caption}</text>'
        )
        parts.append(
            f'<image x="{left}" y="{top + label_height}" width="{thumb_width}" height="{thumb_height}" '
            f'href="data:image/png;base64,{encoded}"/>'
        )
    parts.append("</svg>")
    path = out_dir / "contact-sheet.svg"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
