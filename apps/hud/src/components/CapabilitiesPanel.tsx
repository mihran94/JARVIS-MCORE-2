import { useCallback, useEffect, useState } from 'react';

import { api, HudError } from '../api';
import type { MobileBindStatus } from '../types';

/**
 * Read-only capability view over every delivered phase.
 *
 * Every value comes from `/api/capabilities/extended`, which is itself a set of honest
 * capability reports: a capability that is not authorised, not configured or never
 * exercised says so. Nothing here is simulated or inferred.
 */

type Section = {
  title: string;
  key: string;
  summary: string;
};

const SECTIONS: Section[] = [
  { title: 'Memory', key: 'memory', summary: 'Owner-controlled memory, review, correction and deletion' },
  { title: 'Scheduler', key: 'scheduler', summary: 'Durable alarms, reminders and the morning briefing' },
  { title: 'MCP', key: 'mcp', summary: 'Trusted tool registry; no server is enabled by default' },
  { title: 'Integrations', key: 'integrations', summary: 'Google, weather and news; disabled until configured' },
  { title: 'Voice', key: 'voice', summary: 'Providers, languages, devices and spend limits' },
  { title: 'Creative studio', key: 'creative', summary: 'Prompt engine, media adapters, FFmpeg, subtitles' },
  { title: 'YouTube studio', key: 'youtube', summary: 'Ten-stage workflow, private upload, approval gate' },
  { title: 'Hardware', key: 'hardware', summary: 'Measured profile and resource budgets' },
  { title: 'Offline', key: 'offline', summary: 'Commands that still work without a network' },
  { title: 'Mobile', key: 'mobile', summary: 'Pairing, revocation and scoped approvals' },
  { title: 'Agents', key: 'agents', summary: 'Bounded orchestration through one gateway' },
  { title: 'Office', key: 'office', summary: 'Document, spreadsheet and report helpers' },
  { title: 'Markets', key: 'markets', summary: 'Research and paper-trading simulation only' },
  { title: 'Adapters', key: 'adapters', summary: 'Every adapter behind one versioned contract' },
  { title: 'Setup', key: 'setup', summary: 'What is ready, what is missing and what to run next' },
];

type Report = Record<string, unknown>;

function statusOf(value: unknown): string {
  if (typeof value === 'string') return value;
  if (value && typeof value === 'object' && 'status' in value) {
    const status = (value as { status?: unknown }).status;
    if (typeof status === 'string') return status;
  }
  return 'unknown';
}

function capabilityRows(report: Report): Array<[string, string]> {
  const capabilities = report.capabilities;
  if (!capabilities || typeof capabilities !== 'object') return [];
  return Object.entries(capabilities as Record<string, unknown>).map(([name, value]) => [
    name.replace(/_/g, ' '),
    statusOf(value),
  ]);
}

function badgeState(status: string): string {
  if (status === 'available' || status === 'ready' || status === 'ok') return 'RUNNING';
  if (status === 'not_authorised' || status === 'not_configured' || status === 'disabled') return 'BLOCKED';
  return 'QUEUED';
}

