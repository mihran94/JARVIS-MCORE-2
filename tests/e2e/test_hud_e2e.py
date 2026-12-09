"""Playwright end-to-end tests against the real server, the real API and the built HUD.

A real ``jarvis serve`` process and Chromium exercise the built HUD on loopback.
Some cases stub provider readiness or media inputs explicitly; no external provider is called.

The suite is opt-in because it needs a browser and a built HUD::

    JARVIS_E2E=1 python -m pytest -q tests/e2e

CI runs it in a dedicated job. A skip is not a pass, so the job fails if the browser
cannot start rather than quietly reporting success.
"""

from __future__ import annotations

import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
HUD_DIST = PROJECT_ROOT / 'apps' / 'hud' / 'dist' / 'index.html'

pytestmark = pytest.mark.skipif(
    os.environ.get('JARVIS_E2E') != '1',
    reason='end-to-end tests are opt-in: set JARVIS_E2E=1 (and build the HUD first)',
)

BOOTSTRAP_RE = re.compile(r'(http://127\.0\.0\.1:\d+/auth/bootstrap\?token=[A-Za-z0-9._-]+)')


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return int(sock.getsockname()[1])


class Server:
    def __init__(self, process: subprocess.Popen[str], port: int, bootstrap_url: str):
        self.process = process
        self.port = port
        self.bootstrap_url = bootstrap_url

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:  # pragma: no cover - defensive
                self.process.kill()
                self.process.wait(timeout=15)


@pytest.fixture(scope='module')
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Server]:
    if not HUD_DIST.is_file():
        pytest.fail(f'the HUD is not built: {HUD_DIST} is missing')
    root = tmp_path_factory.mktemp('e2e-data')
    port = _free_port()
    env = dict(os.environ)
    env['PYTHONPATH'] = str(PROJECT_ROOT / 'src')
    process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
        [sys.executable, '-m', 'jarvis', '--root', str(root), 'serve', '--port', str(port)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    output: queue.Queue[str] = queue.Queue()
    assert process.stdout is not None

    def read_output() -> None:
        for line in process.stdout:
            output.put(line)

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    bootstrap_url = ''
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not bootstrap_url:
        try:
            line = output.get(timeout=max(0.01, deadline - time.monotonic()))
        except queue.Empty:
            break
        match = BOOTSTRAP_RE.search(line)
        if match:
            bootstrap_url = match.group(1)
    if not bootstrap_url:
        process.kill()
        process.wait(timeout=15)
        reader.join(timeout=5)
        pytest.fail('the server never printed a bootstrap URL')
    instance = Server(process, port, bootstrap_url)
    try:
        ready = False
        while time.monotonic() < deadline and process.poll() is None:
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=0.25):
                    ready = True
                    break
            except OSError:
                time.sleep(0.05)
        if not ready:
            details = []
            while not output.empty():
                details.append(BOOTSTRAP_RE.sub('[one-time URL]', output.get_nowait()))
            pytest.fail('Backend did not accept connections: ' + ''.join(details)[-2000:])
        yield instance
    finally:
        instance.stop()
        reader.join(timeout=5)


def _launch(driver, *, args=None):
    """Prefer Playwright's own browser; fall back to a system Chromium.

    A missing browser must fail loudly, not skip: a skip is not a pass.
    """
    candidates = [os.environ.get('JARVIS_E2E_CHROMIUM')]
    candidates += ['/usr/local/bin/chromium', '/usr/bin/chromium', '/usr/bin/chromium-browser']
    try:
        return driver.chromium.launch(args=args)
    except Exception as first:  # noqa: BLE001 - fall through to the system browser
        for candidate in candidates:
            if candidate and Path(candidate).exists():
                return driver.chromium.launch(executable_path=candidate, args=args)
        raise AssertionError(f'no usable Chromium: {first}') from first


@pytest.fixture(scope='module')
def browser_driver():
    playwright = pytest.importorskip('playwright.sync_api')
    with playwright.sync_playwright() as driver:
        yield driver


