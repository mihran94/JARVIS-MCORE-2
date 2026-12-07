import { useCallback, useEffect, useRef, useState } from 'react';

import { api } from '../api';
import type { ProviderSettings, ProviderSettingsRequest } from '../types';

interface ProviderSettingsProps {
  onNotice: (kind: 'ok' | 'warn' | 'error', text: string) => void;
}

const PROVIDER_ORDER = ['gemini_live', 'minimax', 'openai', 'groq', 'local'];

function order(rows: ProviderSettings[]): ProviderSettings[] {
  return [...rows].sort((left, right) => {
    const leftIndex = PROVIDER_ORDER.indexOf(left.provider_id);
    const rightIndex = PROVIDER_ORDER.indexOf(right.provider_id);
    return (leftIndex === -1 ? 99 : leftIndex) - (rightIndex === -1 ? 99 : rightIndex);
  });
}

/**
 * The owner's view of every provider.
 *
 * A credential is entered here and never leaves the machine: the field is a password
 * field, the value is posted to the loopback API, and the answer that comes back
 * only says whether a credential is present. The check is local, so looking at a
 * provider can never cost anything.
 */
export function ProviderSettings({ onNotice }: ProviderSettingsProps) {
  const [rows, setRows] = useState<ProviderSettings[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [credentials, setCredentials] = useState<Record<string, string>>({});
  const [caps, setCaps] = useState<Record<string, string>>({});
  // The notice callback is kept in a ref, so a parent that passes a new function
  // every render cannot make this panel fetch again and again.
  const noticeRef = useRef(onNotice);
  noticeRef.current = onNotice;

  const refresh = useCallback(async () => {
    try {
      const body = await api.providers();
      setRows(order(body.providers));
      setCaps((previous) => {
        const next = { ...previous };
        for (const row of body.providers) {
          if (next[row.provider_id] === undefined) {
            next[row.provider_id] = String(row.spending_cap);
          }
        }
        return next;
      });
      setLoaded(true);
    } catch (error) {
      noticeRef.current(
        'error',
        error instanceof Error ? error.message : 'The provider list could not be read.',
      );
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const change = useCallback(
    async (providerId: string, body: ProviderSettingsRequest) => {
      setBusy(true);
      try {
        const answer = await api.updateProvider(providerId, body);
        if (!answer?.provider) {
          noticeRef.current('warn', 'The change was saved but the answer was not understood.');
          return;
        }
        setRows((previous) =>
          previous.map((row) => (row.provider_id === answer.provider.provider_id ? answer.provider : row)),
        );
        noticeRef.current('ok', 'The provider settings were saved.');
      } catch (error) {
        noticeRef.current(
          'error',
          error instanceof Error ? error.message : 'The change was refused.',
        );
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  if (!loaded) {
    return <p className="muted">Reading the provider settings…</p>;
  }

  return (
    <div className="provider-settings">
      {rows.map((row) => (
        <section className="provider-row" key={row.provider_id} data-testid={'provider-' + row.provider_id}>
          <div className="row-head">
            <span>
              {row.title}
              {row.is_primary ? ' (primary)' : ''}
            </span>
            <span className="badge" data-s={row.owner_enabled ? 'RUNNING' : 'BLOCKED'}>
              {row.owner_enabled ? 'enabled' : 'disabled'}
            </span>
          </div>
          <div className="muted">
            credential: {row.credential} · transport: {row.transport_available ? 'wired' : 'not wired'} ·
            live audio: {row.live_audio ? 'yes' : 'no'} · languages: {row.languages.join(', ') || 'none'}
          </div>
          {row.free_tier_verified && <p className="notice" data-kind="ok">Verified Free tier · Gemini Chat and Voice enabled</p>}
          <div className="muted">
            spending cap: {row.spending_cap} · spent: {row.spent} · a request on this path{' '}
            {row.can_incur_charges ? 'can incur charges' : 'is free'}
          </div>
          {row.blocked_reason && !row.free_tier_verified ? <div className="not-configured">blocked: {row.blocked_reason}</div> : null}
          <div className="provider-actions">
            <button
              type="button"
              className="btn small"
              disabled={busy}
              onClick={() => void change(row.provider_id, { owner_enabled: !row.owner_enabled })}
            >
              {row.owner_enabled ? 'Disable this provider' : 'Enable this provider'}
            </button>
            <label className="visually-hidden" htmlFor={'cap-' + row.provider_id}>
              Spending cap for {row.title}
            </label>
            <input
              id={'cap-' + row.provider_id}
              className="cap-input"
              type="number"
              min="0"
              step="0.01"
              value={caps[row.provider_id] ?? ''}
              onChange={(event) =>
                setCaps((previous) => ({ ...previous, [row.provider_id]: event.target.value }))
              }
            />
            <button
              type="button"
              className="btn small"
              disabled={busy}
              onClick={() => {
                const value = Number(caps[row.provider_id] ?? '0');
                if (!Number.isFinite(value) || value < 0) {
                  onNotice('warn', 'A spending cap must be a number of zero or more.');
                  return;
                }
                void change(row.provider_id, { spending_cap: value });
              }}
            >
              Save the cap
            </button>
            <label className="visually-hidden" htmlFor={'key-' + row.provider_id}>
              Credential for {row.title}
            </label>
            <input
              id={'key-' + row.provider_id}
              className="cap-input"
              type="password"
              autoComplete="off"
              placeholder={row.credential === 'present' ? 'stored — type to replace' : 'credential'}
              value={credentials[row.provider_id] ?? ''}
              onChange={(event) =>
                setCredentials((previous) => ({ ...previous, [row.provider_id]: event.target.value }))
              }
            />
            <button
              type="button"
              className="btn small"
              disabled={busy}
              onClick={() => {
                const value = (credentials[row.provider_id] ?? '').trim();
                if (!value) {
                  onNotice('warn', 'Paste the credential first.');
                  return;
                }
                void change(row.provider_id, { credential: value }).then(() =>
                  setCredentials((previous) => ({ ...previous, [row.provider_id]: '' })),
                );
              }}
            >
              Save the credential
            </button>
            {row.credential === 'present' ? (
              <button
                type="button"
                className="btn small"
                disabled={busy}
                onClick={() => void change(row.provider_id, { clear_credential: true })}
              >
                Remove the credential
              </button>
            ) : null}
            <button
              type="button"
              className="btn small"
              disabled={busy}
              onClick={() => void refresh()}
              data-testid={'provider-check-' + row.provider_id}
            >
              Check
            </button>
          </div>
        </section>
      ))}
    </div>
  );
}
