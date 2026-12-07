"""The owner's list of MCP servers: what may run, and what is switched on.

The list is the owner's own file, beside the credential file in the data root. It is
replaced atomically with owner-only permissions, exactly like the credential file, and
it holds no secret: an entry is a command, a fixed argument vector and a switch. A
credential never belongs here, so an argument that looks like a credential is refused
before it can reach a command line or the owner's file.

Every entry starts disabled. The owner switches a server on with an explicit command
and only then may the host start it. The file is the only source of truth: it is read
again on every start, so a server stays allow-listed and enabled across restarts.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..core.errors import Refused, ValidationFailed
from ..core.json_file import read_json_object, write_json_object
from ..core.paths import SAFE_NAME
from ..tasks.models import RiskLevel
from .models import McpServerSpec, McpToolPolicy
from .registry import McpRegistry
from .validate import is_credential_argument

#: The owner's server list, beside the credential file in the data root.
SERVER_LIST_FILE = 'mcp_servers.json'

#: The longest argument vector the host accepts for one server.
MAX_SERVER_ARGS = 32

#: The longest single server argument.
MAX_ARG_LENGTH = 512

#: The risk levels an owner may declare for a server.
ALLOWED_RISKS = tuple(level.value for level in RiskLevel)


def _is_executable(path: Path) -> bool:
    """True when the file can be run as a program on this platform.

    On POSIX that is the execute bit. On Windows the mode is not a protection, so an
    executable is a program extension or a file that starts with a shebang.
    """
    if os.name == 'nt':
        if path.suffix.lower() in {'.exe', '.com', '.bat', '.cmd'}:
            return True
        try:
            with path.open('rb') as handle:
                return handle.read(2) == b'#!'
        except OSError:
            return False
    return os.access(path, os.X_OK)


def _entry_from_spec(spec: McpServerSpec) -> dict[str, Any]:
    """The stored form of one server. It carries no credential and no environment value."""
    return {
        'server_id': spec.server_id,
        'command': spec.command,
        'args': list(spec.args),
        'version': spec.version,
        'description': spec.description,
        'scopes': list(spec.scopes),
        'enabled': bool(spec.enabled),
        'network': bool(spec.network),
        'default_risk': spec.default_risk.value,
        'default_effects': list(spec.default_effects),
        'env_names': list(spec.env_names),
        'tool_policies': {
            name: {'risk': policy.risk.value, 'effects': list(policy.effects)}
            for name, policy in spec.tool_policies
        },
    }


def _spec_from_entry(server_id: str, entry: Mapping[str, Any]) -> McpServerSpec | None:
    """The stored form back into a specification, or None when the entry is unusable.

    A file that was hand-edited or truncated must not stop the owner from using the
    application, so an entry that cannot be read is skipped rather than trusted.
    """
    command = entry.get('command')
    if not isinstance(command, str) or not command.strip():
        return None
    args = entry.get('args', [])
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        return None
    risk_value = entry.get('default_risk', RiskLevel.R1.value)
    try:
        default_risk = RiskLevel(str(risk_value))
    except ValueError:
        return None
    policies: list[tuple[str, McpToolPolicy]] = []
    raw_policies = entry.get('tool_policies', {})
    if isinstance(raw_policies, Mapping):
        for name, policy in raw_policies.items():
            if not isinstance(name, str) or not isinstance(policy, Mapping):
                continue
            try:
                policy_risk = RiskLevel(str(policy.get('risk', RiskLevel.R1.value)))
            except ValueError:
                continue
            effects = policy.get('effects', [])
            policies.append(
                (
                    name,
                    McpToolPolicy(
                        risk=policy_risk,
                        effects=tuple(str(effect) for effect in effects) if isinstance(effects, list) else (),
                    ),
                )
            )
    return McpServerSpec(
        server_id=server_id,
        command=command,
        args=tuple(args),
        version=str(entry.get('version', '1')),
        description=str(entry.get('description', '')),
        scopes=tuple(str(scope) for scope in entry.get('scopes', []) or []),
        enabled=bool(entry.get('enabled', False)),
        network=bool(entry.get('network', False)),
        default_risk=default_risk,
        default_effects=tuple(str(effect) for effect in entry.get('default_effects', []) or []),
        env_names=tuple(str(name) for name in entry.get('env_names', []) or []),
        tool_policies=tuple(policies),
    )


class McpServerStore:
    """The owner's allow-list, persisted as one owner-private JSON file."""

    def __init__(self, path: Path | str):
        self.path = Path(path)

    # ------------------------------------------------------------------ storage
    def entries(self) -> dict[str, dict[str, Any]]:
        """The stored entries. A damaged file reads as an empty list."""
        payload = read_json_object(self.path)
        servers = payload.get('servers')
        if not isinstance(servers, Mapping):
            return {}
        return {
            str(server_id): dict(entry)
            for server_id, entry in servers.items()
            if isinstance(server_id, str) and isinstance(entry, Mapping)
        }

    def _write(self, entries: Mapping[str, dict[str, Any]]) -> None:
        write_json_object(self.path, {'version': 1, 'servers': dict(entries)})

    # -------------------------------------------------------------------- reads
    def specs(self) -> list[McpServerSpec]:
        """Every stored server, sorted by identifier."""
        found = []
        for server_id, entry in self.entries().items():
            spec = _spec_from_entry(server_id, entry)
            if spec is not None:
                found.append(spec)
        return sorted(found, key=lambda spec: spec.server_id)

    def spec(self, server_id: str) -> McpServerSpec | None:
        """One stored server, or None when it is not allow-listed."""
        entry = self.entries().get(server_id)
        if entry is None:
            return None
        return _spec_from_entry(server_id, entry)

    # ------------------------------------------------------------------- writes
    def save(self, spec: McpServerSpec) -> McpServerSpec:
        """Store one server and return what was stored."""
        entries = self.entries()
        entries[spec.server_id] = _entry_from_spec(spec)
        self._write(entries)
        return spec

    def remove(self, server_id: str) -> bool:
        """Forget one server. Returns whether it was there."""
        entries = self.entries()
        if server_id not in entries:
            return False
        del entries[server_id]
        self._write(entries)
        return True


