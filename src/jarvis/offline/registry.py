"""The offline capability registry.

Every command JARVIS knows about is listed with an honest offline status:

* supported - it works with no connectivity at all;
* degraded - it works, but with reduced capability and a stated limitation;
* unavailable - it cannot work offline, and the task says so instead of
  returning stale or invented data.

The registry is static data: it never probes the network and never claims that a
capability works when it has not been exercised.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

from ..core.errors import NotFound


class OfflineStatus(StrEnum):
    """The offline status of one command."""

    SUPPORTED = 'supported'
    DEGRADED = 'degraded'
    UNAVAILABLE = 'unavailable'


class OfflineCommand(BaseModel):
    """One command and what it does when the machine is offline."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    command_id: str
    title: str
    status: OfflineStatus
    requires_network: bool
    detail: str
    #: What the owner gets instead, when the command cannot run as designed.
    degraded_behaviour: str = ''
    #: What the owner can do to restore the full capability.
    recovery: str = ''


_COMMANDS: tuple[OfflineCommand, ...] = (
    OfflineCommand(
        command_id='system.stats',
        title='Read the local machine statistics',
        status=OfflineStatus.SUPPORTED,
        requires_network=False,
        detail='every measurement is taken from the local machine',
    ),
    OfflineCommand(
        command_id='system.report',
        title='Write a system report into the approved workspace',
        status=OfflineStatus.SUPPORTED,
        requires_network=False,
        detail='the report is produced from local measurements and written locally',
    ),
    OfflineCommand(
        command_id='workspace.create_file',
        title='Create a text file in the approved workspace',
        status=OfflineStatus.SUPPORTED,
        requires_network=False,
        detail='the file is written into the owner-approved workspace',
    ),
    OfflineCommand(
        command_id='task.list',
        title='List the known tasks',
        status=OfflineStatus.SUPPORTED,
        requires_network=False,
        detail='tasks are read from the local SQLite database',
    ),
    OfflineCommand(
        command_id='task.status',
        title='Read the status of one task',
        status=OfflineStatus.SUPPORTED,
        requires_network=False,
        detail='task state is read from the local SQLite database',
    ),
    OfflineCommand(
        command_id='audit.list',
        title='Read the audit log',
        status=OfflineStatus.SUPPORTED,
        requires_network=False,
        detail='the audit chain is stored locally and is verified on read',
    ),
    OfflineCommand(
        command_id='local.inference',
        title='Run a local model',
        status=OfflineStatus.DEGRADED,
        requires_network=False,
        detail=(
            'local inference works only when the optional local model runtime is '
            'explicitly enabled and an approved model is already present'
        ),
        degraded_behaviour='the request is refused with the reason the runtime or the model is missing',
        recovery='the owner enables the optional local runtime and approves a model',
    ),
    OfflineCommand(
        command_id='voice.realtime',
        title='Live voice conversation',
        status=OfflineStatus.UNAVAILABLE,
        requires_network=True,
        detail='live voice needs a connected provider; no live provider is configured',
        degraded_behaviour='the task is reported as blocked instead of pretending to listen',
        recovery='the owner configures and authorises a live provider',
    ),
    OfflineCommand(
        command_id='web.search',
        title='Search the web',
        status=OfflineStatus.UNAVAILABLE,
        requires_network=True,
        detail='web search needs the internet, and JARVIS performs no network requests',
        degraded_behaviour='the task is reported as blocked; no invented search result is returned',
        recovery='the owner enables a reviewed network provider',
    ),
    OfflineCommand(
        command_id='live.news',
        title='Fetch live news',
        status=OfflineStatus.UNAVAILABLE,
        requires_network=True,
        detail='live news needs the internet, and JARVIS performs no network requests',
        degraded_behaviour='the task is reported as blocked; no cached news is presented as live',
        recovery='the owner enables a reviewed network provider',
    ),
    OfflineCommand(
        command_id='email.send',
        title='Send an email',
        status=OfflineStatus.UNAVAILABLE,
        requires_network=True,
        detail='sending mail needs an authorised mail integration that does not exist here',
        degraded_behaviour='a draft may be prepared locally; nothing is ever sent',
        recovery='the owner authorises a scoped mail integration',
    ),
    OfflineCommand(
        command_id='calendar.sync',
        title='Sync a calendar',
        status=OfflineStatus.UNAVAILABLE,
        requires_network=True,
        detail='calendar sync needs an authorised integration that does not exist here',
        degraded_behaviour='no calendar is modified and no event is invented',
        recovery='the owner authorises a scoped calendar integration',
    ),
    OfflineCommand(
        command_id='model.download',
        title='Download a local model',
        status=OfflineStatus.UNAVAILABLE,
        requires_network=True,
        detail=(
            'JARVIS never downloads a model automatically, and the local runtime '
            'never downloads a model that has not been approved by the owner'
        ),
        degraded_behaviour='the download is refused; only an already approved model may be used',
        recovery='the owner approves a specific model by name',
    ),
    OfflineCommand(
        command_id='market.live',
        title='Place a live market order',
        status=OfflineStatus.UNAVAILABLE,
        requires_network=True,
        detail=(
            'no live broker path exists in JARVIS. Only the paper-trading '
            'simulation is implemented, and it never places a real order'
        ),
        degraded_behaviour='the request is refused; no order reaches any broker',
        recovery='none. Real-money trading is out of scope by design',
    ),
)

_BY_ID = {command.command_id: command for command in _COMMANDS}


def offline_command(command_id: str) -> OfflineCommand:
    """One command offline record.

    Raises NotFound when the command is not registered.
    """
    try:
        return _BY_ID[command_id]
    except KeyError:
        raise NotFound(f'Unknown offline command: {command_id!r}') from None


def offline_commands() -> tuple[OfflineCommand, ...]:
    """Every registered command."""
    return _COMMANDS


def supported_offline_commands() -> tuple[str, ...]:
    """The ids of the commands that work with no connectivity at all."""
    return tuple(command.command_id for command in _COMMANDS if command.status is OfflineStatus.SUPPORTED)


def describe_offline(*, local_models_available: bool = False) -> dict[str, Any]:
    """The offline report for the HUD and the API.

    The local_models_available flag reflects the real state of the optional local
    runtime. When it is false the local inference command stays degraded, because
    a capability that was never exercised is never reported as working.
    """
    entries: list[dict[str, Any]] = []
    for command in _COMMANDS:
        item = command.model_dump(mode='json')
        if command.command_id == 'local.inference' and local_models_available:
            item['status'] = OfflineStatus.SUPPORTED.value
            item['detail'] = 'the optional local runtime answered and an approved model is present'
        entries.append(item)

    counts = {status.value: 0 for status in OfflineStatus}
    for command in _COMMANDS:
        counts[command.status.value] += 1
    if local_models_available:
        counts[OfflineStatus.DEGRADED.value] -= 1
        counts[OfflineStatus.SUPPORTED.value] += 1

    return {
        'phase': 6,
        'offline': True,
        'network_requests': False,
        'counts': counts,
        'commands': entries,
        'supported': list(supported_offline_commands()),
        'notes': [
            'Local commands keep working without connectivity.',
            'Commands that need the internet are reported as blocked, never faked.',
            'No model is ever downloaded automatically.',
        ],
    }


__all__ = [
    'OfflineCommand',
    'OfflineStatus',
    'describe_offline',
    'offline_command',
    'offline_commands',
    'supported_offline_commands',
]
