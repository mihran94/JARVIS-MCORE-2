"""Conservative eligibility for models advertised by a loopback Ollama daemon.

A loopback connection does not establish where the daemon performs inference.
The running daemon's cloud-disabled state is a separate deployment check.
"""

from __future__ import annotations

from typing import Any

from .errors import Refused


def cloud_model_name(name: str) -> bool:
    """Recognize documented cloud tags in addition to checking server metadata."""
    tag = name.rsplit('/', 1)[-1].partition(':')[2].casefold()
    return tag == 'cloud' or tag.endswith('-cloud')


def model_inventory(payload: object) -> dict[str, dict[str, Any] | None]:
    """Map exact index names to eligible rows, or None for ineligible entries.

    Refuse malformed inventories and do not assume conflicting names, duplicate
    records or unexpected upstream metadata describe a local model. Older local
    runtimes can omit the two optional upstream fields.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get('models'), list):
        raise Refused('invalid local model inventory')
    result: dict[str, dict[str, Any] | None] = {}
    for row in payload['models']:
        if not isinstance(row, dict):
            raise Refused('invalid local model entry')
        names = {row[key] for key in ('name', 'model')
                 if isinstance(row.get(key), str) and row[key].strip()}
        if not names or any(
            key in row and (not isinstance(row[key], str) or not row[key].strip())
            for key in ('name', 'model')
        ):
            raise Refused('invalid local model name')
        for name in names:
            local_candidate = (
                name not in result and len(names) == 1 and not cloud_model_name(name)
                and all(field not in row or row[field] == '' for field in ('remote_model', 'remote_host'))
            )
            result[name] = row if local_candidate else None
    return result
