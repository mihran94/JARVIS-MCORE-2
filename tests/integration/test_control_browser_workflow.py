"""The browser workflow that is really proved (BROW-01).

One workflow, end to end, against a page this test serves itself on the loopback
interface: navigate to the page, type into its field, submit the form with the
owner's exact approval, and read the result back.

The claim this file earns is narrow and true: **the browser path is proved
against a local page**. It is *not* proved against a real site. Nothing outside
this machine is contacted, no site has been visited, and the owner's own
browser is never driven: the run happens in an isolated Playwright context, so
the ledger records it as an isolated-browser exercise and never as a live
application.

The security half of the proof is here too: an origin the owner did not
approve is refused, and the refused page is never even requested.
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from jarvis.control.adapters.browser import BrowserEngineProbe
from jarvis.control.exercises import EVIDENCE_ISOLATED_BROWSER
from jarvis.core.errors import InvalidState

#: The message the workflow types into the page and reads back.
MESSAGE = 'hello from the control engine'


def _chromium_is_available() -> bool:
    """Whether this machine can actually launch the browser this test needs."""
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return False
    return BrowserEngineProbe().probe('chromium').available


needs_chromium = pytest.mark.skipif(
    not _chromium_is_available(),
    reason='the Playwright Chromium build is not installed on this machine',
)


def _page(result: str) -> str:
    """The local page: one field, one submit button, one result line."""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<title>JARVIS loopback form</title></head><body>'
        '<h1>Loopback form</h1>'
        '<form id="the-form" method="get" action="/">'
        '<label for="field">Message</label>'
        '<input id="field" name="message" type="text" value="">'
        '<button id="submit" type="submit">Send</button>'
        '</form>'
        f'<p id="result">{result}</p>'
        '</body></html>'
    )


class _Handler(BaseHTTPRequestHandler):
    """Serves the form and counts what the browser actually sent it."""

    def do_GET(self) -> None:  # noqa: N802 - the name is fixed by the base class
        form: _FormServer = self.server.form  # type: ignore[attr-defined]
        form.requests += 1
        parts = urlsplit(self.path)
        if parts.path != '/':
            self.send_response(404)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        message = (parse_qs(parts.query).get('message') or [''])[0]
        if message:
            form.submissions += 1
            body = _page(f'received: {message}').encode('utf-8')
        else:
            body = _page('nothing received yet').encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: Any) -> None:
        return  # the test output stays clean


class _FormServer:
    """A loopback HTTP server that serves the form this test drives."""

    def __init__(self) -> None:
        self.requests = 0
        self.submissions = 0
        self._server = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
        self._server.form = self  # type: ignore[attr-defined]
        self.port = int(self._server.server_address[1])
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def origin(self) -> str:
        return f'http://127.0.0.1:{self.port}'

    @property
    def url(self) -> str:
        return f'{self.origin}/'

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


@pytest.fixture(autouse=True)
def browser(app):
    """The isolated browser context, closed again when the test ends.

    The adapter owns a browser process. A test that leaves it open would keep
    that process alive for the whole session, so it is closed here.
    """
    adapter = app.control.adapter('browser')
    try:
        yield adapter
    finally:
        adapter.close()


@pytest.fixture
def form_server():
    server = _FormServer()
    try:
        yield server
    finally:
        server.close()


@pytest.fixture
def other_server():
    """A second loopback page the owner never approved."""
    server = _FormServer()
    try:
        yield server
    finally:
        server.close()


def _session(app, origin: str):
    """A scoped session: this browser application, this origin, these categories."""
    return app.control.sessions.start(
        allowed_apps=('chromium',),
        allowed_origins=(origin,),
        # pointer covers navigate, click, submit and read; text covers typing.
        allowed_categories=('pointer', 'text'),
        ttl_seconds=120,
    )


def _target(url: str) -> dict[str, Any]:
    """The tab this workflow drives. One tab in an isolated context is in front."""
    return {
        'target_id': 'tab_loopback',
        'app_id': 'chromium',
        'kind': 'tab',
        'url': url,
        'foreground': True,
    }


def _submit(app, tool_id: str, typed_args: dict[str, Any]) -> dict[str, Any]:
    # The adapter is named explicitly: a control action never falls back to the
    # default simulator, so the browser run really runs in the browser adapter.
    typed_args.setdefault('adapter_id', 'browser')
    return app.orchestrator.submit_typed_action(tool_id=tool_id, typed_args=typed_args)


def _run(app, task_id: str) -> dict[str, Any]:
    return app.orchestrator.run(task_id)


@needs_chromium
def test_the_browser_workflow_runs_end_to_end_against_a_local_page(app, form_server):
    """navigate, type, submit with the owner's approval, read back what the page says."""
    _session(app, form_server.origin)
    target = _target(form_server.url)

    # 1. The navigation is scoped to the approved origin and it loads the page.
    task = _submit(app, 'control.browser_navigate', {'target': target, 'url': form_server.url})
    assert task['actions'][0]['status'] == 'approved', 'the session grants a routine navigation'
    task = _run(app, task['task']['task_id'])
    assert task['actions'][0]['status'] == 'succeeded'
    assert form_server.requests == 1

    # 2. The field is typed into, through the typed browser tool.
    task = _submit(
        app,
        'control.browser_type',
        {'target': target, 'selector': '#field', 'text': MESSAGE},
    )
    task = _run(app, task['task']['task_id'])
    assert task['actions'][0]['status'] == 'succeeded'

    # 3. The submission is an external consequence: it waits for the owner's
    #    exact approval, and nothing reaches the page before it is given.
    task = _submit(app, 'control.browser_submit', {'target': target, 'selector': '#submit'})
    action = task['actions'][0]
    assert action['risk'] == 'R2'
    assert action['status'] == 'proposed', 'a submission waits for the owner'
    assert task['task']['status'] == 'WAITING_APPROVAL'
    assert form_server.submissions == 0, 'nothing was submitted without the approval'
    with pytest.raises(InvalidState):
        _run(app, task['task']['task_id'])

    app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    task = _run(app, task['task']['task_id'])
    assert task['actions'][0]['status'] == 'succeeded'
    assert form_server.submissions == 1, 'the approved submission reached the page once'

    # 4. The result is read back and it is what the page actually reported.
    result_url = task['actions'][0]['result']['output']['evidence']['url']
    task = _submit(app, 'control.browser_read', {'target': _target(result_url), 'selector': '#result'})
    task = _run(app, task['task']['task_id'])
    read = task['actions'][0]
    assert read['status'] == 'succeeded'
    text = read['result']['output']['evidence']['text']
    assert text == f'received: {MESSAGE}', text
    assert read['evidence'] and read['evidence'][0]['result'] == 'pass'


