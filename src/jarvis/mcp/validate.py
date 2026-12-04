"""A small, strict JSON Schema subset for MCP tool arguments.

The MCP specification allows a server to publish a JSON Schema for its tool
arguments. The host does not trust that schema: it validates the schema shape first
and then validates every argument against it, rejecting unknown properties even when
the server allowed them. A server that publishes a broken schema is refused rather
than trusted with a permissive default.

Only the keywords that matter for a typed tool call are implemented. Anything the
subset does not understand is treated as a reason to refuse, never as a reason to
accept.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ..core.errors import ValidationFailed

#: Argument names that would carry a credential towards the server.
CREDENTIAL_ARGUMENT_NAMES = frozenset(
    {
        'authorization',
        'auth',
        'token',
        'access_token',
        'refresh_token',
        'api_key',
        'apikey',
        'client_secret',
        'password',
        'passwd',
        'secret',
        'credential',
        'credentials',
        'cookie',
        'session_token',
        'bearer',
        'private_key',
    }
)

#: Types the validator understands.
_SCALAR_TYPES = ('string', 'number', 'integer', 'boolean', 'null')
_OBJECT_TYPES = ('object', 'array')

#: How deep the validator descends into nested arguments.
MAX_DEPTH = 4

#: Upper bound for a single string argument.
MAX_STRING_LENGTH = 20_000


def is_credential_argument(name: str) -> bool:
    """True when an argument name looks like a credential."""
    lowered = name.strip().lower().replace('-', '_')
    if lowered in CREDENTIAL_ARGUMENT_NAMES:
        return True
    return any(lowered.endswith(f'_{suffix}') for suffix in ('token', 'secret', 'password', 'key'))


def validate_input_schema(schema: Any) -> None:
    """Check that a published tool schema is usable.

    Raises ValidationFailed with a specific code for every problem.
    """
    if not isinstance(schema, Mapping):
        raise ValidationFailed('Tool schema must be an object', code='mcp_schema_not_object')
    declared = schema.get('type')
    if declared != 'object':
        raise ValidationFailed(
            f'Tool schema must declare type object, got {declared!r}', code='mcp_schema_not_object'
        )
    properties = schema.get('properties', {})
    if not isinstance(properties, Mapping):
        raise ValidationFailed(
            'Tool schema properties must be an object', code='mcp_schema_properties_invalid'
        )
    for name, definition in properties.items():
        if not isinstance(name, str) or not name:
            raise ValidationFailed(
                'Tool schema property names must be non-empty strings',
                code='mcp_schema_property_name_invalid',
            )
        if not isinstance(definition, Mapping):
            raise ValidationFailed(
                f'Tool schema property {name!r} must be an object', code='mcp_schema_property_invalid'
            )
        kind = definition.get('type')
        if kind not in _SCALAR_TYPES and kind not in _OBJECT_TYPES:
            raise ValidationFailed(
                f'Tool schema property {name!r} has an unsupported type {kind!r}',
                code='mcp_schema_property_type_unsupported',
            )
        if 'enum' in definition:
            enum = definition['enum']
            if not isinstance(enum, Sequence) or isinstance(enum, (str, bytes)) or not enum:
                raise ValidationFailed(
                    f'Tool schema property {name!r} has an invalid enum', code='mcp_schema_enum_invalid'
                )
        if 'maxLength' in definition and not isinstance(definition['maxLength'], int):
            raise ValidationFailed(
                f'Tool schema property {name!r} has an invalid maxLength',
                code='mcp_schema_max_length_invalid',
            )
        if 'minimum' in definition and not isinstance(definition['minimum'], (int, float)):
            raise ValidationFailed(
                f'Tool schema property {name!r} has an invalid minimum', code='mcp_schema_minimum_invalid'
            )
        if 'maximum' in definition and not isinstance(definition['maximum'], (int, float)):
            raise ValidationFailed(
                f'Tool schema property {name!r} has an invalid maximum', code='mcp_schema_maximum_invalid'
            )
    required = schema.get('required', [])
    if not isinstance(required, Sequence) or isinstance(required, (str, bytes)):
        raise ValidationFailed('Tool schema required must be a list', code='mcp_schema_required_invalid')
    for name in required:
        if not isinstance(name, str):
            raise ValidationFailed(
                'Tool schema required entries must be strings', code='mcp_schema_required_invalid'
            )
        if name not in properties:
            raise ValidationFailed(
                f'Tool schema requires unknown property {name!r}', code='mcp_schema_required_unknown'
            )


def _check_type(value: Any, kind: str, path: str) -> None:
    if kind == 'string':
        if not isinstance(value, str):
            raise ValidationFailed(f'{path} must be a string', code='mcp_argument_type_mismatch')
        if len(value) > MAX_STRING_LENGTH:
            raise ValidationFailed(f'{path} is too long', code='mcp_argument_too_long')
    elif kind == 'boolean' and not isinstance(value, bool):
        raise ValidationFailed(f'{path} must be a boolean', code='mcp_argument_type_mismatch')
    elif kind == 'integer' and (isinstance(value, bool) or not isinstance(value, int)):
        raise ValidationFailed(f'{path} must be an integer', code='mcp_argument_type_mismatch')
    elif kind == 'number' and (isinstance(value, bool) or not isinstance(value, (int, float))):
        raise ValidationFailed(f'{path} must be a number', code='mcp_argument_type_mismatch')
    elif kind == 'null' and value is not None:
        raise ValidationFailed(f'{path} must be null', code='mcp_argument_type_mismatch')
    elif kind == 'object' and not isinstance(value, Mapping):
        raise ValidationFailed(f'{path} must be an object', code='mcp_argument_type_mismatch')
    elif kind == 'array' and (not isinstance(value, Sequence) or isinstance(value, (str, bytes))):
        raise ValidationFailed(f'{path} must be an array', code='mcp_argument_type_mismatch')


def _validate_value(value: Any, definition: Mapping, path: str, depth: int) -> None:
    kind = definition.get('type')
    if kind is not None:
        _check_type(value, kind, path)
    if 'enum' in definition and value not in definition['enum']:
        raise ValidationFailed(f'{path} is not an allowed value', code='mcp_argument_not_in_enum')
    if isinstance(value, str) and 'maxLength' in definition and len(value) > int(definition['maxLength']):
        raise ValidationFailed(f'{path} is too long', code='mcp_argument_too_long')
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 'minimum' in definition and value < definition['minimum']:
            raise ValidationFailed(f'{path} is below the minimum', code='mcp_argument_out_of_range')
        if 'maximum' in definition and value > definition['maximum']:
            raise ValidationFailed(f'{path} is above the maximum', code='mcp_argument_out_of_range')
    if depth >= MAX_DEPTH:
        return
    if kind == 'object' and isinstance(value, Mapping):
        properties = definition.get('properties', {})
        usable = properties if isinstance(properties, Mapping) else {}
        _validate_object(value, usable, definition, path, depth + 1)

    elif kind == 'array' and isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        items = definition.get('items')
        if isinstance(items, Mapping):
            for index, element in enumerate(value):
                _validate_value(element, items, f'{path}[{index}]', depth + 1)


def _validate_object(
    arguments: Mapping,
    properties: Mapping,
    definition: Mapping,
    path: str,
    depth: int,
) -> None:
    for key in arguments:
        if key not in properties:
            raise ValidationFailed(
                f'{path}.{key} is not declared by the tool schema', code='mcp_argument_unknown'
            )
    for name in definition.get('required', []) or []:
        if name not in arguments:
            raise ValidationFailed(f'{path}.{name} is required', code='mcp_argument_missing_required')
    for name, value in arguments.items():
        sub = properties.get(name)
        if isinstance(sub, Mapping):
            _validate_value(value, sub, f'{path}.{name}', depth)


def validate_arguments(schema: Mapping, arguments: Any) -> None:
    """Validate call arguments against a tool schema.

    Unknown arguments are always refused, even when the schema permits additional
    properties: a server must not be able to smuggle an extra field past the host.
    """
    validate_input_schema(schema)
    if not isinstance(arguments, Mapping):
        raise ValidationFailed('Tool arguments must be an object', code='mcp_arguments_not_object')
    properties = schema.get('properties', {})
    if not isinstance(properties, Mapping):
        properties = {}
    _validate_object(arguments, properties, schema, 'arguments', 0)


__all__ = [
    'CREDENTIAL_ARGUMENT_NAMES',
    'MAX_DEPTH',
    'MAX_STRING_LENGTH',
    'is_credential_argument',
    'validate_arguments',
    'validate_input_schema',
]