@pytest.fixture(scope='module')
def browser(browser_driver):
    instance = _launch(browser_driver)
    try:
        yield instance
    finally:
        instance.close()


@pytest.fixture(scope='module')
def session_state(browser, server: Server) -> dict:
    """Redeem the single-use bootstrap token once and keep the resulting session.

    The token is deliberately single-use, so every later context reuses the session cookie
    this one produced instead of trying to redeem the token again.
    """
    context = browser.new_context(viewport={'width': 1280, 'height': 720})
    page = context.new_page()
    page.goto(server.bootstrap_url, wait_until='domcontentloaded')
    page.wait_for_selector('footer.bottombar', timeout=30_000)
    state = context.storage_state()
    context.close()
    return state


@pytest.fixture
def page(browser, server: Server, session_state: dict):
    context = browser.new_context(viewport={'width': 1280, 'height': 720}, storage_state=session_state)
    page = context.new_page()
    page.goto(f'http://127.0.0.1:{server.port}/', wait_until='domcontentloaded')
    page.wait_for_selector('footer.bottombar', timeout=30_000)
    # The panel renders before the first API round trip finishes, so wait for the owner
    # session to be established. Without this the suite races the HUD's own loading.
    page.wait_for_function(
        "() => document.querySelector('[data-testid=\"session-owner\"]')?.textContent?.trim() !== 'no session'",
        timeout=30_000,
    )
    try:
        yield page
    finally:
        context.close()


def test_the_hud_loads_and_shows_real_backend_state(page) -> None:
    assert page.locator('[data-testid="session-owner"]').inner_text().strip() != 'no session'
    page.get_by_text('Provider: mock (no AI inference)', exact=True).wait_for()
    body = page.inner_text('body')
    # Real values from /api/status and /api/system, not fabricated telemetry.
    assert 'mock' in body.lower()
    assert page.locator('footer.bottombar').is_visible()


def _open_workspace(page):
    page.get_by_role('button', name='Settings', exact=True).click()
    page.get_by_role('dialog', name='Settings').get_by_role('button', name='Workspace', exact=True).click()


def test_the_control_action_row_is_visible_at_1280x720_without_scrolling(page) -> None:
    _open_workspace(page)
    row = page.locator('[data-testid="control-actions"]')
    box = row.bounding_box()
    assert box is not None, 'the control action row is not rendered'
    assert box['y'] >= 0
    assert box['y'] + box['height'] <= 720, f'the action row starts below the fold: {box}'

    bar = page.locator('.settings-footer').bounding_box()
    assert bar is not None
    assert box['y'] + box['height'] <= bar['y'] + 1, 'the action row is behind the command bar'


def test_the_control_action_row_stays_visible_while_scrolling(page) -> None:
    _open_workspace(page)
    page.locator('.settings-content').hover()
    page.mouse.wheel(0, 400)
    page.wait_for_timeout(300)
    box = page.locator('[data-testid="control-actions"]').bounding_box()
    assert box is not None
    assert box['y'] + box['height'] <= 720, 'the action row left the viewport after scrolling'


def test_emergency_stop_is_reachable_at_every_tested_viewport(browser, server: Server, session_state: dict) -> None:
    for width, height in ((1280, 720), (1920, 1080), (1024, 768)):
        context = browser.new_context(
            viewport={'width': width, 'height': height}, storage_state=session_state
        )
        page = context.new_page()
        try:
            page.goto(f'http://127.0.0.1:{server.port}/', wait_until='domcontentloaded')
            page.wait_for_selector('footer.bottombar', timeout=30_000)
            assert page.evaluate('document.documentElement.scrollHeight <= innerHeight')
            stop = page.locator('footer.bottombar button.btn.danger')
            box = stop.bounding_box()
            assert box is not None, f'emergency stop missing at {width}x{height}'
            assert box['y'] >= 0 and box['y'] + box['height'] <= height, (
                f'emergency stop is off screen at {width}x{height}: {box}'
            )
        finally:
            context.close()


