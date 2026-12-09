"""The owner's MCP server list: the file, the allow-list rules and the typed arguments."""

from __future__ import annotations

import stat
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from jarvis.core.errors import Refused, ValidationFailed
from jarvis.mcp.call import build_args_model
from jarvis.mcp.owner import SERVER_LIST_FILE, McpOwnerService, McpServerStore
from jarvis.tasks.models import RiskLevel

COMMAND = sys.executable


@pytest.fixture
def store(tmp_path: Path) -> McpServerStore:
    return McpServerStore(tmp_path / 'owner' / SERVER_LIST_FILE)


def test_a_server_is_stored_disabled_and_keeps_its_switch(store: McpServerStore):
    service = McpOwnerService(store)

    added = service.add('demo', COMMAND, ['--flag'], risk=RiskLevel.R0)

    assert added.enabled is False
    assert service.spec('demo').enabled is False

    enabled = service.enable('demo')
    assert enabled.enabled is True
    assert service.spec('demo').enabled is True


def test_the_store_keeps_the_switch_across_a_reload(store: McpServerStore):
    service = McpOwnerService(store)
    service.add('demo', COMMAND)
    service.enable('demo')

    # A second store over the same file is what a restart looks like.
    reloaded = McpOwnerService(McpServerStore(store.path))

    assert reloaded.spec('demo').enabled is True
    assert reloaded.registry().spec('demo').enabled is True


def test_the_store_file_is_owner_private(store: McpServerStore):
    McpOwnerService(store).add('demo', COMMAND)

    mode = stat.S_IMODE(store.path.stat().st_mode)
    if sys.platform == 'win32':
        # Windows does not honour POSIX mode bits: the protection there is the access
        # control list the file inherits from the owner's private data directory, and
        # the store never widens it. What must hold on every platform is that the
        # owner can still rewrite the file, so a server can be removed.
        assert mode & stat.S_IWUSR, f'the owner cannot rewrite the server list: {oct(mode)}'
        return
    assert mode == 0o600, f'the server list file is {oct(mode)}, not owner-only'


def test_a_damaged_file_reads_as_an_empty_list(store: McpServerStore):
    store.path.parent.mkdir(parents=True, exist_ok=True)
    store.path.write_text('not json at all', encoding='utf-8')

    service = McpOwnerService(store)

    assert service.servers() == []
    assert service.known('demo') is False


def test_a_command_must_be_an_absolute_path_to_an_executable_file(store: McpServerStore):
    service = McpOwnerService(store)
    directory = store.path.parent
    directory.mkdir(parents=True, exist_ok=True)

    with pytest.raises(ValidationFailed) as caught:
        service.add('demo', 'python3')
    assert caught.value.code == 'mcp_command_not_absolute'

    with pytest.raises(ValidationFailed) as caught:
        service.add('demo', str(directory))
    assert caught.value.code == 'mcp_command_not_a_file'

    with pytest.raises(ValidationFailed) as caught:
        service.add('demo', str(directory / 'missing'))
    assert caught.value.code == 'mcp_command_not_found'


def test_a_server_id_may_not_be_added_twice(store: McpServerStore):
    service = McpOwnerService(store)
    service.add('demo', COMMAND)

    with pytest.raises(Refused) as caught:
        service.add('demo', COMMAND)
    assert caught.value.code == 'mcp_server_already_allowed'


def test_enabling_an_unknown_server_is_refused(store: McpServerStore):
    service = McpOwnerService(store)

    with pytest.raises(Refused) as caught:
        service.enable('nowhere')
    assert caught.value.code == 'mcp_server_not_allowlisted'


def test_a_removed_server_is_gone(store: McpServerStore):
    service = McpOwnerService(store)
    service.add('demo', COMMAND)

    service.remove('demo')

    assert service.known('demo') is False
    with pytest.raises(Refused) as caught:
        service.enable('demo')
    assert caught.value.code == 'mcp_server_not_allowlisted'


def test_a_credential_shaped_server_argument_is_refused(store: McpServerStore):
    service = McpOwnerService(store)

    with pytest.raises(ValidationFailed) as caught:
        service.add('demo', COMMAND, ['--api_key=sk-not-a-real-token'])
    assert caught.value.code == 'mcp_credential_argument_refused'


def test_the_argument_model_types_the_declared_arguments_and_keeps_the_rest():
    schema = {
        'type': 'object',
        'properties': {'text': {'type': 'string'}, 'count': {'type': 'integer'}},
        'required': ['text'],
    }

    model = build_args_model(schema)
    parsed = model.model_validate({'text': 'hello', 'count': 2, 'extra': 'kept'})

    assert parsed.model_dump(exclude_unset=True) == {'text': 'hello', 'count': 2, 'extra': 'kept'}


def test_the_argument_model_refuses_a_wrong_type():
    schema = {'type': 'object', 'properties': {'count': {'type': 'integer'}}}
    model = build_args_model(schema)

    with pytest.raises(ValidationError):
        model.model_validate({'count': 'not a number'})
