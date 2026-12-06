import { useState } from 'react';

import type { CoreState, TaskSummary } from '../types';
import { CORNERS, type Corner } from '../design/placement';
import { LocalCamera } from './LocalCamera';

interface CompactCornerProps {
  corner: Corner;
  onCornerChange: (corner: Corner) => void;
  onExpand: () => void;
  state: CoreState;
  detail: string;
  stopped: boolean;
  busy: boolean;
  stopPending?: boolean;
  cameraEnabled?: boolean;
  task: TaskSummary | null;
  notice: { kind: 'ok' | 'warn' | 'error'; text: string } | null;
  onSubmit: (text: string) => void;
  onEmergencyStop: () => void;
}

const CORNER_LABEL: Record<Corner, string> = {
  'bottom-right': 'Bottom right',
  'bottom-left': 'Bottom left',
  'top-right': 'Top right',
  'top-left': 'Top left',
};

/**
 * The compact corner assistant.
 *
 * The same task and session state drives this and the full workspace, so a task
 * that is running in one is running in the other. Nothing here is allowed to imply
 * that the microphone is capturing: the microphone is not configured, and the panel
 * says so in words.
 */
export function CompactCorner({
  corner,
  onCornerChange,
  onExpand,
  state,
  detail,
  stopped,
  busy,
  stopPending = false,
  cameraEnabled = false,
  task,
  notice,
  onSubmit,
  onEmergencyStop,
}: CompactCornerProps) {
  const [value, setValue] = useState('');

  const taskLine = task
    ? `${task.goal} — ${task.status}`
    : 'No active task. Type a goal below.';

  return (
    <div
      className="compact-corner"
      data-corner={corner}
      data-state={state}
      data-testid="compact-corner"
      role="region"
      aria-label="JARVIS compact assistant"
    >
      <header className="compact-header">
        <div className="compact-head">
          <span className="brand-mark" aria-hidden="true" />
          <span className="compact-name">JARVIS M-CORE</span>
          <span className="pill" data-state={state === 'disconnected' ? 'danger' : 'ok'}>
            {state.toUpperCase()}
          </span>
        </div>

        <p className="compact-privacy">No audio captured — the microphone is not configured.</p>
      </header>
      <div className="compact-content" data-testid="compact-content">

        <p className="compact-task" data-testid="compact-task" aria-live="polite">
          {taskLine}
        </p>
        {detail !== taskLine ? <p className="compact-detail">{detail}</p> : null}

        {notice ? (
          <div className="notice" data-kind={notice.kind} role="status" aria-live="polite">
            {notice.text}
          </div>
        ) : null}

        <LocalCamera enabled={cameraEnabled && !stopped && !stopPending} />
        <div className="compact-actions">
          <button
            type="button"
            className="btn"
            disabled
            aria-disabled="true"
            title="No microphone is configured, so no audio is captured"
          >
            Mic: not configured
          </button>
          <button
            type="button"
            className="btn"
            disabled
            aria-disabled="true"
            title="Stop speaking needs a live voice provider"
          >
            Stop speaking: not configured
          </button>
      </div>
      <div className="compact-corners" role="group" aria-label="Assistant corner">
        {CORNERS.map((name) => (
          <button
            key={name}
            type="button"
            className="chip"
            aria-pressed={name === corner}
            onClick={() => onCornerChange(name)}
          >
            {CORNER_LABEL[name]}
          </button>
        ))}
      </div>
      </div>
      <footer className="compact-dock" data-testid="compact-dock">
        <form
          className="command compact-command"
          autoComplete="off"
          onSubmit={(event) => {
            event.preventDefault();
            if (busy || stopPending || !value.trim()) return;
            const text = value;
            setValue('');
            onSubmit(text);
          }}
        >
          <label className="visually-hidden" htmlFor="compact-command-input">
            Command or goal
          </label>
          <input
            id="compact-command-input"
            name="compact-command"
            type="text"
            maxLength={2000}
            value={value}
            onChange={(event) => setValue(event.target.value)}
            placeholder="Type a goal"
          />
          <button type="submit" className="btn primary" disabled={busy || stopPending || value.trim().length === 0}>
            Send
          </button>
        </form>

        <div className="compact-actions compact-essentials">
          {stopped ? (
            <span className="pill" data-state="danger">
              Execution stopped
            </span>
          ) : (
            <button
              type="button"
              className="btn danger"
              data-testid="compact-emergency-stop"
              disabled={stopPending}
              aria-busy={stopPending}
              onClick={onEmergencyStop}
            >
              {stopPending ? 'Stopping…' : 'Emergency stop'}
            </button>
          )}
          <button
            type="button"
            className="btn primary"
            data-testid="compact-expand"
            onClick={onExpand}
          >
            Open workspace
          </button>
        </div>

      </footer>
    </div>
  );
}