def test_a_task_round_trip_through_the_ui(page) -> None:
    page.fill('#command-input', 'check my pc status')
    page.press('#command-input', 'Enter')
    page.wait_for_selector('section.detail', timeout=30_000)

    run_button = page.locator('section.detail button', has_text='Run this task')
    run_button.wait_for(timeout=30_000)
    run_button.click()

    page.wait_for_function(
        "() => document.querySelector('section.detail')?.innerText.includes('SUCCEEDED')",
        timeout=60_000,
    )
    assert 'SUCCEEDED' in page.inner_text('section.detail')


def test_multi_agent_snapshot_routes_locally_even_with_gemini_configured(page) -> None:
    outbound = []
    page.route('**/api/gemini/status', lambda route: route.fulfill(json={'ready': True}))
    page.route('**/api/gemini/turn', lambda route: (outbound.append(route.request.url), route.abort()))
    page.reload()
    page.get_by_text('Gemini: local setup ready', exact=True).wait_for()
    page.fill('#command-input', 'Hi Jarvis, check my PC and save a verified system snapshot')
    page.press('#command-input', 'Enter')

    detail = page.get_by_role('region', name='Selected task')
    detail.get_by_text('Agent workflow: 0 of 3 steps verified').wait_for()
    assert detail.get_by_text('Workspace inspection', exact=True).is_visible()
    detail.get_by_role('button', name='Approve system.snapshot_report', exact=True).click()
    detail.get_by_role('button', name='Run this task', exact=True).click()
    detail.get_by_text('Agent workflow: 3 of 3 steps verified').wait_for()
    assert outbound == []


def test_chat_and_local_voice_controls_across_window_sizes(page) -> None:
    checks = []

    def fixture_microphone(route):
        checks.append(route.request.post_data_json)
        route.fulfill(json={'device_id': 'fixture-mic', 'passed': True, 'ended_closed': True, 'provider_calls': 0})

    page.route('**/api/voice/devices', lambda route: route.fulfill(json={
        'devices': [{'device_id': 'fixture-mic', 'name': 'Fixture microphone'}],
        'preferred_input': 'fixture-mic',
    }))
    page.route('**/api/voice/microphone/check', fixture_microphone)

    for index, width in enumerate((1280, 900)):
        page.set_viewport_size({'width': width, 'height': 720})
        text = '/help' if index == 0 else '/HELP'
        entry = page.get_by_role('textbox', name='Command or goal')
        entry.fill(text)
        entry.press('Enter')
        log = page.get_by_role('log', name='Conversation')
        log.get_by_text(text, exact=True).wait_for()
        log.locator('.chat-turn').last.get_by_text('opens private notes', exact=False).wait_for()

        page.get_by_role('button', name='Settings', exact=True).click()
        settings = page.get_by_role('dialog', name='Settings', exact=True)
        settings.get_by_role('button', name='Voice & devices', exact=True).click()
        check = settings.get_by_role('button', name='Test Gemini input locally')
        settings.get_by_text('Fixture microphone', exact=True).wait_for()
        assert len(checks) == index
        check.click()
        settings.get_by_text('Microphone closed.', exact=False).wait_for()
        settings.get_by_role('button', name='Close', exact=True).click()
        assert page.get_by_role('group', name='Audio controls').is_visible()
        assert settings.is_hidden()
        assert log.get_by_text(text, exact=True).is_visible()

    assert checks == [{'device_id': 'fixture-mic'}] * 2


