"""What the owner can see and change about a provider, without a secret leaving the box.

Three things stand between a credential and a paid request, and all three are
visible here:

1. **A credential.** The value never leaves the machine: it is written to an
   owner-private file and only its *presence* is ever reported.
2. **The owner's switch.** A provider the owner has not enabled is never selected,
   however good its score.
3. **The spending cap.** The default is zero. A provider whose cap is zero is
   refused before anything is sent, so an API key or a subscription never becomes a
   bill by accident.

The connection check is deliberately **local**: it reports what this machine can
see - the credential, the transport, the switch and the cap - and never calls the
vendor, because a call to check the connection can itself cost money.
"""

from __future__ import annotations

from typing import Any

from ..core.clock import now
from ..core.errors import ValidationFailed
from ..core.json_file import read_json_object, write_json_object
from .costs import CostGuard
from .models import CostPolicy

#: The providers whose requests can put money on the invoice.
#:
#: A key or a subscription does not make a request free: the vendor bills the
#: request. Only the local fixture provider is free.
CAN_INCUR_CHARGES: dict[str, bool] = {
    'gemini_live': True,
    'openai': True,
    'minimax': True,
    'groq': True,
    'nvidia': True,
    'local': False,
}

#: The provider the owner chose as primary.
PRIMARY_PROVIDER_ID = 'gemini_live'


class ProviderSettings:
    """The masked view of one provider. It never carries a credential."""

    __slots__ = (
        'provider_id',
        'title',
        'credential_present',
        'owner_enabled',
        'transport_available',
        'live_audio',
        'languages',
        'spending_cap',
        'spent',
        'can_incur_charges',
        'blocked_reason',
    )

    def __init__(
        self,
        *,
        provider_id: str,
        title: str,
        credential_present: bool,
        owner_enabled: bool,
        transport_available: bool,
        live_audio: bool,
        languages: tuple[str, ...],
        spending_cap: float,
        spent: float,
        can_incur_charges: bool,
        blocked_reason: str,
    ) -> None:
        self.provider_id = provider_id
        self.title = title
        self.credential_present = credential_present
        self.owner_enabled = owner_enabled
        self.transport_available = transport_available
        self.live_audio = live_audio
        self.languages = languages
        self.spending_cap = spending_cap
        self.spent = spent
        self.can_incur_charges = can_incur_charges
        self.blocked_reason = blocked_reason

    def as_dict(self) -> dict[str, Any]:
        """The masked view. There is no field that could carry a credential."""
        return {
            'provider_id': self.provider_id,
            'title': self.title,
            'credential': 'present' if self.credential_present else 'missing',
            'owner_enabled': self.owner_enabled,
            'transport_available': self.transport_available,
            'live_audio': self.live_audio,
            'languages': list(self.languages),
            'spending_cap': self.spending_cap,
            'spent': self.spent,
            'can_incur_charges': self.can_incur_charges,
            'blocked_reason': self.blocked_reason,
            'is_primary': self.provider_id == PRIMARY_PROVIDER_ID,
        }


