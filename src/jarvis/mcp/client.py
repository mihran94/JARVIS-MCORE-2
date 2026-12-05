"""JSON-RPC over stdio for MCP servers.

The transport speaks newline delimited JSON-RPC 2.0, which is what the MCP stdio
transport uses. The host never starts a server with a shell: the command and its
arguments are a fixed argv taken from the allow-list, the environment is reduced to a
minimum, and the server's standard error is discarded so it cannot flood the owner's
terminal.

There is also an in-process transport, used by the test fixture, so the whole policy
path can be exercised without starting a subprocess.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import subprocess
import threading
from collections.abc import Callable
from typing import Any, Protocol

from ..core.clock import monotonic
from ..core.errors import ToolFailed
from .models import McpServerSpec

#: Protocol version advertised to the server.
PROTOCOL_VERSION = '2024-11-05'

#: Largest single JSON-RPC message the host will read.
MAX_LINE_BYTES = 1_048_576

#: Sentinel pushed by the reader thread when the server closes the pipe.
_EOF = object()


class McpTransport(Protocol):
    """A JSON-RPC transport for one server."""

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]: ...

    def close(self) -> None: ...


class InProcessTransport:
    """Transport that calls a handler directly. Used by the test fixture."""

    def __init__(self, handler: Callable[[str, dict[str, Any]], dict[str, Any]]):
        self._handler = handler
        self.closed = False

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if self.closed:
            raise ToolFailed('In-process MCP transport is closed', code='mcp_transport_closed')
        result = self._handler(method, dict(params or {}))
        if not isinstance(result, dict):
            raise ToolFailed('MCP handler must return an object', code='mcp_malformed_response')
        return result

    def close(self) -> None:
        self.closed = True


class StdioMcpClient:
    """Starts one allow-listed MCP server and speaks JSON-RPC over its pipes."""

    def __init__(
        self,
        spec: McpServerSpec,
        *,
        timeout: float = 15.0,
        max_line_bytes: int = MAX_LINE_BYTES,
    ):
        self.spec = spec
        self.timeout = timeout
        self.max_line_bytes = max_line_bytes
        self._process: subprocess.Popen[bytes] | None = None
        self._queue: queue.Queue[Any] = queue.Queue()
        self._reader: threading.Thread | None = None
        self._lock = threading.Lock()
        self._next_id = 0

    # ------------------------------------------------------------------- process
    def start(self) -> None:
        """Start the server process. Calling it twice is a no-op."""
        if self._process is not None:
            return
        argv = [self.spec.command, *self.spec.args]
        try:
            self._process = subprocess.Popen(  # noqa: S603 - fixed argv from the allow-list
                argv,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=self._build_env(),
                bufsize=0,
            )
        except OSError as exc:
            raise ToolFailed(
                f'Could not start MCP server {self.spec.server_id!r}: {exc}', code='mcp_start_failed'
            ) from exc
        self._reader = threading.Thread(target=self._read_loop, name='mcp-stdio-reader', daemon=True)
        self._reader.start()

    def _build_env(self) -> dict[str, str]:
        """A minimal environment. Only declared variable names are passed through."""
        env = {
            'PATH': os.environ.get('PATH', ''),
            'PYTHONUNBUFFERED': '1',
            'PYTHONIOENCODING': 'utf-8',
        }
        for name in ('HOME', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP'):
            value = os.environ.get(name)
            if value:
                env[name] = value
        for name in self.spec.env_names:
            value = os.environ.get(name)
            if value:
                env[name] = value
        return env

    def _read_loop(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            self._queue.put(_EOF)
            return
        try:
            for raw in process.stdout:
                if len(raw) > self.max_line_bytes:
                    self._queue.put(RuntimeError('MCP response exceeded the size limit'))
                    break
                line = raw.strip()
                if line:
                    self._queue.put(line)
        except Exception as exc:  # noqa: BLE001 - the reader must never kill the host
            self._queue.put(exc)
        finally:
            self._queue.put(_EOF)

    def close(self) -> None:
        """Stop the server and release its pipes."""
        process = self._process
        self._process = None
        if process is None:
            return
        if process.stdin is not None:
            with contextlib.suppress(OSError):
                process.stdin.close()
        try:
            process.terminate()
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                process.kill()
                process.wait(timeout=5)
        except OSError:
            return

    # ------------------------------------------------------------------- request
    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send one JSON-RPC request and wait for its answer."""
        self.start()
        with self._lock:
            self._next_id += 1
            request_id = self._next_id
        message = {
            'jsonrpc': '2.0',
            'id': request_id,
            'method': method,
            'params': dict(params or {}),
        }
        payload = json.dumps(message, ensure_ascii=False).encode('utf-8') + b'\n'
        process = self._process
        if process is None or process.stdin is None:
            raise ToolFailed('MCP server is not running', code='mcp_not_running')
        try:
            process.stdin.write(payload)
            process.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise ToolFailed(
                f'MCP server closed the connection: {exc}', code='mcp_transport_closed'
            ) from exc

        deadline = monotonic() + self.timeout
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise ToolFailed('MCP request timed out', code='mcp_timeout')
            try:
                item = self._queue.get(timeout=remaining)
            except queue.Empty:
                raise ToolFailed('MCP request timed out', code='mcp_timeout') from None
            if item is _EOF:
                raise ToolFailed('MCP server closed the connection', code='mcp_transport_closed')
            if isinstance(item, Exception):
                raise ToolFailed(f'MCP transport error: {item}', code='mcp_transport_error') from item
            try:
                response = json.loads(item)
            except (TypeError, ValueError) as exc:
                raise ToolFailed(
                    'MCP server returned malformed JSON', code='mcp_malformed_response'
                ) from exc
            if not isinstance(response, dict):
                raise ToolFailed('MCP response must be an object', code='mcp_malformed_response')
            if response.get('id') != request_id:
                continue
            if 'error' in response:
                error = response.get('error')
                message_text = 'unknown error'
                if isinstance(error, dict):
                    message_text = str(error.get('message', message_text))
                raise ToolFailed(f'MCP server error: {message_text}', code='mcp_server_error')
            result = response.get('result')
            if not isinstance(result, dict):
                raise ToolFailed('MCP result must be an object', code='mcp_malformed_response')
            return result