def test_voice_workspace_layout_and_settings(page) -> None:
    """Provider/device fixtures only: opening controls must never start capture."""
    calls = []
    page.route('**/api/gemini/status', lambda route: route.fulfill(json={'ready': True}))
    page.route('**/api/voice/devices', lambda route: route.fulfill(json={
        'devices': [{'device_id': 'layout-fixture', 'name': 'Fixture microphone'}],
        'preferred_input': 'layout-fixture',
    }))
    page.route('**/api/gemini/turn', lambda route: (calls.append(route.request.url), route.abort()))
    page.reload()
    page.get_by_text('Backend: online (live)', exact=True).wait_for()
    voice = page.get_by_role('region', name='Voice controls')
    dock = page.get_by_role('group', name='Audio controls')
    mic = dock.get_by_role('button', name='Mic', exact=True)
    mic.wait_for()
    for width, height in ((1280, 720), (900, 720), (640, 600), (1920, 1080)):
        page.set_viewport_size({'width': width, 'height': height})
        assert dock.get_by_role('button', name='Interrupt', exact=True).is_visible()
        assert voice.get_by_role('button', name='Mute replies').is_visible()
        assert mic.is_visible()
        assert mic.get_attribute('aria-pressed') == 'false'
        if width >= 900:
            assert page.get_by_role('log', name='Conversation').bounding_box()['x'] > voice.bounding_box()['x']
        if width >= 1280:
            systems = page.get_by_role('region', name='Systems').bounding_box()
            news = page.get_by_role('region', name='World News').bounding_box()
            command = page.locator('footer.bottombar').bounding_box()
            assert systems['x'] < news['x'] < command['x']
            assert voice.bounding_box()['y'] < news['y']
        assert page.locator('footer.bottombar').get_by_role('button', name='Emergency stop').is_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert page.evaluate('document.documentElement.scrollHeight <= innerHeight')
    evidence = os.environ.get('JARVIS_HUD_EVIDENCE_DIRECTORY')
    if evidence:
        destination = Path(evidence)
        destination.mkdir(parents=True, exist_ok=True)
        page.set_viewport_size({'width': 1280, 'height': 800})
        page.screenshot(path=str(destination / 'voice-workspace.png'))
    voice.get_by_role('button', name='Voice settings', exact=True).click()
    settings = page.get_by_role('dialog', name='Settings', exact=True)
    assert settings.get_by_role('combobox', name='Conversation microphone').is_visible()
    assert settings.get_by_role('button', name='Test mic and mute locally').is_visible()
    assert calls == []


def test_news_panel_refreshes_without_starting_voice(page) -> None:
    refreshes = []
    page.route('**/api/news/refresh', lambda route: (
        refreshes.append(route.request.method),
        route.fulfill(json={'updated_at': 1796700000, 'items': [{
            'headline': 'Fixture world news', 'source': 'BBC News',
            'published_at': 1796700000, 'url': 'https://www.bbc.com/news/fixture',
        }]}),
    ))
    news = page.get_by_role('region', name='World News')
    news.get_by_text('Refresh to load BBC world headlines.').wait_for()
    assert refreshes == []
    news.get_by_role('button', name='Refresh news').click()
    assert news.get_by_role('link', name='Fixture world news').get_attribute('href') == 'https://www.bbc.com/news/fixture'
    assert refreshes == ['POST']
    assert page.get_by_role('button', name='Mic', exact=True).get_attribute('aria-pressed') == 'false'


def test_private_notes_and_cached_news_commands_stay_local(page) -> None:
    provider_calls = []
    page.route('**/api/gemini/status', lambda route: route.fulfill(json={'ready': True}))
    page.route('**/api/gemini/turn', lambda route: (provider_calls.append(route.request.url), route.abort()))
    page.route('**/api/news', lambda route: route.fulfill(json={'updated_at': 1796700000, 'items': [{
        'headline': 'Fixture headline for local chat', 'source': 'BBC News',
        'published_at': None, 'url': 'https://www.bbc.com/news/fixture',
    }]}))
    page.reload()
    page.get_by_text('Gemini: local setup ready', exact=True).wait_for()
    command = page.get_by_role('textbox', name='Command or goal')
    command.fill('/remember தமிழ் நீல வானம்')
    command.press('Enter')
    page.get_by_text('Private note saved on this PC.', exact=True).wait_for()
    command.fill('/memory நீல')
    command.press('Enter')
    dialog = page.get_by_role('dialog', name='Settings', exact=True)
    dialog.get_by_text('தமிழ் நீல வானம்', exact=True).wait_for()
    dialog.get_by_role('button', name='Edit', exact=True).click()
    dialog.get_by_role('textbox', name='Edit note').fill('தமிழ் பச்சை வானம்')
    dialog.get_by_role('button', name='Save changes').click()
    dialog.get_by_text('தமிழ் பச்சை வானம்', exact=True).wait_for()
    dialog.get_by_role('button', name='Close', exact=True).click()
    command.fill('/news')
    command.press('Enter')
    page.get_by_role('log', name='Conversation').get_by_text('1. Fixture headline for local chat', exact=True).wait_for()
    assert provider_calls == []