class ProviderSettingsService:
    """Reads and writes the owner's provider switches, caps and credentials."""

    def __init__(
        self,
        *,
        providers: dict[str, Any],
        credentials: Any,
        cost_guard: CostGuard,
        settings_path: str,
        clock: Any = now,
    ) -> None:
        self._providers = dict(providers)
        self._credentials = credentials
        self._cost_guard = cost_guard
        #: A plain string on purpose: this package may not import pathlib.
        self._path = str(settings_path)
        self._clock = clock

    # ------------------------------------------------------------------ storage
    def _read(self) -> dict[str, Any]:
        return read_json_object(self._path)

    def _write(self, payload: dict[str, Any]) -> None:
        write_json_object(self._path, payload)

    def _entry(self, provider_id: str) -> dict[str, Any]:
        entries = self._read()
        entry = entries.get(provider_id)
        return dict(entry) if isinstance(entry, dict) else {}

    # -------------------------------------------------------------------- reads
    def settings_for(self, provider_id: str) -> ProviderSettings:
        """The masked view of one provider."""
        provider = self._providers.get(provider_id)
        capabilities = provider.capabilities() if provider is not None else None
        entry = self._entry(provider_id)
        credential_present = bool(self._credentials.has(provider_id)) if self._credentials else False
        transport_available = bool(
            getattr(provider, 'transport_factory', None) is not None
            or getattr(provider, '_transport_factory', None) is not None
        )
        policy = self._cost_guard.policy(provider_id)
        usage = self._cost_guard.usage().get(provider_id)
        can_incur = CAN_INCUR_CHARGES.get(provider_id, True)
        requires_credential = bool(getattr(provider, 'requires_credential', True))
        blocked = self._blocked_reason(
            credential_present=credential_present,
            requires_credential=requires_credential,
            owner_enabled=bool(entry.get('authorised', False)),
            transport_available=transport_available,
            can_incur=can_incur,
            cap=float(entry.get('cap', policy.max_cost)),
        )
        if provider_id == 'nvidia':
            blocked = 'Preview only. Free NVIDIA endpoint access has not been verified for this key.'
        return ProviderSettings(
            provider_id=provider_id,
            title=str(getattr(capabilities, 'title', provider_id)) if capabilities else (
                'NVIDIA NIM coding preview' if provider_id == 'nvidia' else provider_id
            ),
            credential_present=credential_present,
            owner_enabled=bool(entry.get('authorised', False)),
            transport_available=transport_available,
            live_audio=bool(getattr(capabilities, 'live_audio', False)),
            languages=tuple(getattr(capabilities, 'languages', ()) or ()),
            spending_cap=float(entry.get('cap', policy.max_cost)),
            spent=float(getattr(usage, 'cost', 0.0)),
            can_incur_charges=can_incur,
            blocked_reason=blocked,
        )

    def all(self) -> list[ProviderSettings]:
        """The masked view of every registered provider, primary first."""
        rows = [self.settings_for(provider_id) for provider_id in sorted(set(self._providers) | {'nvidia'})]
        rows.sort(key=lambda row: (row.provider_id != PRIMARY_PROVIDER_ID, row.provider_id))
        return rows

    @staticmethod
    def _blocked_reason(
        *,
        credential_present: bool,
        requires_credential: bool,
        owner_enabled: bool,
        transport_available: bool,
        can_incur: bool,
        cap: float,
    ) -> str:
        """Why a provider cannot be used, in the owner's words."""
        if requires_credential and not credential_present:
            return 'no credential'
        if not owner_enabled:
            return 'the owner has not enabled this provider'
        if not transport_available:
            return 'no transport is wired, so nothing can be sent'
        if can_incur and cap <= 0.0:
            return 'the spending cap is zero and a request on this path can incur charges'
        return ''

    def request_coding_draft(self, provider_id: str, message: str) -> dict[str, Any]:
        """Prepare a coding draft through a supported provider.

        The provider's own switch and spending cap are checked **before** the call, so
        a disabled provider or a zero cap is refused here rather than billed for.
        """
        from ..core.errors import Refused
        from ..providers.reply_probe import probe_provider_reply

        if provider_id == 'nvidia':
            raise Refused(
                'NVIDIA preview only. Free endpoint access is not verified; nothing was sent.',
                code='nvidia_free_access_unverified',
            )
        row = self.settings_for(provider_id)
        if not row.credential_present:
            raise Refused(f'{provider_id} has no saved credential', code='coding_credential_missing')
        if not row.owner_enabled:
            raise Refused(
                f'{provider_id} is not enabled for this owner', code='coding_provider_disabled'
            )
        if row.can_incur_charges and row.spending_cap <= 0.0:
            raise Refused(
                f'{provider_id} has a zero spending cap, so a request on this path can incur charges',
                code='coding_budget_blocked',
            )
        return probe_provider_reply(provider_id, self._credentials.get, message, coding_draft=True)

    # ------------------------------------------------------------------- writes
    def set_authorised(self, provider_id: str, value: bool) -> ProviderSettings:
        """The owner's switch for one provider."""
        self._require_known(provider_id)
        entries = self._read()
        entry = dict(entries.get(provider_id) or {})
        entry['authorised'] = bool(value)
        entries[provider_id] = entry
        self._write(entries)
        return self.settings_for(provider_id)

    def set_cap(self, provider_id: str, cap: float) -> ProviderSettings:
        """The spending cap for one provider. Zero means nothing may be sent."""
        self._require_known(provider_id)
        if provider_id == 'nvidia' and cap != 0:
            raise ValidationFailed('Paid NVIDIA requests are not supported')
        if cap < 0:
            raise ValidationFailed('A spending cap cannot be negative')
        entries = self._read()
        entry = dict(entries.get(provider_id) or {})
        entry['cap'] = float(cap)
        entries[provider_id] = entry
        self._write(entries)
        self._cost_guard.set_policy(
            CostPolicy(provider_id=provider_id, max_cost=float(cap))
        )
        return self.settings_for(provider_id)

    def store_credential(self, provider_id: str, value: str) -> ProviderSettings:
        """Store a credential. The value is never returned and never logged."""
        self._require_known(provider_id)
        if not isinstance(value, str) or not value.strip():
            raise ValidationFailed('A credential must be a non-empty string')
        setter = getattr(self._credentials, 'set', None)
        if setter is None:
            raise ValidationFailed('This credential store cannot hold a value')
        setter(provider_id, value.strip())
        return self.settings_for(provider_id)

    def clear_credential(self, provider_id: str) -> ProviderSettings:
        """Forget a credential."""
        self._require_known(provider_id)
        clearer = getattr(self._credentials, 'clear', None)
        if clearer is not None:
            clearer(provider_id)
        return self.settings_for(provider_id)

    def _require_known(self, provider_id: str) -> None:
        if provider_id != 'nvidia' and provider_id not in self._providers:
            known = ', '.join(sorted(self._providers)) or 'none'
            raise ValidationFailed(f'Unknown voice provider {provider_id!r}; registered: {known}')
