import type { CoreState } from '../types';
import { ALL_STATES, UNAVAILABLE_STATES, formatTime } from '../derive';
import type { Centre } from '../design/look';
import { SettingsButton } from './SettingsDialog';
import { ArcCore } from './ArcCore';
import { ReactorCore } from './ReactorCore';

interface TopBarProps {
  geminiReady?: boolean;
  connected: boolean;
  wsOpen: boolean;
  provider: string | null;
  stopped: boolean;
  now: Date;
  onOpenSettings: () => void;
}

export function TopBar({ geminiReady = false, connected, wsOpen, provider, stopped, now, onOpenSettings }: TopBarProps) {
  const connState = connected ? 'ok' : 'danger';
  const connText = connected
    ? wsOpen
      ? 'Backend: online (live)'
      : 'Backend: online (polling)'
    : 'Backend: offline';

  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true" />
        <h1>JARVIS M-CORE 2.0</h1>
      </div>
      <div className="topbar-status">
        {geminiReady && <span className="pill" data-state="ok">Gemini: configured (Free tier)</span>}
        <span className="pill" data-state={connState}>
          {connText}
        </span>
        <span className="pill" data-state={provider ? 'warn' : 'unknown'}>
          {provider ? `Task planner: ${provider === 'mock' ? 'Mock (no AI inference)' : provider === 'ollama-local' ? 'Ollama (local)' : provider}` : 'Task planner: unknown'}
        </span>
        <span className="pill" data-state={stopped ? 'danger' : 'ok'}>
          {stopped ? 'Execution: STOPPED' : 'Execution: enabled'}
        </span>
      </div>
      <div className="header-tools">
        <time className="clock" dateTime={now.toISOString()} title={now.toLocaleString()}>
          {now.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })} · {now.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}
        </time>
        <SettingsButton onClick={onOpenSettings} />
      </div>
    </header>
  );
}

export function CoreLens({ state }: { state: CoreState }) {
  return (
    <div className="core" data-state={state} role="img" aria-label={`Core state: ${state}`}>
      <div className="core-ring" />
      <div className="core-ring inner" />
      <span className="core-orbit" aria-hidden="true" />
      <span className="core-meridian" aria-hidden="true" />
      <span className="core-platform" aria-hidden="true" />
      <svg className="core-monogram" viewBox="0 0 64 64" aria-hidden="true">
        <path className="core-prism" d="M32 5 54 18v28L32 59 10 46V18Z" />
        <path className="core-monogram-echo" d="M20 43V22l12 12 12-12v21" />
        <path className="core-monogram-letter" d="M20 43V22l12 12 12-12v21" />
      </svg>
    </div>
  );
}

interface CorePanelProps {
  state: CoreState;
  detail: string;
  voiceAvailable?: boolean;
  /** The machine's CPU load, straight from the backend. */
  cpu?: number | null;
  /** The machine's memory load, straight from the backend. */
  memory?: number | null;
  /** The live voice phase, when the microphone is open. */
  voicePhase?: CoreState | null;
  /** Which centrepiece to draw. */
  centre?: Centre;
}

export function CorePanel({
  state,
  detail,
  voiceAvailable = false,
  cpu = null,
  memory = null,
  voicePhase = null,
  centre = 'core',
}: CorePanelProps) {
  const figure =
    cpu === null || memory === null
      ? undefined
      : `CPU ${Math.round(cpu)}%  ·  MEM ${Math.round(memory)}%`;
  return (
    <div className="core-summary" data-state={state}>
      {centre === 'reactor' ? (
        <ReactorCore state={state} voicePhase={voicePhase} figure={figure} />
      ) : (
        <ArcCore state={state} cpu={cpu} memory={memory} voicePhase={voicePhase} />
      )}
      <div className="core-copy">
        <h2>Holographic Core</h2>
        <strong className="core-label" role="status" aria-atomic="true">{state.toUpperCase()}</strong>
        <p className="core-detail">{detail}</p>
      </div>
      <details className="disclosure core-states">
        <summary>Core states</summary>
        <ul className="state-legend">
          {ALL_STATES.map((name) => {
            const available = voiceAvailable || !UNAVAILABLE_STATES.has(name);
            return (
              <li
                key={name}
                data-state={name}
                data-available={String(available)}
                data-active={String(name === state)}
                title={available ? '' : 'Live voice is unavailable.'}
              >
                {name}
              </li>
            );
          })}
        </ul>
      </details>
    </div>
  );
}

interface NoticeProps {
  notice: { kind: 'ok' | 'warn' | 'error'; text: string } | null;
}

export function Notice({ notice }: NoticeProps) {
  if (!notice) return null;
  return (
    <div className="notice" data-kind={notice.kind} role="status" aria-live="polite">
      {notice.text}
    </div>
  );
}

export function Timestamp({ value }: { value: number | null }) {
  return <>{formatTime(value)}</>;
}