class McpOwnerService:
    """What the owner may do with the MCP allow-list.

    This is the owner-facing surface: add a server, switch it on and off, take it off
    the list. Nothing here starts a server and nothing here decides a call; those are
    the host's job and they are governed by the policy path.
    """

    def __init__(self, store: McpServerStore, *, owner_id: str = 'local-owner'):
        self.store = store
        self.owner_id = owner_id

    # -------------------------------------------------------------------- reads
    def servers(self) -> list[McpServerSpec]:
        """Every allow-listed server, sorted by identifier."""
        return self.store.specs()

    def spec(self, server_id: str) -> McpServerSpec:
        """One allow-listed server."""
        found = self.store.spec(server_id)
        if found is None:
            raise Refused(
                f'MCP server is not allow-listed: {server_id!r}', code='mcp_server_not_allowlisted'
            )
        return found

    def known(self, server_id: object) -> bool:
        """True when the server is on the allow-list."""
        return isinstance(server_id, str) and self.store.spec(server_id) is not None

    def registry(self) -> McpRegistry:
        """The registry rebuilt from the owner's file.

        The file is the only source of truth, so a server that the owner allowed and
        enabled is still allowed and enabled after a restart. A server always starts
        disabled in the registry; only the stored switch turns it on.
        """
        registry = McpRegistry()
        for spec in self.servers():
            registry.allow(spec)
            if spec.enabled:
                registry.enable(spec.server_id, owner_id=self.owner_id)
        return registry

    def describe(self) -> list[dict[str, Any]]:
        """The masked view of every server. There is no field that could carry a secret."""
        return [
            {
                'server_id': spec.server_id,
                'command': spec.command,
                'args': list(spec.args),
                'allowed': True,
                'enabled': bool(spec.enabled),
                'risk': spec.default_risk.value,
                'network': bool(spec.network),
                'description': spec.description,
            }
            for spec in self.servers()
        ]

    # ------------------------------------------------------------------- writes
    def add(
        self,
        server_id: str,
        command: str,
        args: Iterable[str] = (),
        *,
        risk: RiskLevel = RiskLevel.R1,
        description: str = '',
    ) -> McpServerSpec:
        """Allow a server. It is stored disabled and can never run before it is enabled."""
        if not isinstance(server_id, str) or not SAFE_NAME.fullmatch(server_id):
            raise ValidationFailed(
                'A server id must be 1-64 characters of A-Z a-z 0-9 . _ - and start alphanumeric',
                code='mcp_server_id_invalid',
            )
        if self.known(server_id):
            raise Refused(
                f'MCP server is already allow-listed: {server_id}', code='mcp_server_already_allowed'
            )
        resolved = self._check_command(command)
        checked_args = self._check_args(args)
        spec = McpServerSpec(
            server_id=server_id,
            command=resolved,
            args=checked_args,
            version='1',
            description=str(description or '')[:280],
            scopes=(),
            enabled=False,
            network=False,
            default_risk=risk,
            default_effects=(),
            env_names=(),
            tool_policies=(),
        )
        return self.store.save(spec)

    def enable(self, server_id: str) -> McpServerSpec:
        """The owner's switch. A server that was never allowed cannot be enabled."""
        spec = self.spec(server_id)
        enabled = replace(spec, enabled=True)
        return self.store.save(enabled)

    def disable(self, server_id: str) -> McpServerSpec:
        """The owner's switch, the other way."""
        spec = self.spec(server_id)
        disabled = replace(spec, enabled=False)
        return self.store.save(disabled)

    def remove(self, server_id: str) -> McpServerSpec:
        """Take a server off the allow-list. It can never run again."""
        spec = self.spec(server_id)
        self.store.remove(server_id)
        return spec

    # --------------------------------------------------------------- validation
    @staticmethod
    def _check_command(command: str) -> str:
        """The command must be an absolute path to an executable file.

        A relative path is refused because it would mean different programs on
        different machines, and a directory is refused because it is not a program.
        """
        if not isinstance(command, str) or not command.strip():
            raise ValidationFailed('A server command is required', code='mcp_command_missing')
        raw = command.strip()
        candidate = Path(raw)
        if not candidate.is_absolute():
            raise ValidationFailed(
                'A server command must be an absolute path to a file',
                code='mcp_command_not_absolute',
            )
        if not candidate.exists():
            raise ValidationFailed(f'No such file: {raw}', code='mcp_command_not_found')
        resolved = candidate.resolve()
        if not resolved.is_file():
            raise ValidationFailed(f'Not a file: {raw}', code='mcp_command_not_a_file')
        if not _is_executable(resolved):
            raise ValidationFailed(
                f'The command is not an executable file: {raw}', code='mcp_command_not_executable'
            )
        return str(resolved)

    @staticmethod
    def _check_args(args: Iterable[str]) -> tuple[str, ...]:
        """The argument vector is fixed and free of anything that looks like a secret."""
        if args is None:
            return ()
        if isinstance(args, str) or not isinstance(args, Iterable):
            raise ValidationFailed('Server arguments must be a list', code='mcp_server_arg_invalid')
        checked: list[str] = []
        for arg in args:
            if not isinstance(arg, str) or not arg.strip():
                raise ValidationFailed(
                    'A server argument must be a non-empty string', code='mcp_server_arg_invalid'
                )
            if len(arg) > MAX_ARG_LENGTH or any(ord(char) < 32 for char in arg):
                raise ValidationFailed(
                    'A server argument is too long or holds a control character',
                    code='mcp_server_arg_invalid',
                )
            name = arg.split('=', 1)[0].lstrip('-')
            if name and is_credential_argument(name):
                raise ValidationFailed(
                    f'Refused: a credential may not be passed to a server ({name})',
                    code='mcp_credential_argument_refused',
                )
            checked.append(arg)
        if len(checked) > MAX_SERVER_ARGS:
            raise ValidationFailed(
                f'A server may take at most {MAX_SERVER_ARGS} arguments', code='mcp_server_arg_invalid'
            )
        return tuple(checked)


__all__ = [
    'ALLOWED_RISKS',
    'MAX_ARG_LENGTH',
    'MAX_SERVER_ARGS',
    'McpOwnerService',
    'McpServerStore',
    'SERVER_LIST_FILE',
]
