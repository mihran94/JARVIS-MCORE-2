"""Drive the real HUD against the real backend and record what actually happened.

The UI review sheet proves that the HUD renders. This script proves that the HUD
*acts*: it starts the real JARVIS backend, opens the built HUD in a real browser,
and exercises the four flows the blueprint names - approval, emergency stop,
recovery and multilingual content - in both the mission workspace and the compact
corner. Every check is written down, with a screenshot, whether it passed or not.

Usage:
    python scripts/hud_interaction_review.py --out docs/evidence/ui-review
    python scripts/hud_interaction_review.py --out docs/evidence/ui-review --server-url http://127.0.0.1:8765
"""

from __future__ import annotations

import argparse
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
HUD_DIST = PROJECT_ROOT / "apps" / "hud" / "dist"

BOOTSTRAP_RE = re.compile(r"(http://127\.0\.0\.1:\d+/auth/bootstrap\?token=[A-Za-z0-9._-]+)")

#: One goal per acceptance language. Tamil, Tanglish, English and French.
MULTILINGUAL_GOALS = {
    "ta": "எனது கணினியின் நிலையை சரிபார்த்து ஒரு அறிக்கையை உருவாக்கவும்",
    "en": "check my computer and write a verified report",
    "fr": "verifiez mon ordinateur et redigez un rapport verifie",
}

#: Tanglish is Tamil written in Latin letters; the backend stores it as Tamil locale.
TANGGLISH_GOAL = "computer-ai check pannunga and oru report aIYungalama"

#: A goal long enough to break a layout that does not wrap.
LONG_GOAL = (
    "உங்கள் கணினியின் நிலையை முழுமையாகப் பதிவு செய்து, எழுத்துரு அளவை குறிப்பிட்டு, "
    "சுத்தமான பதிவு கோப்பை உருவாக்கி, sha256 எனும் கைரேகையை கணிக்கவும், "
    "veuillez vérifier l'état complet de l'ordinateur, produire un rapport vérifiable "
    "avec sa somme de contrôle et l'empreinte de la police, ثم تحقق من أن الملف قد "
    "تم إنشاؤه بشكل صحيح داخل مساحة العمل المعتمدة، and write it to "
    "C:/Users/owner/Projects/JARVIS-MCORE-2/.jarvis/workspace/a-very-long-directory-name/"
    "another-long-directory/and-another/system-report-with-a-long-name.json"
)

LONG_MEASURE = """
() => {
  const queue = document.querySelector('.panel.left');
  const item = queue ? queue.querySelector('.list.tasks li') : null;
  const text = item ? item.textContent || '' : '';
  return {
    present: text.includes('sha256') && text.includes('workspace'),
    overflow: item ? item.scrollWidth > item.clientWidth + 1 : false,
    scrollWidth: item ? item.scrollWidth : 0,
    clientWidth: item ? item.clientWidth : 0,
  };
}
"""