class McpClient:
    """The MCP methods the host uses, over any transport."""

    def __init__(
        self,
        spec: McpServerSpec,
        *,
        transport: McpTransport | None = None,
        timeout: float = 15.0,
    ):
        self.spec = spec
        self.timeout = timeout
        self._transport = transport

    @property
    def transport(self) -> McpTransport:
        """The transport, created on first use."""
        if self._transport is None:
            self._transport = StdioMcpClient(self.spec, timeout=self.timeout)
        return self._transport

    def initialize(self) -> dict[str, Any]:
        """Perform the MCP handshake."""
        result = self.transport.request(
            'initialize',
            {
                'protocolVersion': PROTOCOL_VERSION,
                'capabilities': {},
                'clientInfo': {'name': 'jarvis-mcore-2', 'version': '0.2.0'},
            },
        )
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        """Ask the server which tools it offers."""
        result = self.transport.request('tools/list', {})
        tools = result.get('tools', [])
        if not isinstance(tools, list):
            raise ToolFailed('MCP tools/list must return a list', code='mcp_malformed_response')
        return [tool for tool in tools if isinstance(tool, dict)]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call one tool on the server."""
        return self.transport.request(
            'tools/call', {'name': name, 'arguments': dict(arguments)}
        )

    def close(self) -> None:
        """Release the transport."""
        if self._transport is not None:
            self._transport.close()


__all__ = [
    'InProcessTransport',
    'MAX_LINE_BYTES',
    'McpClient',
    'McpTransport',
    'PROTOCOL_VERSION',
    'StdioMcpClient',
]
