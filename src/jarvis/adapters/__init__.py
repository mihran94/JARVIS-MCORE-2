"""One versioned contract for every adapter.

The contract itself lives in jarvis.adapters.contract, the registry in
jarvis.adapters.registry and the mapping from the live families in
jarvis.adapters.describe.
"""

from __future__ import annotations

from .contract import (
    CONTRACT_VERSION,
    SUPPORTED_CONTRACT_VERSIONS,
    AdapterCapabilities,
    AdapterDescriptor,
    AdapterError,
    AdapterErrorCode,
    AdapterFamily,
    AdapterHealth,
    AdapterIdentity,
    AdapterUsage,
    check_contract_version,
)
from .describe import build_adapter_registry
from .registry import AdapterRegistry

__all__ = [
    'CONTRACT_VERSION',
    'SUPPORTED_CONTRACT_VERSIONS',
    'AdapterCapabilities',
    'AdapterDescriptor',
    'AdapterError',
    'AdapterErrorCode',
    'AdapterFamily',
    'AdapterHealth',
    'AdapterIdentity',
    'AdapterRegistry',
    'AdapterUsage',
    'build_adapter_registry',
    'check_contract_version',
]
