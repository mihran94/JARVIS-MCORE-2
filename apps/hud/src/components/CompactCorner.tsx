import { useState } from 'react';

import type { CoreState, TaskSummary } from '../types';
import { CORNERS, type Corner } from '../design/placement';
import { OVERLAY_FRAME_CLASS, overlayFrameAttribute } from '../design/overlay';
import { LocalDevices } from './LocalDevices';
import { ChatTranscript, type ChatTurn } from './ChatTranscript';
import { CoreLens } from './TopBar';
import { SettingsButton } from './SettingsDialog';

interface CompactCornerProps {
  corner: Corner;
  onCornerChange: (corner: Corner) => void;
  onExpand: () => void;
  onOpenVoice: () => void;
  turns: ChatTurn[];
  onOpenSettings: () => void;
  state: CoreState;
  detail: string;
  stopped: boolean;
  busy: boolean;
  stopPending?: boolean;
  cameraEnabled?: boolean;
  task: TaskSummary | null;
  notice: { kind: 'ok' | 'warn' | 'error'; text: string } | null;
  geminiReady?: boolean;
  chatMode?: boolean;
  onChatMode?: (enabled: boolean) => void;
  onSubmit: (text: string) => void;
  onEmergencyStop: () => void;
}

const CORNER_LABEL: Record<Corner, string> = {
  'bottom-right': 'Bottom right',
  'bottom-left': 'Bottom left',
  'top-right': 'Top right',
  'top-left': 'Top left',
};

export function CompactCorner({
  corner,
  onCornerChange,
  onExpand,
  onOpenSettings,
  onOpenVoice,
  turns,
  state,
  detail,
  stopped,
  busy,
  stopPending = false,
  cameraEnabled = false,
  task,
  notice,
  geminiReady = false,
  chatMode = false,
  onChatMode,
  onSubmit,
  onEmergencyStop,
}: CompactCornerProps) {
  const [value, setValue] = useState('');

  const taskLine = task
    ? `${task.goal} — ${task.status}`
    : 'No active task. Type a goal below.';

  return (
    <div
      className={`compact-corner ${OVERLAY_FRAME_CLASS}`}
      {...overlayFrameAttribute()}
      data-corner={corner}
      data-state={state}
      data-testid="compact-corner"
      role="region"
      aria-label="JARVIS compact assistant"
    >
      <header className="compact-header">
        <div className="compact-head">
          <CoreLens state={state} />
          <span className="compact-name">JARVIS M-CORE</span>
          <span className="pill" data-state={stopped || state === 'paused' || state === 'disconnected' ? 'danger' : 'ok'}>
            {state.toUpperCase()}
          </span>
          <SettingsButton onClick={onOpenSettings} />
        </div>

        <p className="compact-privacy">No audio captured outside your explicit local microphone check.</p>
      </header>
      <div className="compact-content" data-testid="compact-content">
        <ChatTranscript turns={turns} />
        <p className="compact-task" data-testid="compact-task" aria-live="polite">
          {taskLine}
        </p>
        {detail !== taskLine ? <p className="compact-detail">{detail}</p> : null}

        {notice ? (
          <div className="notice" data-kind={notice.kind} role="status" aria-live="polite">
            {notice.text}
          </div>
        ) : null}

        <LocalDevices enabled={cameraEnabled && !stopped && !stopPending} />
        <div className="corner-picker">
          <h2>Assistant corner</h2>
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
            placeholder="Message JARVIS"
          />
        {geminiReady && <select className="chat-mode" aria-label="Command mode" value={chatMode ? 'chat' : 'task'}
          onChange={(event) => onChatMode?.(event.target.value === 'chat')}>
          <option value="chat">Gemini Chat</option><option value="task">Task</option>
        </select>}
          <button type="button" className="btn voice-trigger" aria-haspopup="dialog" onClick={onOpenVoice}>Voice</button>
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