def test_files_are_previewed_locally_and_shared_only_once(page) -> None:
    calls = []
    page.route('**/api/gemini/status', lambda route: route.fulfill(json={'ready': True}))
    page.route('**/api/gemini/turn', lambda route: (
        calls.append(route.request.post_data_json),
        route.fulfill(json={'text': 'Fixture response'}),
    ))
    page.reload()
    page.get_by_text('Gemini: local setup ready', exact=True).wait_for()
    page.get_by_role('button', name='Attach', exact=True).click()
    dialog = page.get_by_role('dialog', name='Settings', exact=True)
    dialog.get_by_label('Choose text files').set_input_files([
        {'name': 'note.txt', 'mimeType': 'text/plain', 'buffer': 'Previewed தமிழ்'.encode()},
        {'name': '.secret.txt', 'mimeType': 'text/plain', 'buffer': b'skip this file'},
    ])
    dialog.get_by_text('Previewed தமிழ்', exact=True).wait_for()
    assert dialog.get_by_text('1 file(s) skipped', exact=False).is_visible()
    assert calls == []
    dialog.get_by_role('button', name='Close', exact=True).click()
    command = page.get_by_role('textbox', name='Command or goal')
    command.fill('Normal chat')
    command.press('Enter')
    page.get_by_text('Fixture response', exact=True).wait_for()
    assert 'attachments' not in calls[0]
    page.get_by_role('button', name='Attach (1)', exact=True).click()
    dialog.get_by_role('checkbox', name='Send selected text with my next Gemini Chat message').check()
    dialog.get_by_role('button', name='Close', exact=True).click()
    command.fill('Review the attached note')
    command.press('Enter')
    page.get_by_role('button', name='Attach', exact=True).wait_for()
    page.get_by_role('log', name='Conversation').get_by_text('Fixture response', exact=True).last.wait_for()
    assert calls[1]['attachments'] == [{'name': 'note.txt', 'text': 'Previewed தமிழ்'}]
    command.fill('Next chat')
    command.press('Enter')
    page.get_by_role('log', name='Conversation').get_by_text('Next chat', exact=True).wait_for()
    page.wait_for_function("document.querySelectorAll('.chat-message:not(.owner)').length === 3 && !document.body.innerText.includes('Submitting…')")
    assert len(calls) == 3 and 'attachments' not in calls[2]


def test_verified_free_tier_chat_across_window_sizes(page) -> None:
    calls = []
    page.route('**/api/gemini/status', lambda route: route.fulfill(json={'ready': True}))
    def answer(route):
        calls.append(route.request.post_data_json)
        route.fulfill(json={'text': 'Gemini fixture reply', 'input_text': '', 'audio': '',
                            'mime_type': 'audio/wav', 'provider': 'Gemini Live', 'tier': 'free',
                            'capture_closed': True})
    page.route('**/api/gemini/turn', answer)
    page.reload()
    mode = page.get_by_role('combobox', name='Command mode')
    mode.wait_for()
    page.get_by_text('Backend: online', exact=False).wait_for()
    for compact in (False, True):
        page.set_viewport_size({'width': 900 if compact else 1280, 'height': 720})
        entry = page.get_by_role('textbox', name='Command or goal')
        entry.fill('Hello Gemini' if not compact else 'Vanakkam')
        entry.press('Enter')
        page.get_by_role('log').get_by_text('Gemini fixture reply', exact=False).last.wait_for()
        assert page.get_by_role('combobox', name='Command mode').input_value() == 'chat'
    assert [call['text'] for call in calls] == ['Hello Gemini', 'Vanakkam']


