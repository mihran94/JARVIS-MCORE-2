import type { CoreState } from '../types';
import { ALL_STATES, UNAVAILABLE_STATES, formatTime } from '../derive';
import type { Mode } from '../design/placement';

interface TopBarProps {
  connected: boolean;
  wsOpen: boolean;
  provider: string | null;
  stopped: boolean;
  now: Date;
  mode: Mode;
  onToggleMode: () => void;
}

export function TopBar({ connected, wsOpen, provider, stopped, now, mode, onToggleMode }: TopBarProps) {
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
        <span className="phase-tag">Phase 1</span>
      </div>
      <div className="clock" aria-live="off">
        {now.toLocaleString(undefined, {
          weekday: 'short',
          year: 'numeric',
          month: 'short',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        })}
      </div>
      <div className="topbar-status">
        <span className="pill" data-state={connState}>
          {connText}
        </span>
        <span className="pill" data-state={provider ? 'warn' : 'unknown'}>
          {provider ? `Provider: ${provider} (no AI inference)` : 'Provider: unknown'}
        </span>
        <span className="pill" data-state={stopped ? 'danger' : 'ok'}>
          {stopped ? 'Execution: STOPPED' : 'Execution: enabled'}
        </span>
        <button
          type="button"
          className="btn"
          data-testid="mode-toggle"
          onClick={onToggleMode}
        >
          {mode === 'workspace' ? 'Compact corner' : 'Mission workspace'}
        </button>
      </div>
    </header>
  );
}

interface CorePanelProps {
  state: CoreState;
  detail: string;
}

export function CorePanel({ state, detail }: CorePanelProps) {
  return (
    <>
      <div className="core" data-state={state} role="img" aria-label={`Core state: ${state}`}>
        <div className="core-ring" />
        <div className="core-ring inner" />
        <div className="core-label">{state.toUpperCase()}</div>
      </div>
      <p className="core-detail">{detail}</p>
      <ul className="state-legend">
        {ALL_STATES.map((name) => {
          const available = !UNAVAILABLE_STATES.has(name);
          return (
            <li
              key={name}
              data-state={name}
              data-available={String(available)}
              data-active={String(name === state)}
              title={available ? '' : 'Not available in Phase 1: no microphone or live voice provider.'}
            >
              {name}
            </li>
          );
        })}
      </ul>
    </>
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