@needs_chromium
def test_the_browser_run_is_recorded_as_an_isolated_browser_exercise(app, form_server):
    """The proof is honest about what it is: an isolated context, never the owner's browser."""
    _session(app, form_server.origin)
    target = _target(form_server.url)

    task = _submit(app, 'control.browser_navigate', {'target': target, 'url': form_server.url})
    _run(app, task['task']['task_id'])

    record = app.control.exercises.latest('chromium')
    assert record is not None
    assert record.kind == EVIDENCE_ISOLATED_BROWSER
    assert record.adapter_id == 'browser'
    assert record.adapter_version is not None
    assert record.action == 'browser_navigate'
    # An isolated browser exercise proves the DOM adapter, never an application.
    from jarvis.control.inventory import classify_detailed

    status, _note, evidence = classify_detailed(
        'chromium', 'Playwright Chromium', 'chromium.exe', ledger=app.control.exercises
    )
    assert status == 'not_tested'
    assert evidence.kind == EVIDENCE_ISOLATED_BROWSER


@needs_chromium
def test_an_origin_the_owner_did_not_approve_is_refused_and_never_requested(
    app, form_server, other_server
):
    """The security half of the proof: the allow-list refuses, and the page is untouched.

    The owner even approves the action itself. The approval is for one action;
    it is not a licence to widen the origin scope, so the session scope still
    refuses the navigation and the unapproved page receives nothing.
    """
    _session(app, form_server.origin)
    target = _target(other_server.url)

    task = _submit(app, 'control.browser_navigate', {'target': target, 'url': other_server.url})
    action = task['actions'][0]
    assert action['status'] == 'proposed', 'the session grant does not cover this origin'

    app.orchestrator.approve_action(action['action_id'], action['action_hash'])
    task = _run(app, task['task']['task_id'])

    assert task['actions'][0]['status'] == 'failed'
    assert task['actions'][0]['result']['error_code'] == 'origin_not_in_session_scope'
    assert other_server.requests == 0, 'the unapproved origin was never requested'
    assert other_server.submissions == 0
