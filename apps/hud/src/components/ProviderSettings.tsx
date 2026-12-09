import { useCallback, useEffect, useRef, useState } from 'react';

import { api } from '../api';
import type { ProviderSettings, ProviderSettingsRequest } from '../types';

interface ProviderSettingsProps {
  onNotice: (kind: 'ok' | 'warn' | 'error', text: string) => void;
}

const CODING_KEY = 'jarvis.coding.provider';
const CODING_LABELS: Record<string, string> = {minimax: 'MiniMax', openai: 'OpenAI', groq: 'Groq', nvidia: 'NVIDIA NIM'};

const PROVIDER_ORDER = ['gemini_live', 'minimax', 'openai', 'groq', 'nvidia', 'local'];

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
  const [coding, setCoding] = useState(() => {
    try { return localStorage.getItem(CODING_KEY) ?? ''; } catch { return ''; }
  });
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

  const options = rows.filter(row => Object.hasOwn(CODING_LABELS, row.provider_id));
  const primary = rows.find(row => row.provider_id === 'gemini_live');
  const secondary = options.find(row => row.provider_id === coding);
  const fields = (row: ProviderSettings) => (
        <section className="provider-row" key={row.provider_id} data-testid={'provider-' + row.provider_id}>
          <div className="row-head">
            <span>
              {row.provider_id === 'gemini_live' ? 'Gemini Live · Primary' : CODING_LABELS[row.provider_id]}
            </span>
            <span className="badge" data-s={row.owner_enabled ? 'RUNNING' : 'BLOCKED'}>
              {row.provider_id === 'nvidia' ? 'preview only' : row.owner_enabled ? 'enabled' : 'disabled'}
            </span>
          </div>
          {row.provider_id === 'gemini_live' ? (
            <div className="muted" aria-label="Gemini setup status">
              <p>{row.credential === 'present' ? 'Key saved locally.' : 'No key saved.'} {row.free_tier_verified
                ? 'Free Tier record matches this key.' : row.gemini_readiness_message ?? 'Free Tier setup is not confirmed.'}</p>
              <p>Settings makes no Google request. Confirm billing and quota in AI Studio; test mic and speaker separately.</p>
            </div>
          ) : <p className="muted">{row.provider_id === 'nvidia'
            ? 'Nemotron 3.5 Super VL is available as a coding draft destination. Live requests and billing are blocked.'
            : 'Use the main chat for coding requests. Nothing is sent from Settings.'}</p>}
          <div className="provider-actions">
            <label className="visually-hidden" htmlFor={'key-' + row.provider_id}>
              API key for {row.provider_id === 'gemini_live' ? 'Gemini' : CODING_LABELS[row.provider_id]}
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
              disabled={busy || !(credentials[row.provider_id] ?? '').trim()}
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
              Save
            </button>
          </div>
          {row.provider_id !== 'nvidia' ? <details className="provider-advanced">
            <summary>Advanced</summary>
            <p className="muted">Credential: {row.credential} · spending cap: {row.spending_cap} · {row.spending_cap === 0 ? 'Paid requests blocked' : 'Paid requests can use this cap'}</p>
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
          </details> : row.credential === 'present' ? (
            <button type="button" className="btn small" disabled={busy}
              onClick={() => void change(row.provider_id, { clear_credential: true })}>Remove the credential</button>
          ) : null}
        </section>
  );

  return (
    <div className="provider-settings">
      <h4>Voice &amp; conversation</h4>
      {primary ? fields(primary) : <p>Gemini Live is unavailable.</p>}
      <h4>Coding &amp; creative</h4>
      <label className="mic-input">Add provider
        <select value={secondary?.provider_id ?? ''} disabled={busy} onChange={(event) => {
          const value = event.target.value;
          if (value && !options.some(row => row.provider_id === value)) return;
          setCoding(value);
          setCredentials({});
          try { localStorage.setItem(CODING_KEY, value); }
          catch { onNotice('warn', 'Provider choice could not be saved for next time.'); }
        }}>
          <option value="">Select a provider</option>
          {options.map(row => <option key={row.provider_id} value={row.provider_id}>{CODING_LABELS[row.provider_id]}</option>)}
        </select>
      </label>
      {secondary && fields(secondary)}
    </div>
  );
}