export function CapabilitiesPanel({ onNotice, requestedSection }: { requestedSection?: string; onNotice: (kind: 'ok' | 'warn' | 'error', text: string) => void }) {
  const [reports, setReports] = useState<Record<string, Report> | null>(null);
  const [open, setOpen] = useState<string>('voice');
  const [bind, setBind] = useState<MobileBindStatus | null>(null);
  const [bindHost, setBindHost] = useState('');
  const [bindReason, setBindReason] = useState('');
  const [bindBusy, setBindBusy] = useState(false);


  useEffect(() => {
    if (requestedSection && SECTIONS.some((section) => section.key === requestedSection)) {
      setOpen(requestedSection);
    }
  }, [requestedSection]);

  const refresh = useCallback(async () => {
    try {
      const payload = (await api.extendedCapabilities()) as Record<string, unknown>;
      const next: Record<string, Report> = {};
      for (const section of SECTIONS) {
        const value = payload[section.key];
        if (value && typeof value === 'object') next[section.key] = value as Report;
      }
      setReports(next);
    } catch (error) {
      if (error instanceof HudError && error.code !== 'unauthenticated') {
        onNotice('error', `Capability report failed: ${error.message}`);
      }
    }
  }, [onNotice]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const refreshBind = useCallback(async () => {
    try {
      setBind(await api.mobileBindStatus());
    } catch (error) {
      // The authorisation status is extra information. The capability report
      // above is still worth showing when it cannot be read.
      setBind(null);
    }
  }, []);

  useEffect(() => {
    if (open !== 'mobile') return;
    void refreshBind();
  }, [open, refreshBind]);

  const authoriseBind = async () => {
    setBindBusy(true);
    try {
      await api.authoriseMobileBind({
        host: bindHost.trim(),
        reason: bindReason.trim(),
        ttl_seconds: 3600,
      });
      onNotice('ok', 'The bind address is authorised until it expires.');
      setBindHost('');
      setBindReason('');
      await refreshBind();
    } catch (error) {
      onNotice(
        'error',
        error instanceof HudError ? error.message : 'Could not authorise the bind address',
      );
    } finally {
      setBindBusy(false);
    }
  };

  const revokeBind = async (host: string) => {
    setBindBusy(true);
    try {
      await api.revokeMobileBind({ host });
      onNotice('warn', 'The bind authorisation was revoked.');
      await refreshBind();
    } catch (error) {
      onNotice(
        'error',
        error instanceof HudError ? error.message : 'Could not revoke the bind authorisation',
      );
    } finally {
      setBindBusy(false);
    }
  };

  const active = reports?.[open] ?? null;
  const rows = active ? capabilityRows(active) : [];

  return (
    <section className="panel block" aria-label="Delivered phases">
      <h2>Delivered phases</h2>
      <p className="muted">
        Live capability reports from the backend. A capability that is not authorised or not
        exercised is labelled as such; nothing here is simulated telemetry.
      </p>

      <div className="chip-row">
        {SECTIONS.map((section) => (
          <button
            key={section.key}
            type="button"
            className={`chip${open === section.key ? ' chip-on' : ''}`}
            title={section.summary}
            onClick={() => setOpen(section.key)}
          >
            {section.title}
          </button>
        ))}
      </div>

      {reports === null ? (
        <p className="not-configured">Capability reports have not loaded yet.</p>
      ) : (
        <>
          <div className="row-head">
            <span>{SECTIONS.find((section) => section.key === open)?.title ?? open}</span>
            <span className="badge" data-s={rows.length ? 'RUNNING' : 'BLOCKED'}>
              {rows.length ? `${rows.length} capabilities` : 'no report'}
            </span>
          </div>
          {rows.length === 0 ? (
            <p className="not-configured">This phase reported no capability table.</p>
          ) : (
            <ul className="list">
              {rows.map(([name, status]) => (
                <li key={name}>
                  <div className="row-head">
                    <span>{name}</span>
                    <span className="badge" data-s={badgeState(status)}>
                      {status}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {open === 'mobile' ? (
            <div className="block">
              <h3>Phone companion</h3>
              <p className="muted">
                The API is loopback only. A non-loopback bind is refused unless the owner
                records an authorisation here. The authorisation is audited, it expires, and the
                companion API itself has no route for it: only this desktop session can widen
                the reach.
              </p>
              {bind === null ? (
                <p className="not-configured">The bind authorisation status has not loaded.</p>
              ) : (
                <>
                  <div className="row-head">
                    <span>Bind authorisation</span>
                    <span className="badge" data-s={bind.authorisation ? 'RUNNING' : 'BLOCKED'}>
                      {bind.authorisation ? bind.authorisation.bind_host : 'loopback only'}
                    </span>
                  </div>
                  <ul className="list">
                    {bind.recorded_authorisations.map((item) => (
                      <li key={item.bind_host}>
                        <div className="row-head">
                          <span>{item.bind_host}</span>
                          <span className="badge" data-s={item.revoked_at ? 'BLOCKED' : 'RUNNING'}>
                            {item.revoked_at ? 'revoked' : 'authorised'}
                          </span>
                        </div>
                        <button
                          type="button"
                          className="btn small"
                          disabled={bindBusy}
                          onClick={() => void revokeBind(item.bind_host)}
                        >
                          Revoke
                        </button>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              <div>
                <label className="visually-hidden" htmlFor="bind-host">
                  The bind address to authorise
                </label>
                <input
                  id="bind-host"
                  className="cap-input"
                  value={bindHost}
                  placeholder="192.168.1.20"
                  onChange={(event) => setBindHost(event.target.value)}
                />
              </div>
              <div>
                <label className="visually-hidden" htmlFor="bind-reason">
                  Why this address may be reached
                </label>
                <input
                  id="bind-reason"
                  className="cap-input"
                  value={bindReason}
                  placeholder="The owner phone on the home network"
                  onChange={(event) => setBindReason(event.target.value)}
                />
              </div>
              <div className="btn-row">
                <button
                  type="button"
                  className="btn small primary"
                  disabled={bindBusy || !bindHost.trim() || !bindReason.trim()}
                  onClick={() => void authoriseBind()}
                >
                  Authorise bind
                </button>
              </div>
            </div>
          ) : null}
        </>
      )}
    </section>
  );
}
