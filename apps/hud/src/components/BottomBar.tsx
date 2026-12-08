import { useEffect, useRef, useState } from 'react';

interface BottomBarProps {
  stopped: boolean;
  busy: boolean;
  stopPending?: boolean;
  canCancelTask: boolean;
  audioDockRef?: (element: HTMLDivElement | null) => void;
  onAttachments?: () => void;
  attachmentCount?: number;
  attachmentsArmed?: boolean;
  geminiReady?: boolean;
  chatMode?: boolean;
  onChatMode?: (enabled: boolean) => void;
  /** Whether the assistant is shown in the corner or in the workspace. */
  mode?: 'workspace' | 'corner';
  onToggleMode?: () => void;
  onSubmit: (text: string) => void;
  onStop: () => void;
  onResume: () => void;
  onCancelTask: () => void;
}

export function BottomBar({
  stopped,
  busy,
  stopPending = false,
  canCancelTask,
  audioDockRef,
  onAttachments,
  attachmentCount = 0,
  attachmentsArmed = false,
  geminiReady = false,
  chatMode = false,
  onChatMode,
  mode = 'workspace',
  onToggleMode,
  onSubmit,
  onStop,
  onResume,
  onCancelTask,
}: BottomBarProps) {
  const [value, setValue] = useState('');
  const inputRef = useRef<HTMLTextAreaElement>(null);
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
    <footer className="bottombar" ref={footerRef} aria-labelledby="command-title">
      <h2 id="command-title">Command</h2>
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
        <textarea
          id="command-input"
          ref={inputRef}
          name="command"
          rows={2}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && event.nativeEvent.keyCode !== 229) {
              event.preventDefault();
              if (!busy && value.trim()) event.currentTarget.form?.requestSubmit();
            }
          }}
          maxLength={2000}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="Message JARVIS"
        />
        {geminiReady && <select className="chat-mode" aria-label="Command mode" value={chatMode ? 'chat' : 'task'}
          onChange={(event) => onChatMode?.(event.target.value === 'chat')}>
          <option value="chat">Gemini Chat</option><option value="task">Task</option>
        </select>}
        <button type="submit" className="btn primary" disabled={busy || value.trim().length === 0}>
          {attachmentsArmed && geminiReady && chatMode ? 'Send with files' : 'Send'}
        </button>
      </form>

      <div className="dock-tools">
        <div className="audio-dock" ref={audioDockRef} role="group" aria-label="Audio controls" />
        {onAttachments && <button type="button" className="btn" onClick={onAttachments}>
          {attachmentCount ? `Attach (${attachmentCount})` : 'Attach'}
        </button>}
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
        {onToggleMode && (
          <button
            type="button"
            className="btn mode-toggle"
            data-testid="mode-toggle"
            aria-pressed={mode === 'corner'}
            title={mode === 'corner'
              ? 'Show the assistant in the workspace'
              : 'Show the assistant in the corner'}
            onClick={onToggleMode}
          >
            {mode === 'corner' ? 'Workspace' : 'Corner'}
          </button>
        )}
      </div>

      {stopped ? (
        <button type="button" className="btn primary" disabled={busy} onClick={onResume}>
          Resume execution
        </button>
      ) : (
        <button type="button" className="btn danger" disabled={stopPending} aria-busy={stopPending} onClick={onStop}>
          {stopPending ? 'Stopping…' : 'Emergency stop'}
        </button>
      )}
    </footer>
  );
}