def test_emergency_stop_from_the_ui_blocks_new_work(page) -> None:
    page.locator('footer.bottombar button.btn.danger').click()
    page.wait_for_function(
        "() => document.body.innerText.toLowerCase().includes('emergency stop')",
        timeout=30_000,
    )
    page.fill('#command-input', 'check my pc status')
    page.press('#command-input', 'Enter')
    page.wait_for_timeout(1000)
    text = page.inner_text('body').lower()
    assert 'stop' in text


def test_mission_creation_and_workflow_review_use_the_real_backend(page) -> None:
    _open_workspace(page)
    panel = page.get_by_role('region', name='Missions and workflows')
    panel.get_by_label('Mission goal').fill('Review the system report')
    panel.get_by_label('Checkpoints, one per line').fill('Verify report content')
    panel.get_by_role('button', name='Create mission', exact=True).click()
    panel.get_by_text('Review the system report', exact=True).wait_for()
    assert panel.get_by_role('button', name='Complete mission').is_disabled()
    review_dir = os.environ.get('JARVIS_REVIEW_DIR')
    if review_dir:
        Path(review_dir).mkdir(parents=True, exist_ok=True)
        panel.scroll_into_view_if_needed()
        panel.screenshot(path=str(Path(review_dir) / 'missions-panel.png'))

    panel.get_by_role('button', name='Workflow review', exact=True).click()
    panel.get_by_label('Workflow name').fill('Local report review')
    panel.get_by_label('Steps, one per line').fill('Collect statistics\nVerify report')
    panel.get_by_role('button', name='Propose workflow', exact=True).click()
    panel.get_by_text('Local report review', exact=True).wait_for()
    with page.expect_response(lambda response: response.url.endswith('/approve')) as approved:
        panel.get_by_role('button', name='Approve reviewed version').click()
    assert approved.value.status == 200
    panel.get_by_text('approved', exact=True).wait_for()
    if review_dir:
        panel.screenshot(path=str(Path(review_dir) / 'workflows-panel.png'))
    panel.get_by_role('button', name='Edit proposal').click()
    panel.get_by_label('Steps, one per line').fill('Collect statistics\nVerify checksum')
    with page.expect_response(lambda response: response.url.endswith('/versions') and response.request.method == 'POST') as published:
        panel.get_by_role('button', name='Publish revised proposal').click()
    assert published.value.status == 200
    panel.get_by_text('candidate', exact=True).wait_for()
    panel.get_by_role('button', name='Version history').click()
    panel.get_by_text('Version 1 · Local report review', exact=True).wait_for()
    panel.get_by_text('Version 2 · Local report review', exact=True).wait_for()
    panel.get_by_role('button', name='Delete workflow', exact=True).click()
    panel.get_by_role('button', name='Keep workflow').click()
    assert panel.get_by_text('Local report review', exact=True).is_visible()
    panel.get_by_role('button', name='Delete workflow', exact=True).click()
    with page.expect_response(lambda response: response.request.method == 'DELETE') as deleted:
        panel.get_by_role('button', name='Confirm delete').click()
    assert deleted.value.status == 200
    panel.get_by_text('No workflows proposed yet.', exact=True).wait_for()


