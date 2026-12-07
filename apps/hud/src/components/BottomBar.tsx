import { useEffect, useRef, useState } from 'react';

import type { Capabilities, StatusResponse } from '../types';
import { formatBytes } from '../derive';
import { ProviderSettings } from './ProviderSettings';
import { VoicePanel } from './VoicePanel';

interface BottomBarProps {
  stopped: boolean;
  busy: boolean;
  stopPending?: boolean;
  canCancelTask: boolean;
  onSubmit: (text: string) => void;
  onStop: () => void;
  onResume: () => void;
  onCancelTask: () => void;
  onOpenSettings: () => void;
}

export function BottomBar({
  stopped,
  busy,
  stopPending = false,
  canCancelTask,
  onSubmit,
  onStop,
  onResume,
  onCancelTask,
  onOpenSettings,
}: BottomBarProps) {
  const [value, setValue] = useState('');
  const [voiceOpen, setVoiceOpen] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const footerRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const footer = footerRef.current;
    if (!footer) return;
    const style = document.documentElement.style;
    const previous = style.getPropertyValue('--bottombar-offset');
    const measure = () => {
      const height = footer.getBoundingClientRect().height;
      if (height > 0) style.setProperty('--bottombar-offset', `${height}px`);
    };
    measure();
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure);
    observer?.observe(footer);
    window.addEventListener('resize', measure);
    return () => {
      observer?.disconnect();
      window.removeEventListener('resize', measure);
      if (previous) style.setProperty('--bottombar-offset', previous);
      else style.removeProperty('--bottombar-offset');
    };
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && document.activeElement === document.body) {
        inputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return (
    <footer className="bottombar" ref={footerRef}>
      {/* The voice panel opens above the command line, so it never covers the
          command bar and the footer keeps its own measured height. */}
      {voiceOpen ? <VoicePanel /> : null}

      {/* The microphone is still not configured, so the button still says so.
          The voice panel beside it is a typed turn: it never claims a microphone. */}
      <button
        type="button"
        className="btn"
        disabled
        aria-disabled="true"
        title="Microphone is not configured in Phase 1"
      >
        Mic: not configured
      </button>
      <button
        type="button"
        className="btn"
        disabled
        aria-disabled="true"
        title="Stopping speech needs a live voice provider; nothing is being spoken"
      >
        Stop speaking: not configured
      </button>

      <button
        type="button"
        className="btn"
        data-testid="cancel-task"
        disabled={busy || !canCancelTask}
        title={canCancelTask ? 'Cancel the selected task' : 'Select a task to cancel it'}
        onClick={onCancelTask}
      >
        Cancel task
      </button>

      {stopped ? (
        <button type="button" className="btn primary" disabled={busy} onClick={onResume}>
          Resume execution
        </button>
      ) : (
        <button type="button" className="btn danger" disabled={stopPending} aria-busy={stopPending} onClick={onStop}>
          {stopPending ? 'Stopping…' : 'Emergency stop'}
        </button>
      )}

      <form
        className="command"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          const text = value;
          setValue('');
          onSubmit(text);
        }}
      >
        <label className="visually-hidden" htmlFor="command-input">
          Command or goal
        </label>
        <input
          id="command-input"
          ref={inputRef}
          name="command"
          type="text"
          maxLength={2000}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="Type a goal, e.g. check my PC and create a system report"
        />
        <button type="submit" className="btn primary" disabled={busy || value.trim().length === 0}>
          Send
        </button>
        {/* The voice toggle lives inside the command row on purpose: one more
            button in the bar itself pushed the last one onto a second line and
            made the bar taller than the dialog clears it. */}
        <button
          type="button"
          className={voiceOpen ? 'btn primary' : 'btn'}
          aria-expanded={voiceOpen}
          aria-controls="voice-panel"
          data-testid="voice-toggle"
          onClick={() => setVoiceOpen((open) => !open)}
          title="The voice agent: a typed turn, the wake gate and the spoken answer"
        >
          Voice
        </button>
      </form>

      <button
        type="button"
        className="btn"
        disabled
        aria-disabled="true"
        title="File staging is not configured yet; a dropped file is never read or uploaded"
      >
        Stage files: not configured
      </button>
      <button type="button" className="btn" onClick={onOpenSettings}>
        Settings
      </button>
      <button
        type="button"
        className="btn"
        onClick={() => {
          if (document.fullscreenElement) {
            void document.exitFullscreen();
          } else {
            void document.documentElement.requestFullscreen().catch(() => undefined);
          }
        }}
      >
        Fullscreen
      </button>
    </footer>
  );
}

interface SettingsDialogProps {
  open: boolean;
  capabilities: Capabilities | null;
  status: StatusResponse | null;
  onClose: () => void;
  onNotice: (kind: 'ok' | 'warn' | 'error', text: string) => void;
}

export function SettingsDialog({
  open,
  capabilities,
  status,
  onClose,
  onNotice,
}: SettingsDialogProps) {
  if (!open) return null;
  const limits = capabilities?.limits;

  return (
    <dialog open className="settings-dialog">
      <h2>Settings</h2>
      <h3>Providers, credentials and spending</h3>
      <p className="muted">
        A credential is stored on this machine and is never shown again. The check is local,
        so it never calls the provider. A provider stays blocked until the credential is
        there, the owner has enabled it and the spending cap allows it.
      </p>
      <ProviderSettings onNotice={onNotice} />

      <dl className="metrics compact">
        <div>
          <dt>Phase</dt>
          <dd>{capabilities?.phase ?? '--'}</dd>
        </div>
        <div>
          <dt>Profile</dt>
          <dd>{capabilities?.profile ?? '--'}</dd>
        </div>
        <div>
          <dt>Locales</dt>
          <dd>{capabilities?.locales.join(', ') ?? '--'}</dd>
        </div>
        <div>
          <dt>Max actions / task</dt>
          <dd>{limits?.max_actions ?? '--'}</dd>
        </div>
        <div>
          <dt>Max tool calls / task</dt>
          <dd>{limits?.max_tool_calls ?? '--'}</dd>
        </div>
        <div>
          <dt>Max runtime / task</dt>
          <dd>{limits ? `${limits.max_runtime_seconds} s` : '--'}</dd>
        </div>
        <div>
          <dt>Max cost / task</dt>
          <dd>{limits?.max_cost ?? '--'}</dd>
        </div>
        <div>
          <dt>Max output</dt>
          <dd>{limits ? formatBytes(limits.max_output_bytes) : '--'}</dd>
        </div>
        <div>
          <dt>Workspace</dt>
          <dd>{status?.workspace ?? '-'}</dd>
        </div>
      </dl>

      <h3>Registered tools</h3>
      <ul className="list">
        {(capabilities?.tools ?? []).map((tool) => (
          <li key={tool.tool_id}>
            <div className="row-head">
              <span>
                {tool.tool_id} v{tool.version}
              </span>
              <span className="badge" data-s="RUNNING">
                {tool.risk}
              </span>
            </div>
            <div className="muted">{tool.title}</div>
            <div className="task-id">effects: {tool.effects.join(', ')}</div>
          </li>
        ))}
      </ul>

      <h3>Not configured in Phase 1</h3>
      <ul className="list">
        {(capabilities?.not_configured ?? []).map((name) => (
          <li key={name} className="muted">
            {name}
          </li>
        ))}
      </ul>

      <div className="btn-row">
        <button type="button" className="btn primary" onClick={onClose}>
          Close
        </button>
      </div>
    </dialog>
  );
}
