"""Optional smart-home integration: read-only, disabled by default.

The integration is a *local* one. It reads a device snapshot that the owner
supplies; it never scans the network for devices, never talks to a hub on the
LAN and never controls anything. Writing to a device is not implemented at all,
and the write path refuses instead of pretending to work.

The adapter is disabled unless the owner enables it, and it is read-only even then.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.errors import NotFound, Refused


class SmartHomeDevice(BaseModel):
    """One device in the owner-supplied snapshot."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    device_id: str
    name: str
    kind: str
    room: str = 'unknown'
    state: dict[str, Any] = Field(default_factory=dict)


class SmartHomeAdapter:
    """Read-only view over an owner-supplied device snapshot."""

    adapter_id = 'smarthome-local'

    def __init__(self, *, enabled: bool = False, devices: tuple[SmartHomeDevice, ...] | list[SmartHomeDevice] = ()):
        self.enabled = bool(enabled)
        self._devices: dict[str, SmartHomeDevice] = {}
        for device in devices:
            self._devices[device.device_id] = device

    # --------------------------------------------------------------------- reads
    def list_devices(self) -> list[SmartHomeDevice]:
        """Every device in the snapshot.

        Raises Refused when the integration is disabled.
        """
        if not self.enabled:
            raise Refused('the optional smart-home integration is disabled')
        return list(self._devices.values())

    def read_state(self, device_id: str) -> dict[str, Any]:
        """The recorded state of one device.

        Raises Refused when the integration is disabled and NotFound when the
        device is not in the snapshot.
        """
        if not self.enabled:
            raise Refused('the optional smart-home integration is disabled')
        device = self._devices.get(device_id)
        if device is None:
            raise NotFound(f'Unknown smart-home device: {device_id!r}')
        return {'device': device.model_dump(mode='json'), 'read_only': True, 'source': 'owner snapshot'}

    # -------------------------------------------------------------------- writes
    def set_state(self, device_id: str, **_changes: Any) -> dict[str, Any]:
        """Always refuses.

        Controlling a device is not implemented. The refusal is explicit so the
        HUD never shows a control that does nothing.
        """
        raise Refused(
            'smart-home control is not implemented: this integration is read-only and '
            'no device command is ever sent'
        )

    # ----------------------------------------------------------------- reporting
    def capability_report(self) -> dict[str, Any]:
        """The honest per-capability status of the optional integration."""
        return {
            'adapter_id': self.adapter_id,
            'status': 'available' if self.enabled else 'disabled',
            'enabled': self.enabled,
            'read_only': True,
            'control_supported': False,
            'devices_known': len(self._devices),
            'network_requests': False,
            'detail': (
                'the integration is enabled and reads an owner-supplied snapshot'
                if self.enabled
                else 'the integration is disabled; it is off until the owner enables it'
            ),
            'notes': [
                'No device is ever commanded: the write path is not implemented.',
                'No LAN or public discovery is performed.',
            ],
        }


__all__ = ['SmartHomeAdapter', 'SmartHomeDevice']