def test_supervised_multistep_mission_uses_the_real_backend(page) -> None:
    resume = page.get_by_role('button', name='Resume execution', exact=True)
    if page.request.get(page.url.rstrip('/') + '/api/status').json()['stopped']:
        resume.wait_for()
        resume.click()
        resume.wait_for(state='hidden')
    _open_workspace(page)
    panel = page.get_by_role('region', name='Missions and workflows')
    panel.get_by_label('Mission goal').fill('Bounded checkpoint execution')
    panel.get_by_label('Checkpoints, one per line').fill('check my pc status\ncheck system statistics')
    panel.get_by_role('button', name='Create mission', exact=True).click()
    row = panel.get_by_role('listitem').filter(has=page.get_by_text('Bounded checkpoint execution', exact=True))
    row.get_by_role('button', name='Start mission execution').wait_for()
    review_dir = os.environ.get('JARVIS_REVIEW_DIR')
    if review_dir:
        row.screenshot(path=str(Path(review_dir) / 'mission-start.png'))
    with page.expect_response(lambda response: response.url.endswith('/advance')) as advanced:
        row.get_by_role('button', name='Start mission execution').click()
    assert advanced.value.status == 200, advanced.value.text()
    assert advanced.value.json()['outcome'] == 'completed'
    row.get_by_text('completed', exact=True).wait_for()
    assert row.get_by_text('2 verified / 2 checkpoints', exact=False).is_visible()
    assert row.get_by_text('Linked task:', exact=False).count() == 2
    for width, height in ((390, 844), (1280, 720), (1920, 1080)):
        page.set_viewport_size({'width': width, 'height': height})
        assert page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
        assert page.locator('.settings-footer').get_by_role('button', name='Emergency stop', exact=True).is_visible()
    page.set_viewport_size({'width': 1280, 'height': 720})
    if review_dir:
        row.screenshot(path=str(Path(review_dir) / 'mission-completed.png'))


def test_single_window_dock_stays_visible_on_short_viewport(page) -> None:
    page.set_viewport_size({'width': 800, 'height': 450})
    assert page.get_by_role('main', name='JARVIS workspace').is_visible()
    assert page.get_by_role('button', name='Compact corner').count() == 0
    assert page.evaluate('document.documentElement.scrollHeight <= innerHeight')
    for control in (page.locator('footer').get_by_role('button', name='Emergency stop'),
                    page.get_by_role('textbox', name='Command or goal')):
        box = control.bounding_box()
        assert box is not None and box['y'] >= 0 and box['y'] + box['height'] <= 450


def test_settings_drawer_works_across_window_sizes(page) -> None:
    for width in (1280, 800):
        page.set_viewport_size({'width': width, 'height': 720})
        opener = page.get_by_role('button', name='Settings', exact=True)
        opener.click()
        drawer = page.get_by_role('dialog', name='Settings')
        drawer.get_by_role('heading', name='Providers, credentials and spending').wait_for()
        drawer.get_by_role('button', name='System & limits').click()
        assert drawer.get_by_role('heading', name='System & limits').is_visible()
        drawer.get_by_role('button', name='Tools', exact=True).click()
        assert drawer.get_by_role('heading', name='Registered tools').is_visible()
        assert drawer.evaluate('(node) => node.scrollWidth <= node.clientWidth')
        stop = drawer.get_by_role('button', name='Emergency stop')
        stop.click(trial=True)
        page.keyboard.press('Escape')
        assert drawer.is_hidden()
        assert opener.evaluate('(node) => document.activeElement === node')


