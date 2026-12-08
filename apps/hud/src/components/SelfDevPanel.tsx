import { useCallback, useEffect, useState } from 'react';

import { api, HudError } from '../api';
import type { SelfDevBundle, SelfDevGap, SelfDevProviderInfo } from '../types';

interface SelfDevPanelProps {
  providerOnly?: 'codex';
  onNotice: (kind: 'ok' | 'warn' | 'error', text: string) => void;
}

const STATUS_TONE: Record<string, string> = {
  implemented: 'SUCCEEDED',
  partial: 'WAITING_APPROVAL',
  unverified: 'NEEDS_RECONCILIATION',
  unimplemented: 'BLOCKED',
};

export function SelfDevPanel({ onNotice, providerOnly }: SelfDevPanelProps) {
  const [gaps, setGaps] = useState<SelfDevGap[]>([]);
  const [providers, setProviders] = useState<SelfDevProviderInfo[]>([]);
  const [providerChoice, setSelectedProvider] = useState('mock');
  const selectedProvider = providerOnly ?? providerChoice;
  const selectedInfo = providers.find(p => p.provider_id === selectedProvider);
  const [bundle, setBundle] = useState<SelfDevBundle | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [nextGaps, nextProviders] = await Promise.all([api.selfDevGaps(), api.selfDevProviders()]);
      setGaps(nextGaps.gaps);
      setProviders(nextProviders.providers);
    } catch (error) {
      if (error instanceof HudError && error.code !== 'unauthenticated') {
        onNotice('error', `Self-development status failed: ${error.message}`);
      }
    }
  }, [onNotice]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const run = async (gapId?: string) => {
    if (providerOnly && !selectedInfo?.available) return;
    setBusy(true);
    try {
      const result = await api.runSelfDev({ gap_id: gapId ?? null, provider_id: selectedProvider, max_retries: providerOnly ? 0 : 1 });
      setBundle(result);
      if (result.status === 'prepared') {
        onNotice('ok', `Change bundle prepared in ${result.workspace}. Owner review is required; nothing was activated.`);
      } else if (result.status === 'blocked') {
        onNotice('warn', `Blocked: ${result.errors.join('; ') || result.summary}`);
      } else {
        onNotice('warn', `Bundle status ${result.status}. ${result.errors.join('; ')}`);
      }
      await refresh();
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Self-development run failed');
    } finally {
      setBusy(false);
    }
  };

  const actionable = gaps.filter((gap) => gap.status === 'unimplemented' || gap.status === 'partial');
  const implemented = gaps.filter((gap) => gap.status === 'implemented');

  return (
    <section className="panel block" aria-label="Self development">
      <h2>{providerOnly ? 'Codex' : 'Self-development'}</h2>
      {providerOnly && <p className="not-configured">{selectedInfo?.available ? 'Codex available for a reviewed change bundle.' : selectedInfo?.detail ?? 'Codex readiness not reported.'}</p>}
      <p className="muted">
        Prepares a verified change bundle in an isolated worktree. It never commits to the runtime
        branch, merges, pushes, activates or deploys.
      </p>

      <div className="row-head">
        <span>Provider</span>
        <span className="badge" data-s="RUNNING">
          {selectedProvider}
        </span>
      </div>
      <div className="chip-row">
        {providers.filter(provider => !providerOnly || provider.provider_id === providerOnly).map((provider) => (
          <button
            key={provider.provider_id}
            type="button"
            className={`chip${selectedProvider === provider.provider_id ? ' chip-on' : ''}`}
            title={`${provider.status}: ${provider.detail}`}
            onClick={() => setSelectedProvider(provider.provider_id)}
            disabled={!provider.available}
          >
            {provider.provider_id} <span className="muted">{provider.status}</span>
          </button>
        ))}
      </div>

      <details className="workspace-technical">
      <summary>Blueprint checks needing evidence ({actionable.length})</summary>
      <p className="muted">This checklist is an evidence inventory, not a live check of your PC.</p>
      {actionable.length === 0 ? (
        <p className="not-configured">No low-risk missing capability was found.</p>
      ) : (
        <ul className="list">
          {actionable.map((gap) => (
            <li key={gap.gap_id}>
              <div className="row-head">
                <span>
                  {gap.requirement_id} {gap.title}
                </span>
                <span className="badge" data-s={STATUS_TONE[gap.status] ?? 'BLOCKED'}>
                  {gap.status === 'unimplemented' ? 'No evidence recorded' : 'Partial evidence'}
                </span>
              </div>
              <div className="muted">{gap.reason}</div>
              <div className="btn-row">
                <button
                  type="button"
                  className="btn small"
                  disabled={busy || (Boolean(providerOnly) && !selectedInfo?.available)}
                  onClick={() => void run(gap.gap_id)}
                >
                  Prepare change bundle
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      </details>
      <details className="workspace-technical">
      <summary>Recorded automated tests ({implemented.length})</summary>
      <ul className="list">
        {implemented.map((gap) => (
          <li key={gap.gap_id}>
            <div className="row-head">
              <span>{gap.requirement_id}</span>
              <span className="badge" data-s="SUCCEEDED">
                implemented
              </span>
            </div>
            <div className="muted">{gap.reason}</div>
          </li>
        ))}
      </ul>

      </details>
      {bundle ? (
        <>
          <h3>Latest change bundle</h3>
          <div className="kv">
            <div>
              <dt>Status</dt>
              <dd>{bundle.status}</dd>
            </div>
            <div>
              <dt>Provider</dt>
              <dd>{bundle.provider_id}</dd>
            </div>
            <div>
              <dt>Branch</dt>
              <dd>{bundle.branch || 'none'}</dd>
            </div>
            <div>
              <dt>Changed files</dt>
              <dd>{bundle.changed_files.join(', ') || 'none'}</dd>
            </div>
            <div>
              <dt>Secret scan</dt>
              <dd>{bundle.secret_scan?.clean ? 'clean' : 'FINDINGS'}</dd>
            </div>
            <div>
              <dt>Owner review</dt>
              <dd>{bundle.requires_owner_review ? 'required' : 'not required'}</dd>
            </div>
            <div>
              <dt>Activated</dt>
              <dd>{bundle.activated ? 'yes' : 'no'}</dd>
            </div>
            <div>
              <dt>Merged</dt>
              <dd>{bundle.merged ? 'yes' : 'no'}</dd>
            </div>
          </div>
          {bundle.errors.length > 0 ? (
            <ul className="evidence">
              {bundle.errors.map((error) => (
                <li key={error} data-r="fail">
                  {error}
                </li>
              ))}
            </ul>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
