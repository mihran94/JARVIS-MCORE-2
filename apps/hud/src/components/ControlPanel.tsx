import { useCallback, useEffect, useState } from 'react';

import { api, HudError } from '../api';
import type { ControlApp, ControlStatus, ControlTarget } from '../types';

const CATEGORY_OPTIONS = ['pointer', 'keyboard', 'text', 'clipboard', 'window'];

interface ControlPanelProps {
  onNotice: (kind: 'ok' | 'warn' | 'error', text: string) => void;
}

export function ControlPanel({ onNotice }: ControlPanelProps) {
  const [status, setStatus] = useState<ControlStatus | null>(null);
  const [apps, setApps] = useState<ControlApp[]>([]);
  const [targets, setTargets] = useState<ControlTarget[]>([]);
  const [selectedApps, setSelectedApps] = useState<string[]>([]);
  const [selectedCategories, setSelectedCategories] = useState<string[]>(['pointer', 'keyboard', 'text']);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [nextStatus, nextApps] = await Promise.all([api.controlStatus(), api.controlApps()]);
      setStatus(nextStatus);
      setApps(nextApps.apps);
    } catch (error) {
      if (error instanceof HudError && error.code !== 'unauthenticated') {
        onNotice('error', `Control status failed: ${error.message}`);
      }
    }
  }, [onNotice]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const session = status?.session ?? null;
  const active = status?.controller_on === true;

  const startSession = async () => {
    setBusy(true);
    try {
      await api.startControlSession({
        allowed_apps: selectedApps,
        allowed_origins: [],
        allowed_categories: selectedCategories,
        ttl_seconds: 300,
      });
      onNotice('ok', 'Control session started. Only the listed applications and categories are in scope.');
      await refresh();
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Could not start the control session');
    } finally {
      setBusy(false);
    }
  };

  const stopSession = async () => {
    setBusy(true);
    try {
      await api.stopControlSession();
      onNotice('warn', 'Control session stopped and any held keys or buttons were released.');
      await refresh();
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Could not stop the control session');
    } finally {
      setBusy(false);
    }
  };

  const captureWindow = async () => {
    setBusy(true);
    try {
      const listed = targets.length > 0 ? targets : (await api.controlTargets()).targets;
      if (listed.length === 0) {
        onNotice('warn', 'There is no window to capture.');
        return;
      }
      const result = await api.controlCapture({
        target: listed[0] as unknown as Record<string, unknown>,
        label: 'hud-capture',
      });
      const actions = (result.actions ?? []) as Array<{ status?: string }>;
      const status = actions[0]?.status ?? 'unknown';
      if (status === 'succeeded') {
        onNotice('ok', 'The window was captured and the image was kept in the workspace.');
      } else if (status === 'proposed') {
        onNotice('warn', 'The capture waits for your approval in the task panel.');
      } else {
        onNotice('error', `The capture did not run: ${status}.`);
      }
      await refresh();
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'The capture failed');
    } finally {
      setBusy(false);
    }
  };

  const emergencyStop = async () => {
    setBusy(true);
    try {
      await api.controlEmergencyStop();
      onNotice('error', 'Control emergency stop: the session ended and held input was released.');
      await refresh();
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Control emergency stop failed');
    } finally {
      setBusy(false);
    }
  };

  const pauseSession = async () => {
    setBusy(true);
    try {
      await api.pauseControlSession();
      onNotice('warn', 'Control session paused. Held input was released; resume it to continue.');
      await refresh();
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Could not pause the control session');
    } finally {
      setBusy(false);
    }
  };

  const resumeSession = async () => {
    setBusy(true);
    try {
      await api.resumeControlSession();
      onNotice('ok', 'Control session resumed.');
      await refresh();
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Could not resume the control session');
    } finally {
      setBusy(false);
    }
  };

  const loadTargets = async () => {
    try {
      const result = await api.controlTargets(status?.default_adapter);
      setTargets(result.targets);
      if (result.targets.length === 0) {
        onNotice('warn', 'No observable targets were reported by this adapter.');
      }
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Could not list targets');
    }
  };

  const toggle = (value: string, list: string[], setter: (next: string[]) => void) => {
    setter(list.includes(value) ? list.filter((item) => item !== value) : [...list, value]);
  };

  // Only applications with a reviewed adapter can be scoped: a session that named an
  // application with no adapter would authorise nothing. The rest of the inventory stays
  // available through /api/control/apps, but it is not an approval choice.
  const driveableApps = apps.filter((app) => app.installed && app.adapter_available);
  const adapterlessCount = apps.filter((app) => app.installed && !app.adapter_available).length;

  return (
    <section className="panel block panel-pinned" aria-label="Computer control">
      {/* Everything that may grow lives in one scroll area. The action row below is a
          sibling, not a child, so its sticky offset resolves against the page and it stays
          reachable without scrolling the panel. */}
      <div className="panel-scroll">
        <h2>Computer control</h2>

        <div className="row-head">
          <span>Controller</span>
          <span className="badge" data-s={active ? 'RUNNING' : 'BLOCKED'}>
            {active ? 'ON' : 'OFF'}
          </span>
        </div>
        <p className="muted">
          {active
            ? `Session active. ${session?.actions_used ?? 0}/${session?.max_actions ?? 0} actions used.`
            : 'Control is off. An owner-approved, time-limited session is required.'}
        </p>

        {session ? (
          <div className="kv">
            <div>
              <dt>State</dt>
              <dd>{session.state}</dd>
            </div>
            <div>
              <dt>Apps</dt>
              <dd>{session.allowed_apps.join(', ') || 'none'}</dd>
            </div>
            <div>
              <dt>Categories</dt>
              <dd>{session.allowed_categories.join(', ') || 'none'}</dd>
            </div>
            <div>
              <dt>Expires</dt>
              <dd>{new Date(session.expires_at * 1000).toLocaleTimeString()}</dd>
            </div>
            <div>
              <dt>Last action</dt>
              <dd>{session.last_action ?? 'none'}</dd>
            </div>
            {session.last_error ? (
              <div>
                <dt>Last error</dt>
                <dd>{session.last_error}</dd>
              </div>
            ) : null}
          </div>
        ) : (
          <p className="not-configured">No control session. Start one to enable scoped control.</p>
        )}

        <h3>Approved applications</h3>
        <div className="chip-row">
          {driveableApps.map((app) => (
            <button
              key={app.app_id}
              type="button"
              className={`chip${selectedApps.includes(app.app_id) ? ' chip-on' : ''}`}
              title={`${app.name} - ${app.capability_status}: ${app.note}`}
              onClick={() => toggle(app.app_id, selectedApps, setSelectedApps)}
            >
              {app.name} <span className="muted">{app.capability_status}</span>
            </button>
          ))}
          {driveableApps.length === 0 ? (
            <span className="muted">no application with a reviewed adapter was detected</span>
          ) : null}
        </div>
        {adapterlessCount > 0 ? (
          <p className="muted">
            {adapterlessCount} other installed{' '}
            {adapterlessCount === 1 ? 'program has' : 'programs have'} no reviewed adapter and cannot be
            scoped.
          </p>
        ) : null}

        <h3>Approved operations</h3>
        <div className="chip-row">
          {CATEGORY_OPTIONS.map((category) => (
            <button
              key={category}
              type="button"
              className={`chip${selectedCategories.includes(category) ? ' chip-on' : ''}`}
              onClick={() => toggle(category, selectedCategories, setSelectedCategories)}
            >
              {category}
            </button>
          ))}
        </div>

        <h3>Adapters</h3>
        <ul className="list">
          {Object.entries(status?.adapters ?? {}).map(([name, info]) => (
            <li key={name}>
              <div className="row-head">
                <span>{name}</span>
                <span className="badge" data-s={info.available ? 'RUNNING' : 'BLOCKED'}>
                  {info.available ? 'available' : 'unavailable'}
                </span>
              </div>
              <div className="task-id">{info.detail}</div>
            </li>
          ))}
        </ul>

        {targets.length > 0 ? (
          <>
            <h3>Observable targets</h3>
            <ul className="list">
              {targets.map((target) => (
                <li key={target.target_id}>
                  <div className="row-head">
                    <span>{target.window_title ?? target.app_id}</span>
                    <span className="badge" data-s={target.foreground ? 'RUNNING' : 'BLOCKED'}>
                      {target.foreground ? 'foreground' : 'background'}
                    </span>
                  </div>
                  <div className="task-id">
                    {target.app_id} pid={target.pid ?? '-'} hwnd={target.hwnd ?? '-'} dpi={target.dpi_scale}
                  </div>
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </div>

      <div className="btn-row panel-actions" data-testid="control-actions">
        <button type="button" className="btn small primary" disabled={busy} onClick={startSession}>
          Start scoped session
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={stopSession}>
          Stop session
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={pauseSession}>
          Pause session
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={resumeSession}>
          Resume session
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={loadTargets}>
          List targets
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={captureWindow}>
          Capture window
        </button>
        <button type="button" className="btn small danger" disabled={busy} onClick={emergencyStop}>
          Emergency stop
        </button>
      </div>
    </section>
  );
}