def test_local_camera_preview_uses_only_fake_video_and_releases_it(
    browser_driver, server: Server, session_state: dict,
) -> None:
    fake_camera = _launch(browser_driver, args=['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'])
    try:
        origin = f'http://127.0.0.1:{server.port}'
        context = fake_camera.new_context(storage_state=session_state)
        context.grant_permissions(['camera'], origin=origin)
        page = context.new_page()
        page.goto(origin)
        start = page.get_by_role('button', name='Start camera')
        start.wait_for()
        camera = page.get_by_label('Local camera video')
        assert camera.evaluate('(video) => video.srcObject === null')
        start.click()
        status = page.get_by_role('region', name='Local camera preview').get_by_role('status')
        page.wait_for_function(
            """() => {
              const state = document.querySelector('[aria-label="Local camera preview"] [role="status"]');
              return state && !/Starting|Waiting/.test(state.textContent || '');
            }""",
            timeout=10_000,
        )
        assert status.inner_text() == 'Camera on'
        assert camera.evaluate(
            '(v) => v.srcObject.getVideoTracks().length === 1 && v.srcObject.getAudioTracks().length === 0'
        )
        footer = page.get_by_role('contentinfo')
        track = camera.evaluate_handle('(v) => v.srcObject.getVideoTracks()[0]')
        with page.expect_response(lambda response: response.url.endswith('/api/emergency-stop')) as stopped:
            footer.get_by_role('button', name='Emergency stop', exact=True).click()
        assert stopped.value.status == 200
        assert page.request.get(origin + '/api/status').json()['stopped'] is True
        page.get_by_text('Camera off', exact=True).wait_for()
        assert camera.evaluate('(video) => video.srcObject === null')
        assert track.evaluate('(track) => track.readyState') == 'ended'
        assert start.is_disabled()

        with page.expect_response(lambda response: response.url.endswith('/api/emergency-resume')) as resumed:
            footer.get_by_role('button', name='Resume execution', exact=True).click()
        assert resumed.value.status == 200
        page.wait_for_function(
            "() => [...document.querySelectorAll('button')].some(b => b.textContent === 'Start camera' && !b.disabled)"
        )
        assert page.request.get(origin + '/api/status').json()['stopped'] is False
        assert status.inner_text() == 'Camera off'
        assert camera.evaluate('(video) => video.srcObject === null')
        start.click()
        page.get_by_text('Camera on', exact=True).wait_for()
        restarted_track = camera.evaluate_handle('(v) => v.srcObject.getVideoTracks()[0]')
        page.get_by_role('button', name='Settings', exact=True).click()
        assert restarted_track.evaluate('(track) => track.readyState') == 'ended'
        page.keyboard.press('Escape')
        assert camera.evaluate('(video) => video.srcObject === null')
        assert start.is_enabled()
    finally:
        fake_camera.close()


def test_workbench_projects_editor_artifacts_and_business_drafts(page) -> None:
    provider_calls = []
    page.route('**/api/gemini/turn', lambda route: (provider_calls.append(route.request.url), route.abort()))
    page.get_by_role('button', name='Settings', exact=True).click()
    dialog = page.get_by_role('dialog', name='Settings', exact=True)
    dialog.get_by_role('button', name='Saved projects', exact=True).click()
    dialog.get_by_label('Project name').fill('Caption project')
    dialog.get_by_label('Windows folder path').fill(r'C:\Projects\Captions')
    dialog.get_by_label('Preferred editor').select_option('capcut')
    dialog.get_by_role('button', name='Save project', exact=True).click()
    dialog.get_by_text('Project bookmark saved.', exact=True).wait_for()
    page.reload()
    page.get_by_role('button', name='Settings', exact=True).click()
    dialog.get_by_role('button', name='Saved projects', exact=True).click()
    dialog.get_by_text(r'C:\Projects\Captions', exact=True).wait_for()
    assert dialog.get_by_role('button', name='Request Notepad launch').is_visible()

    dialog.get_by_role('button', name='Video editors', exact=True).click()
    dialog.get_by_label('Timeline title').fill('Caption project')
    dialog.get_by_label('Caption timing').fill('0 | 1 | வணக்கம்\n1 | 2 | தமிழ்')
    dialog.get_by_role('button', name='Export handoff').click()
    dialog.get_by_text(re.compile(r'captions\.srt$')).wait_for()
    dialog.get_by_label('Video editor', exact=True).select_option('aftereffects')
    dialog.get_by_role('button', name='Export handoff').click()
    dialog.get_by_text(re.compile(r'editable-captions\.jsx$')).wait_for()

    dialog.get_by_role('button', name='Business drafts', exact=True).click()
    dialog.get_by_label('Draft template').select_option('reply')
    dialog.get_by_label('Confirmed request or scope').fill('Tamil captions for a 30-second clip.')
    dialog.get_by_role('button', name='Prepare draft').click()
    draft = dialog.get_by_label('Review and edit draft').input_value()
    assert 'Tamil captions for a 30-second clip.' in draft
    assert 'provide a quote here on Fiverr' in draft
    assert provider_calls == []
