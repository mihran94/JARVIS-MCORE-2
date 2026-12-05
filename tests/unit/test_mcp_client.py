"""The MCP transports: the in-process fixture and the real stdio transport."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from jarvis.core.errors import ToolFailed
from jarvis.mcp import (
    FakeMcpServer,
    McpServerSpec,
    StdioMcpClient,
    build_fixture_client,
)
from jarvis.mcp.client import PROTOCOL_VERSION

STDIO_SERVER = """import json
import sys

TOOLS = [
    {
        'name': 'echo',
        'description': 'Echo the given text.',
        'inputSchema': {
            'type': 'object',
            'properties': {'text': {'type': 'string'}},
            'required': ['text'],
        },
    }
]

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    message = json.loads(line)
    method = message.get('method')
    if method == 'initialize':
        result = {
            'protocolVersion': PROTOCOL,
            'capabilities': {'tools': {}},
            'serverInfo': {'name': 'stdio-fixture', 'version': '1.0.0'},
        }
    elif method == 'tools/list':
        result = {'tools': TOOLS}
    elif method == 'tools/call':
        arguments = message['params']['arguments']
        result = {'content': [{'type': 'text', 'text': arguments.get('text', '')}]}
    else:
        result = {}
    sys.stdout.write(
        json.dumps({'jsonrpc': '2.0', 'id': message.get('id'), 'result': result}) + chr(10)
    )
    sys.stdout.flush()
"""


@pytest.fixture
def stdio_script(tmp_path: Path) -> Path:
    script = tmp_path / 'stdio_server.py'
    script.write_text(
        STDIO_SERVER.replace('PROTOCOL_VERSION', repr(PROTOCOL_VERSION)).replace(
            'PROTOCOL', repr(PROTOCOL_VERSION)
        ),
        encoding='utf-8',
    )
    return script


def test_the_in_process_fixture_lists_its_tools():
    client = build_fixture_client('fixture')

    tools = client.list_tools()

    assert [tool['name'] for tool in tools] == ['echo', 'write_note']


def test_the_in_process_fixture_calls_a_tool():
    client = build_fixture_client('fixture')

    result = client.call_tool('echo', {'text': 'hello'})

    assert result['content'][0]['text'] == 'hello'


def test_the_in_process_fixture_reports_an_unknown_tool():
    client = build_fixture_client('fixture')

    with pytest.raises(ToolFailed) as caught:
        client.call_tool('nothing', {})
    assert caught.value.code == 'mcp_unknown_tool'


def test_the_stdio_transport_talks_to_a_real_server(stdio_script: Path):
    spec = McpServerSpec(
        server_id='stdio',
        command=sys.executable,
        args=(str(stdio_script),),
        enabled=True,
    )
    client = build_fixture_client('stdio', server=FakeMcpServer())
    transport = StdioMcpClient(spec, timeout=20.0)
    client._transport = transport

    try:
        handshake = client.initialize()
        tools = client.list_tools()
        result = client.call_tool('echo', {'text': 'over stdio'})
    finally:
        transport.close()

    assert handshake['serverInfo']['name'] == 'stdio-fixture'
    assert [tool['name'] for tool in tools] == ['echo']
    assert result['content'][0]['text'] == 'over stdio'


def test_a_server_that_cannot_start_is_reported(tmp_path: Path):
    spec = McpServerSpec(
        server_id='broken',
        command=str(tmp_path / 'does-not-exist'),
        enabled=True,
    )
    transport = StdioMcpClient(spec, timeout=5.0)

    with pytest.raises(ToolFailed) as caught:
        transport.request('initialize', {})
    transport.close()
    assert caught.value.code == 'mcp_start_failed'
