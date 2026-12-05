"""A controlled local fixture for the uncertain-effect case.

The fixture is a submission sink that runs on the loopback interface and nowhere
else. It accepts a submission, **applies the effect**, and then **loses the
response**: the socket is closed without an answer, exactly as if the network had
dropped the reply after the server had already committed the work.

That is the hard case. A client cannot tell "the request never arrived" from "the
request landed and the answer was lost", so a consequential submission has to treat
the second case as uncertain. This fixture produces the second case on purpose, so
the behaviour can be measured instead of argued about.

The sink keeps a ledger: one line per applied effect, with the idempotency key.
A second submission with the same key is refused by the sink, so even a mistaken
retry cannot duplicate the effect - and the receipt endpoint reports how many
times the effect actually landed.

Nothing here reaches the network: the server binds 127.0.0.1 on an ephemeral port
and refuses any request for another host.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ..core.errors import ToolFailed, UncertainEffect
from ..core.ids import new_id
from ..tasks.models import RiskLevel
from ..tools.base import Tool, ToolOutcome, ToolSpec

#: The behaviour of the sink after it has applied an effect.
LOST_RESPONSE = 'lost_response'
HANG = 'hang'


class _QuietServer(ThreadingHTTPServer):
    """A server that does not print a traceback for a deliberately closed socket.

    The sink closes the connection without a response on purpose. That is the
    behaviour under test, not a fault, so it is not reported as one.
    """

    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:  # noqa: ANN401
        return


@dataclass(frozen=True)
class SinkSubmission:
    """One submission the sink accepted and applied."""

    idempotency_key: str
    payload: str
    receipt_id: str
    applied_at: float


class SubmissionSink:
    """A local sink that applies an effect and then loses the response."""

    def __init__(
        self,
        *,
        ledger_path: Path | str,
        mode: str = LOST_RESPONSE,
        host: str = '127.0.0.1',
    ):
        if host not in ('127.0.0.1', 'localhost'):
            raise ValueError(f'The sink may only bind the loopback interface, not {host!r}')
        self.ledger_path = Path(ledger_path)
        self.mode = mode
        self.host = host
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._applied: dict[str, SinkSubmission] = {}

    # ------------------------------------------------------------------- control
    def start(self) -> str:
        """Start the sink and return its base URL."""
        sink = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args: Any) -> None:  # noqa: ANN401 - silence the server
                return

            def do_POST(self) -> None:  # noqa: N802 - the http.server API
                if self.path != '/submit':
                    self.send_error(404)
                    return
                length = int(self.headers.get('Content-Length') or 0)
                raw = self.rfile.read(length) if length else b'{}'
                try:
                    payload = json.loads(raw.decode('utf-8'))
                except ValueError:
                    self.send_error(400)
                    return
                key = str(payload.get('idempotency_key') or '')
                if not key:
                    self.send_error(400)
                    return
                submission = sink._apply(key, str(payload.get('payload') or ''))
                if submission is None:
                    # The key was already applied. The sink refuses the second
                    # effect rather than repeating it.
                    body = json.dumps({'error': 'already_applied'}).encode('utf-8')
                    self.send_response(409)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if sink.mode == HANG:
                    # The effect is applied and the answer never comes. The client
                    # waits until it is killed or times out.
                    while True:
                        threading.Event().wait(3600)
                # The effect is applied and the response is lost: the connection is
                # closed with no status line and no body.
                self.close_connection = True
                self.wfile.close()

            def do_GET(self) -> None:  # noqa: N802 - the http.server API
                if self.path.startswith('/receipt'):
                    key = self.path.partition('key=')[2]
                    receipt = sink.receipt(key)
                    body = json.dumps(receipt).encode('utf-8')
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == '/count':
                    body = json.dumps({'applied': len(sink._applied)}).encode('utf-8')
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_error(404)

        server = _QuietServer((self.host, 0), Handler)
        self._server = server
        self._thread = threading.Thread(target=server.serve_forever, daemon=True)
        self._thread.start()
        return f'http://{self.host}:{server.server_address[1]}'

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def __enter__(self) -> SubmissionSink:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    # --------------------------------------------------------------------- ledger
    def _apply(self, key: str, payload: str) -> SinkSubmission | None:
        """Apply the effect once. A repeated key is refused."""
        with self._lock:
            if key in self._applied:
                return None
            submission = SinkSubmission(
                idempotency_key=key,
                payload=payload,
                receipt_id=new_id('rcpt'),
                applied_at=0.0,
            )
            self._applied[key] = submission
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            with self.ledger_path.open('a', encoding='utf-8') as stream:
                stream.write(
                    json.dumps(
                        {
                            'receipt_id': submission.receipt_id,
                            'idempotency_key': key,
                            'payload': payload,
                        },
                        sort_keys=True,
                    )
                    + '\n'
                )
            return submission

    def applied_count(self, key: str) -> int:
        """How many times the effect for this key landed."""
        with self._lock:
            return 1 if key in self._applied else 0

    def ledger_entries(self) -> list[dict[str, Any]]:
        """Every applied effect, read back from the ledger file."""
        if not self.ledger_path.is_file():
            return []
        entries: list[dict[str, Any]] = []
        for line in self.ledger_path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except ValueError:
                continue
        return entries

    def receipt(self, key: str) -> dict[str, Any]:
        """The receipt for one idempotency key."""
        count = self.applied_count(key)
        return {
            'effect_id': f'receipt-{key[:12]}',
            'idempotency_key': key,
            'applied': count > 0,
            'count': count,
            'detail': (
                'the effect is present in the ledger'
                if count == 1
                else f'the effect is present {count} times'
                if count > 1
                else 'the effect is not in the ledger'
            ),
        }


class SubmissionTool(Tool):
    """A tool that submits to the sink.

    The tool never decides that an effect landed. When the response is lost, it
    raises UncertainEffect, and the broker records the action as uncertain instead
    of claiming a success.
    """

    spec = ToolSpec(
        tool_id='fixture.submission',
        version='1.0.0',
        title='submit to the local fixture sink',
        risk=RiskLevel.R2,
        effects=('fixture:submit',),
        args_model=None,  # replaced below
    )

    def __init__(self, base_url: str, *, timeout: float = 10.0):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout

    def run(self, args: Any, ctx: Any) -> ToolOutcome:
        # The destination key is the action's idempotency key, so the sink refuses
        # a repeat and a receipt can be looked up with the very same key.
        key = str(getattr(ctx, 'idempotency_key', '') or '')
        if not key:
            raise ToolFailed(
                'The action carries no idempotency key, so the submission cannot be '
                'made repeatable',
                code='fixture_no_idempotency_key',
            )
        payload = str(getattr(args, 'payload', '') or '')
        body = json.dumps({'idempotency_key': key, 'payload': payload}).encode('utf-8')
        request = urllib.request.Request(
            f'{self.base_url}/submit',
            data=body,
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                response.read()
        except urllib.error.HTTPError as exc:
            body_text = exc.read().decode('utf-8', 'replace')
            if exc.code == 409:
                raise ToolFailed(
                    f'The sink refused a repeated submission: {body_text}',
                    code='fixture_already_applied',
                ) from exc
            raise ToolFailed(f'The sink refused the submission: {exc.code}', code='fixture_rejected') from exc
        except urllib.error.URLError as exc:
            reason = getattr(exc, 'reason', exc)
            if isinstance(reason, ConnectionRefusedError):
                # Nothing was listening, so nothing could have been applied.
                raise ToolFailed(
                    'The sink was not listening; nothing was submitted',
                    code='fixture_unreachable',
                ) from exc
            raise UncertainEffect(
                f'The submission response was lost after the request was sent: {reason}'
            ) from exc
        except (TimeoutError, ConnectionError, OSError) as exc:
            raise UncertainEffect(
                f'The submission response was lost after the request was sent: {type(exc).__name__}'
            ) from exc
        return ToolOutcome(output={'submitted': True, 'idempotency_key': key})


def build_submission_tool(base_url: str, *, timeout: float = 10.0) -> SubmissionTool:
    """Build the submission tool with its argument model."""
    from pydantic import BaseModel, ConfigDict

    class SubmissionArgs(BaseModel):
        model_config = ConfigDict(extra='forbid')

        payload: str = ''

    tool = SubmissionTool(base_url, timeout=timeout)
    tool.spec = ToolSpec(
        tool_id='fixture.submission',
        version='1.0.0',
        title='submit to the local fixture sink',
        risk=RiskLevel.R2,
        effects=('fixture:submit',),
        args_model=SubmissionArgs,
    )
    return tool


__all__ = [
    'HANG',
    'LOST_RESPONSE',
    'SinkSubmission',
    'SubmissionSink',
    'SubmissionTool',
    'build_submission_tool',
]
