import { useCallback, useEffect, useRef, useState } from 'react';

import { api, HudError } from '../api';
import type { ControlApp, ControlStatus, ControlTarget, TaskView } from '../types';
import { parsePublicWebSearch, type PublicWebSearch } from '../publicWebSearch';

const CATEGORY_OPTIONS = ['pointer', 'keyboard', 'text', 'clipboard', 'window'];

interface ControlPanelProps {
  mode?: 'general' | 'desktop' | 'browser';
  executionBlocked?: boolean;
  searchPreview?: PublicWebSearch | null;
  onDismissSearch?: () => void;
  onReviewTask?: (task: TaskView) => void;
  onNotice: (kind: 'ok' | 'warn' | 'error', text: string) => void;
}

export function ControlPanel({ onNotice, executionBlocked = false, mode = 'general',
  searchPreview, onDismissSearch, onReviewTask }: ControlPanelProps) {
  const [status, setStatus] = useState<ControlStatus | null>(null);
  const [apps, setApps] = useState<ControlApp[]>([]);
  const [targets, setTargets] = useState<ControlTarget[]>([]);
  const [selectedApps, setSelectedApps] = useState<string[]>([]);
  const [allowFlow, setAllowFlow] = useState(false);
  const [allowPublicSearch, setAllowPublicSearch] = useState(false);
  const proposalInFlight = useRef(false);
  const [selectedCategories, setSelectedCategories] = useState<string[]>(['pointer', 'keyboard', 'text']);
  const [busy, setBusy] = useState(false);
  const [adapterId, setAdapterId] = useState(mode === 'desktop' ? 'windows' : mode === 'browser' ? 'browser.chrome' : 'simulator');
  const [observation, setObservation] = useState<string | null>(null);
  const [stopping, setStopping] = useState(false);
  const observationGeneration = useRef(0);
  useEffect(() => () => { observationGeneration.current += 1; }, []);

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
  }, [refresh, executionBlocked]);

  useEffect(() => {
    if (executionBlocked) {
      observationGeneration.current += 1;
      setObservation(null);
      setTargets([]);
    }
  }, [executionBlocked]);

  const session = status?.session ?? null;
  const blocked = executionBlocked || stopping;
  const active = !blocked && status?.controller_on === true;
  const adapterReady = mode === 'general' || status?.adapters[adapterId]?.available === true;
  const adapterEntries = Object.entries(status?.adapters ?? {}).filter(([name]) => mode === 'general' || (mode === 'desktop' ? name === 'windows' : name.startsWith('browser.')));

  const browserApp = ({ 'browser.chrome': 'chrome', 'browser.chromium': 'chromium',
    'browser.msedge': 'edge', 'browser.firefox': 'firefox' } as Record<string, string>)[adapterId];
  const searchOrigin = 'https://duckduckgo.com';
  const searchReady = !!(mode === 'browser' && active && adapterReady && browserApp &&
    session?.allowed_apps.includes(browserApp) && session.allowed_origins.includes(searchOrigin) &&
    session.allowed_categories.includes('pointer') && session.expires_at * 1000 > Date.now());

  async function prepareSearch() {
    if (!searchReady || !browserApp || !searchPreview || !onReviewTask || busy || proposalInFlight.current) return;
    const parsed = parsePublicWebSearch('/search ' + searchPreview.query);
    if (parsed?.kind !== 'preview' || parsed.preview.url !== searchPreview.url) {
      onNotice('warn', 'The public search preview changed. Prepare it again in chat.');
      return;
    }
    const generation = observationGeneration.current;
    proposalInFlight.current = true;
    setBusy(true);
    try {
      // The adapter only accepts an isolated blank context, or returns a
      // refusal for ambiguous/existing pages. This sends a task, not a Run.
      const target: ControlTarget = {
        target_id: 'public-search-' + crypto.randomUUID(), app_id: browserApp, kind: 'tab',
        url: 'about:blank', pid: null, hwnd: null, window_title: null, process_name: null,
        geometry: null, dpi_scale: 1, foreground: true, selector: null,
      };
      const review = await api.requestBrowserNavigation(adapterId, target, parsed.preview.url);
      if (observationGeneration.current !== generation) return;
      if (!review?.task?.task_id) {
        onNotice('warn', 'No task was returned. Check Tasks before retrying.');
        return;
      }
      onReviewTask(review);
      onDismissSearch?.();
      onNotice(review.task.status === 'BLOCKED' ? 'warn' : 'ok',
        review.task.status === 'BLOCKED'
          ? 'The browser proposal was blocked. See Tasks for the reason.'
          : 'Nothing opened. Review the browser task and run it only if the destination is correct.');
    } catch {
      if (observationGeneration.current === generation) {
        onNotice('warn', 'Browser proposal not confirmed. Check Tasks before retrying.');
      }
    } finally {
      proposalInFlight.current = false;
      setBusy(false);
    }
  }

  const startSession = async () => {
    if (!adapterReady || blocked) return;
    setBusy(true);
    try {
      await api.startControlSession({
        allowed_apps: selectedApps,
        allowed_origins: [
          ...(selectedApps.includes('chrome') && allowFlow ? ['https://flow.google.com'] : []),
          ...(mode === 'browser' && allowPublicSearch && browserApp && selectedApps.includes(browserApp) ? [searchOrigin] : []),
        ],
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
    observationGeneration.current += 1;
    setObservation(null);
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

  const emergencyStop = async () => {
    setStopping(true);
    observationGeneration.current += 1;
    setObservation(null);
    setTargets([]);
    try {
      await api.controlEmergencyStop();
      onNotice('error', 'Control emergency stop: the session ended and held input was released.');
      await refresh();
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Control emergency stop failed');
    } finally {
      setStopping(false);
    }
  };

  const pauseSession = async () => {
    setBusy(true);
    observationGeneration.current += 1;
    setObservation(null);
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
    if (!adapterReady) return;
    try {
      const result = await api.controlTargets(adapterId);
      setTargets(result.targets);
      if (result.targets.length === 0) {
        onNotice('warn', 'No observable targets were reported by this adapter.');
      }
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Could not list targets');
    }
  };

  const observe = async (target: ControlTarget, operation: 'inspect' | 'tree' | 'capture' | 'ocr') => {
    setBusy(true);
    setObservation(null);
    const generation = ++observationGeneration.current;
    try {
      const response = await api.engineObserve(adapterId, target, operation);
      if (observationGeneration.current === generation) setObservation(JSON.stringify(response.result, null, 2));
    } catch (error) {
      onNotice('error', error instanceof Error ? error.message : 'Window observation was refused');
    } finally { setBusy(false); }
  };

  const toggle = (value: string, list: string[], setter: (next: string[]) => void) => {
    setter(list.includes(value) ? list.filter((item) => item !== value) : [...list, value]);
  };

  // Only applications with a reviewed adapter can be scoped: a session that named an
  // application with no adapter would authorise nothing. The rest of the inventory stays
  // available through /api/control/apps, but it is not an approval choice.
  const driveableApps = apps.filter((app) => app.installed && app.adapter_available && (mode !== 'browser' || ['chrome', 'chromium', 'edge', 'firefox'].includes(app.app_id)));
  const adapterlessCount = apps.filter((app) => app.installed && !app.adapter_available).length;

  return (
    <section className="panel block panel-pinned" aria-label={mode === 'browser' ? 'Browser control' : 'Computer control'}>
      {/* Everything that may grow lives in one scroll area. The action row below is a
          sibling, not a child, so its sticky offset resolves against the page and it stays
          reachable without scrolling the panel. */}
      <div className="panel-scroll">
        <h2>{mode === 'browser' ? 'Browser / Chrome' : 'Computer control'}</h2>
        {mode !== 'general' && !adapterReady && <p className="not-configured">{status ? status.adapters[adapterId]?.detail ?? 'Adapter not available on this PC.' : 'Checking adapter availability…'}</p>}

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

        {selectedApps.includes('chrome') && <label>
          <input type="checkbox" checked={allowFlow} onChange={(event) => setAllowFlow(event.target.checked)} />
          Allow the Google Flow origin
        </label>}

        {mode === 'browser' && browserApp && selectedApps.includes(browserApp) && <label>
          <input type="checkbox" checked={allowPublicSearch} disabled={busy || blocked}
            onChange={(event) => setAllowPublicSearch(event.target.checked)} />
          Allow the public DuckDuckGo origin for the selected browser
        </label>}
        {mode === 'browser' && searchPreview && <section className="notice" aria-label="Isolated public search review">
          <strong>Isolated public search</strong>
          <p>Query: <bdi>{searchPreview.query}</bdi></p>
          <p>Destination: <bdi>{searchPreview.url}</bdi></p>
          <p>A task uses the selected isolated browser and never uses your signed-in profile. The query goes to DuckDuckGo only when the task runs.</p>
          {!searchReady && <p>Start a scoped session for the selected browser with Pointer and the DuckDuckGo origin.</p>}
          <button type="button" className="btn small" disabled={!searchReady || busy || !onReviewTask}
            onClick={() => void prepareSearch()}>Prepare navigation task</button>
          <button type="button" className="btn small" disabled={busy} onClick={onDismissSearch}>Clear search</button>
        </section>}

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
        <label>Computer Use adapter <select aria-label="Computer Use adapter" value={adapterId}
          disabled={busy} onChange={event => { observationGeneration.current += 1; setAdapterId(event.target.value); setAllowPublicSearch(false); setTargets([]); setObservation(null); }}>
          {!adapterEntries.some(([name]) => name === adapterId) && <option value={adapterId}>{adapterId}</option>}
          {adapterEntries.map(([name]) => <option key={name} value={name}>{name}</option>)}
        </select></label>
        <p className="muted">{mode === 'browser' ? 'Uses a separate browser profile. Navigation and actions depend on an approved site and session.' : 'Inspection of a window needs an active session with window permission. Nothing is sent to Gemini.'}</p>
        <ul className="list">
          {adapterEntries.map(([name, info]) => (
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
                  <div className="btn-row">
                    {(['inspect', 'tree', 'capture', 'ocr'] as const).map(operation =>
                      <button key={operation} type="button" className="btn small" disabled={busy || !active || !adapterReady}
                        onClick={() => void observe(target, operation)}>{operation === 'capture' ? 'WGC capture' : operation === 'tree' ? 'UIA tree' : operation === 'ocr' ? 'Local OCR' : 'Inspect'}</button>)}
                  </div>
                </li>
              ))}
            </ul>
          </>
        ) : null}
        {active && observation && <pre aria-label="Computer Use observation" style={{whiteSpace:'pre-wrap', overflowWrap:'anywhere'}}>{observation}</pre>}
      </div>

      <div className="btn-row panel-actions" data-testid="control-actions">
        <button type="button" className="btn small primary" disabled={busy || blocked || !adapterReady} onClick={startSession}>
          Start scoped session
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={stopSession}>
          Stop session
        </button>
        <button type="button" className="btn small" disabled={busy} onClick={pauseSession}>
          Pause session
        </button>
        <button type="button" className="btn small" disabled={busy || blocked} onClick={resumeSession}>
          Resume session
        </button>
        <button type="button" className="btn small" disabled={busy || blocked || !adapterReady} onClick={loadTargets}>
          List targets
        </button>
        <button type="button" className="btn small danger" disabled={stopping} onClick={emergencyStop}>
          Emergency stop
        </button>
      </div>
    </section>
  );
}
