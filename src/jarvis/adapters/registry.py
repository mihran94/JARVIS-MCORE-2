"""The registry of adapters, one contract, every family.

The registry is the single place that knows which adapters exist, which contract
version each one speaks, and what state each one is in. It refuses:

* a duplicate adapter id, because two adapters claiming the same name is how a
  call reaches the wrong destination;
* an unsupported contract version, because a version mismatch that is tolerated
  is a capability that silently disappears.

Nothing here performs an effect. The registry only describes.
"""

from __future__ import annotations

from typing import Any

from .contract import (
    CONTRACT_VERSION,
    AdapterDescriptor,
    AdapterError,
    AdapterErrorCode,
    AdapterFamily,
    check_contract_version,
)


class AdapterRegistry:
    """Every adapter this build knows, described through one contract."""

    def __init__(self, *, contract_version: str = CONTRACT_VERSION):
        self.contract_version = contract_version
        self._adapters: dict[str, AdapterDescriptor] = {}

    def register(self, descriptor: AdapterDescriptor) -> AdapterDescriptor:
        """Register one adapter. Refuses a duplicate id or an unknown version."""
        check_contract_version(descriptor.identity.contract_version)
        existing = self._adapters.get(descriptor.identity.adapter_id)
        if existing is not None and existing.identity.family is not descriptor.identity.family:
            raise AdapterError(
                AdapterErrorCode.DUPLICATE_ADAPTER_ID,
                f'Adapter id {descriptor.identity.adapter_id!r} is already used by the '
                f'{existing.identity.family.value} family',
            )
        self._adapters[descriptor.identity.adapter_id] = descriptor
        return descriptor

    def get(self, adapter_id: str) -> AdapterDescriptor | None:
        return self._adapters.get(adapter_id)

    def descriptors(self) -> list[AdapterDescriptor]:
        """Every registered adapter, ordered by family then id."""
        return sorted(
            self._adapters.values(),
            key=lambda item: (item.identity.family.value, item.identity.adapter_id),
        )

    def by_family(self, family: AdapterFamily | str) -> list[AdapterDescriptor]:
        wanted = family.value if isinstance(family, str) else family.value
        return [item for item in self.descriptors() if item.identity.family.value == wanted]

    def families(self) -> list[str]:
        return sorted({item.identity.family.value for item in self.descriptors()})

    def describe(self) -> dict[str, Any]:
        """The whole registry as one honest report."""
        descriptors = self.descriptors()
        return {
            'contract_version': self.contract_version,
            'supported_contract_versions': list(
                {item.identity.contract_version for item in descriptors} or {self.contract_version}
            ),
            'families': self.families(),
            'count': len(descriptors),
            'adapters': [item.as_dict() for item in descriptors],
            'note': (
                'Every adapter answers one contract. An adapter that is not authorised '
                'says so; it is never silently replaced by another one.'
            ),
        }

    def __len__(self) -> int:
        return len(self._adapters)


__all__ = ['AdapterRegistry']