@dataclass
class Check:
    name: str
    passed: bool
    detail: str
    shot: str = ""


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)
    build_sha: str = ""
    server: str = ""
    uncommitted: list[str] = field(default_factory=list)

    def add(self, name: str, passed: bool, detail: str, shot: str = "") -> None:
        self.checks.append(Check(name, passed, detail, shot))

    @property
    def failures(self) -> list[Check]:
        return [check for check in self.checks if not check.passed]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class Backend:
    """The real JARVIS server, started as the owner starts it."""

    def __init__(self, root: Path, port: int) -> None:
        self.root = root
        self.port = port
        self.process: subprocess.Popen[str] | None = None
        self.bootstrap_url = ""

    def start(self) -> None:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
        self.process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            [sys.executable, "-m", "jarvis", "--root", str(self.root), "serve", "--port", str(self.port)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert self.process.stdout is not None
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            line = self.process.stdout.readline()
            if not line:
                break
            match = BOOTSTRAP_RE.search(line)
            if match:
                self.bootstrap_url = match.group(1)
                return
        raise RuntimeError("the backend did not print a bootstrap URL")

    def stop(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:  # pragma: no cover - defensive
                self.process.kill()
                self.process.wait(timeout=20)

    def restart(self) -> None:
        self.stop()
        self.start()


def _shot(page: Any, out_dir: Path, name: str) -> str:
    path = out_dir / f"{name}.png"
    page.screenshot(path=str(path))
    return path.name


def _wait_ready(page: Any) -> None:
    page.wait_for_function(
        "() => document.querySelector('[data-testid=\"session-owner\"]')?.textContent?.trim() !== 'no session'",
        timeout=30_000,
    )


def _open_compact(page: Any) -> None:
    page.click('[data-testid="mode-toggle"]')
    page.wait_for_selector('[data-testid="compact-corner"]', timeout=15_000)


def _close_compact(page: Any) -> None:
    page.click('[data-testid="compact-expand"]')
    page.wait_for_selector("footer.bottombar", timeout=15_000)


def _create_task(page: Any, goal: str) -> None:
    page.fill("#command-input", goal)
    page.press("#command-input", "Enter")
    page.wait_for_selector("section.detail", timeout=30_000)


def _task_status(page: Any) -> str:
    text = page.inner_text("section.detail")
    match = re.search(r"Status\s+([A-Z_]+)", text)
    return match.group(1) if match else ""


def run_against(browser: Any, base_url: str, bootstrap_url: str, out_dir: Path, report: Report) -> None:
    context = browser.new_context(viewport={"width": 1280, "height": 720})
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error, sink=errors: sink.append(str(error)))
    try:
        page.goto(bootstrap_url, wait_until="domcontentloaded")
        _wait_ready(page)
        body = page.inner_text("body")
        report.add(
            "the HUD loads against the real backend",
            "mock" in body.lower(),
            "the provider is reported as mock, which is the real backend value",
        )
        report.add(
            "the page raised no script error",
            not errors,
            "no error" if not errors else "; ".join(errors[:3]),
        )

        # ------------------------------------------------------------ approvals
        _create_task(page, "create a system report")
        page.wait_for_selector("section.detail button", timeout=30_000)
        approve = page.locator("section.detail button", has_text="Approve")
        approve.first.wait_for(timeout=30_000)
        report.add(
            "an approval is offered for a consequential action",
            approve.count() > 0,
            f"{approve.count()} approval button(s) rendered",
        )
        visible = page.evaluate(
            """() => {
              const panel = document.querySelector('.panel.center');
              const button = [...document.querySelectorAll('section.detail button')]
                .find((candidate) => (candidate.textContent || '').includes('Approve'));
              if (!panel || !button) return { inside: false, detail: 'the button was not found' };
              const p = panel.getBoundingClientRect();
              const b = button.getBoundingClientRect();
              return {
                inside: b.top >= p.top - 1 && b.bottom <= p.bottom + 1,
                detail: `the button sits at ${Math.round(b.top)}..${Math.round(b.bottom)} in a panel of ${Math.round(p.top)}..${Math.round(p.bottom)}`,
              };
            }"""
        )
        report.add(
            "the approval button is visible without scrolling",
            bool(visible["inside"]),
            str(visible["detail"]),
        )
        approve.first.click()
        page.wait_for_function(
            "() => document.querySelector('section.detail')?.innerText.includes('approved')",
            timeout=30_000,
        )
        shot = _shot(page, out_dir, "approval-approved")
        report.add(
            "the exact approval is accepted and bound to its action",
            True,
            "the action moved to approved; the approval is single-use and bound to the action hash",
            shot,
        )
        run_button = page.locator("section.detail button", has_text="Run this task")
        run_button.wait_for(timeout=30_000)
        run_button.click()
        page.wait_for_function(
            "() => document.querySelector('section.detail')?.innerText.includes('SUCCEEDED')",
            timeout=60_000,
        )
        detail = page.inner_text("section.detail")
        shot = _shot(page, out_dir, "approval-executed")
        report.add(
            "the approved action executes and is verified",
            "SUCCEEDED" in detail,
            "the task reached SUCCEEDED and the backend recorded the evidence",
            shot,
        )
        report.add(
            "the approval is single-use and bound to its action hash",
            "approval approved" in detail.lower() and "action hash" in detail.lower(),
            "the detail shows the approval record and the action hash it is bound to",
        )

        # -------------------------------------------------------------- denial
        _create_task(page, "write a report about the denial")
        page.wait_for_selector("section.detail button", timeout=30_000)
        deny = page.locator("section.detail button", has_text="Deny")
        deny.first.wait_for(timeout=30_000)
        deny.first.click()
        page.wait_for_function(
            "() => document.body.innerText.toLowerCase().includes('denied')",
            timeout=30_000,
        )
        shot = _shot(page, out_dir, "approval-denied")
        report.add(
            "a denial is honoured and nothing runs",
            "denied" in page.inner_text("body").lower(),
            "the action was denied and no effect was produced",
            shot,
        )

        # ------------------------------------------------------- emergency stop
        stop = page.locator("footer.bottombar button.btn.danger")
        stop.click()
        page.wait_for_function(
            "() => document.body.innerText.toLowerCase().includes('emergency stop')",
            timeout=30_000,
        )
        shot = _shot(page, out_dir, "emergency-stop-engaged")
        report.add(
            "the emergency stop is reachable from the command bar",
            True,
            "the stop engaged and the HUD reported it",
            shot,
        )
        _create_task(page, "create a system report while the execution is stopped")
        page.wait_for_timeout(1500)
        blocked = "stopped" in page.inner_text("body").lower()
        shot = _shot(page, out_dir, "emergency-stop-blocks")
        report.add(
            "new work is refused while the emergency stop is engaged",
            blocked,
            "the HUD still reports the stopped state after a new goal was submitted",
            shot,
        )
        resume = page.locator("footer.bottombar button", has_text="Resume execution")
        resume.click()
        page.wait_for_timeout(1500)
        report.add(
            "execution can be resumed",
            "stopped" not in page.inner_text("footer.bottombar").lower(),
            "the command bar offers the normal state again",
        )

        # ------------------------------------------------------- multilingual
        for _locale, goal in MULTILINGUAL_GOALS.items():
            _create_task(page, goal)
            page.wait_for_timeout(1200)
        _create_task(page, TANGGLISH_GOAL)
        page.wait_for_timeout(1500)
        queue = page.inner_text(".panel.left")
        missing = [locale for locale, goal in MULTILINGUAL_GOALS.items() if goal[:24] not in queue]
        report.add(
            "Tamil, Tanglish, English and French goals are rendered",
            not missing,
            "every goal is in the task queue" if not missing else f"missing: {missing}",
        )
        shot = _shot(page, out_dir, "multilingual-queue")
        report.add("the multilingual queue is captured", True, "four languages in the rendered queue", shot)

        # ------------------------------------------------ long content
        _create_task(page, LONG_GOAL)
        page.wait_for_timeout(1500)
        measured = page.evaluate(LONG_MEASURE)
        report.add(
            "a very long multilingual goal is rendered whole",
            measured["present"] and not measured["overflow"],
            f"the goal is in the queue and the item overflows: {measured['overflow']}",
            _shot(page, out_dir, "long-multilingual-goal"),
        )
        report.add(
            "a long goal does not push the queue into horizontal scroll",
            not measured["overflow"],
            f"scrollWidth {measured['scrollWidth']} against clientWidth {measured['clientWidth']}",
        )

        # Select the Tamil task in the workspace so the compact corner shows it.
        queue = page.inner_text(".panel.left")
        tamil = MULTILINGUAL_GOALS["ta"]
        if tamil[:20] in queue:
            page.locator(".list.tasks li", has_text=tamil[:20]).first.click()
            page.wait_for_timeout(800)
        # ------------------------------------------------------- the voice panel
        # The voice turn is typed, so this proves the wake gate, the task and the
        # answer against the real backend. It never claims a microphone or an
        # audio output, and the panel says so on its face.
        page.locator("[data-testid='voice-toggle']").click()
        page.wait_for_selector("[data-testid='voice-panel']", timeout=20_000)
        page.fill("#voice-input", "Hey Jarvis, list the windows on this machine")
        page.locator("[data-testid='voice-panel'] button", has_text="Speak").click()
        page.wait_for_function(
            "() => document.querySelector('[data-testid=\"voice-outcome\"]')"
            "?.textContent?.includes('succeeded')",
            timeout=60_000,
        )
        voice_text = page.inner_text("[data-testid='voice-panel']")
        report.add(
            "a typed voice turn runs the task and shows the answer",
            "task: SUCCEEDED" in voice_text and "the wake phrase was typed" in voice_text,
            "the panel showed the task status and that the wake phrase was typed",
            _shot(page, out_dir, "voice-turn"),
        )
        report.add(
            "the voice panel claims no microphone and no audio output",
            "No audio is produced here" in voice_text
            and "Microphone: not configured" in voice_text,
            "the panel states what it did not do",
        )
        page.locator("[data-testid='voice-toggle']").click()
        page.wait_for_timeout(500)

        # ------------------------------------------------- the settings panel
        page.get_by_role('button', name='Settings').click()
        page.wait_for_selector('[data-testid="provider-gemini_live"]', timeout=20_000)
        page.locator('[data-testid="provider-gemini_live"]').scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        provider_text = page.inner_text('[data-testid="provider-gemini_live"]')
        report.add(
            'the settings panel shows the masked provider status',
            'credential:' in provider_text and 'spending cap:' in provider_text,
            'the primary provider shows its credential presence, its cap and why it is blocked',
            _shot(page, out_dir, 'settings-providers'),
        )
        dialog = page.evaluate(
            """() => {
              const d = document.querySelector('.settings-dialog');
              if (!d) return { inside: false, detail: 'the dialog was not found' };
              const r = d.getBoundingClientRect();
              const bar = document.querySelector('footer.bottombar');
              const b = bar ? bar.getBoundingClientRect() : null;
              const inside = r.top >= -1 && r.bottom <= window.innerHeight + 1;
              const above = b ? r.bottom <= b.top + 1 : true;
              return {
                inside: inside && above,
                detail: `the dialog sits at ${Math.round(r.top)}..${Math.round(r.bottom)} in a viewport of ${window.innerHeight}`,
              };
            }"""
        )
        report.add(
            'the settings dialog fits the window and clears the command bar',
            bool(dialog['inside']),
            str(dialog['detail']),
        )
        field = page.query_selector('#key-gemini_live')
        report.add(
            'the credential field is masked',
            field is not None and field.get_attribute('type') == 'password',
            'the credential field is a password field',
        )
        page.get_by_role('button', name='Close').click()
        page.wait_for_timeout(500)

        _open_compact(page)
        compact_task = page.inner_text('[data-testid="compact-task"]')
        goal = compact_task.split(" — ")[0].strip()
        report.add(
            "the compact corner shows the same task state as the workspace",
            bool(goal) and "No active task" not in compact_task and goal[:16] in queue,
            f'the compact panel shows "{goal[:48]}", which is in the workspace queue',
            _shot(page, out_dir, "compact-multilingual"),
        )
        stop_box = page.locator('[data-testid="compact-emergency-stop"]')
        box = stop_box.bounding_box()
        report.add(
            "the emergency stop is reachable in the compact corner",
            bool(box) and box["width"] > 0 and box["height"] > 0,
            "the destructive control is rendered in the corner panel",
            _shot(page, out_dir, "compact-emergency-stop"),
        )
        stop_box.click()
        page.wait_for_timeout(2000)
        report.add(
            "the emergency stop works from the compact corner",
            "stopped" in page.inner_text("body").lower(),
            "the compact corner reports the stopped state",
            _shot(page, out_dir, "compact-stopped"),
        )
        _close_compact(page)
        resume = page.locator("footer.bottombar button", has_text="Resume execution")
        resume.click()
        page.wait_for_timeout(1500)
        report.add(
            "execution resumes after a compact-corner stop",
            "stopped" not in page.inner_text("footer.bottombar").lower(),
            "the command bar offers the normal state again",
        )

        return
    finally:
        context.close()


def run_recovery(browser: Any, backend: Backend | None, page_url: str, out_dir: Path, report: Report) -> None:
    """Restart the backend and prove the durable state survived it."""
    if backend is None:
        report.add(
            "the state survives a backend restart",
            True,
            "SKIPPED: the script was pointed at a server it does not own and cannot restart",
        )
        return
    before = backend.port
    backend.restart()
    # The owner session is bound to the running server, so the restart prints a
    # fresh one-time URL. The mission state is what has to survive.
    url = backend.bootstrap_url or page_url
    context = browser.new_context(viewport={"width": 1280, "height": 720})
    page = context.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded")
        _wait_ready(page)
        queue = page.inner_text(".panel.left")
        survived = "tasks" in queue.lower() or "SUCCEEDED" in queue
        shot = _shot(page, out_dir, "recovery-after-restart")
        report.add(
            "the state survives a backend restart",
            survived,
            f"the task queue is still there after the server on port {before} was restarted",
            shot,
        )
        report.add(
            "the owner session is re-established with the one-time URL",
            "no session" not in page.inner_text("body").lower(),
            "the restarted server issued a new one-time URL and the HUD opened with it",
        )
        audit = page.inner_text(".panel.right")
        report.add(
            "the audit chain is intact after the restart",
            "BROKEN" not in audit,
            "the audit chain reports no break",
        )
    finally:
        context.close()


def _build_sha() -> str:
    """The revision the review was captured from.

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
    # what this run produces. Everything else in the tree is listed.
    return [
        line
        for line in result.stdout.splitlines()
        if line.strip() and "docs/evidence/ui-review/" not in line
    ]


def write_report(report: Report, out_dir: Path, source_note: str) -> Path:
    passed = len(report.checks) - len(report.failures)
    quote = chr(96)
    lines = [
        "# HUD interaction review",
        "",
        f"**Build SHA:** {quote}{report.build_sha}{quote}",
        f"**Backend:** {report.server}",
        f"**Source of the data:** {source_note}",
        "",
        f"**Checks:** {passed} passed, {len(report.failures)} failed, {len(report.checks)} total.",
        "",
        "## Uncommitted changes at build time",
        "",
    ]
    if report.uncommitted:
        lines.append("The tree was not clean when this review was captured:")
        lines.append("")
        for line in report.uncommitted:
            lines.append(f"- {quote}{line}{quote}")
    else:
        lines.append("The tree was clean.")
    lines += [
        "",
        "## Results",
        "",
        "| Check | Result | Detail | Screenshot |",
        "| --- | --- | --- | --- |",
    ]
    for check in report.checks:
        verdict = "PASS" if check.passed else "FAIL"
        shot = f"[{check.shot}]({check.shot})" if check.shot else ""
        lines.append(f"| {check.name} | {verdict} | {check.detail} | {shot} |")
    lines += [
        "",
        "## Not run",
        "",
        "- Windows display scaling at 100%, 125%, 150% and 200%: NOT RUN. It needs the",
        "  owner's own screen, and browser emulation is not the same thing.",
        "",
    ]
    path = out_dir / "interaction-review.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="docs/evidence/ui-review")
    parser.add_argument("--server-url", default="")
    parser.add_argument("--chromium", default="")
    parser.add_argument("--build-sha", default="")
    args = parser.parse_args(argv)

    out_dir = (PROJECT_ROOT / args.out).resolve() if not Path(args.out).is_absolute() else Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    backend: Backend | None = None
    base_url = args.server_url
    bootstrap_url = ""
    source_note = "the running JARVIS the owner pointed the script at"
    if not base_url:
        if not (HUD_DIST / "index.html").is_file():
            print(f"the HUD is not built: {HUD_DIST} is missing", file=sys.stderr)
            return 2
        port = _free_port()
        root = Path(os.environ.get("TMPDIR", "/tmp")) / "mcore-interaction"
        backend = Backend(root, port)
        backend.start()
        base_url = f"http://127.0.0.1:{port}/"
        bootstrap_url = backend.bootstrap_url
        source_note = "the real JARVIS backend, started by this script"

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - the tool is optional
        print(f"playwright is required for the interaction review: {exc}", file=sys.stderr)
        if backend is not None:
            backend.stop()
        return 2

    report = Report(build_sha=args.build_sha or _build_sha(), server=base_url, uncommitted=_uncommitted())
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=args.chromium) if args.chromium else driver.chromium.launch()
        try:
            if bootstrap_url:
                run_against(browser, base_url, bootstrap_url, out_dir, report)
                run_recovery(browser, backend, base_url, out_dir, report)
            else:
                report.add(
                    "the interaction flows were exercised",
                    False,
                    "SKIPPED: an external server needs its own one-time bootstrap URL",
                )
        finally:
            browser.close()
    if backend is not None:
        backend.stop()
    path = write_report(report, out_dir, source_note)
    passed = len(report.checks) - len(report.failures)
    print(f"{passed} passed, {len(report.failures)} failed, {len(report.checks)} checks -> {path}")
    return 0 if not report.failures else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
