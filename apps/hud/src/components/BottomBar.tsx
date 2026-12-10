import { useEffect, useRef, useState } from 'react';

import { VoicePanel } from './VoicePanel';

interface BottomBarProps {
  stopped: boolean;
  showFullscreen?: boolean;
  busy: boolean;
  stopPending?: boolean;
  canCancelTask: boolean;
  audioDockRef?: (element: HTMLDivElement | null) => void;
  onAttachments?: () => void;
  onAttachmentDrop?: (files: File[]) => void;
  attachmentCount?: number;
  attachmentsArmed?: boolean;
  geminiReady?: boolean;
  chatMode?: boolean;
  onChatMode?: (enabled: boolean) => void;
  draftValue?: string;
  onDraftChange?: (text: string) => void;
  onSubmit: (text: string) => void;
  onStop: () => void;
  onResume: () => void;
  onCancelTask: () => void;
}

export function BottomBar({
  stopped,
  showFullscreen = true,
  busy,
  stopPending = false,
  canCancelTask,
  audioDockRef,
  onAttachments,
  onAttachmentDrop,
  attachmentCount = 0,
  attachmentsArmed = false,
  geminiReady = false,
  chatMode = false,
  onChatMode,
  draftValue,
  onDraftChange,
  onSubmit,
  onStop,
  onResume,
  onCancelTask,
}: BottomBarProps) {
  const [localValue, setLocalValue] = useState('');
  const value = draftValue ?? localValue;
  const setValue = onDraftChange ?? setLocalValue;
  const [voiceOpen, setVoiceOpen] = useState(false);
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
      {onAttachments && <button type="button" className={'btn' + (onAttachmentDrop ? ' command-file-drop' : '')}
        onClick={onAttachments}
        onDragOver={event => {
          if (onAttachmentDrop && event.dataTransfer.types.includes('Files')) {
            event.preventDefault();
            event.dataTransfer.dropEffect = 'copy';
          }
        }}
        onDrop={event => {
          if (!onAttachmentDrop) return;
          event.preventDefault();
          const files = Array.from(event.dataTransfer.files).slice(0, 500);
          if (files.length) onAttachmentDrop(files);
        }}
      >{attachmentCount ? 'Attach (' + attachmentCount + ')' : 'Attach'}
        {onAttachmentDrop && <span className="muted" aria-hidden="true">Drop text files or click to choose</span>}
      </button>}
      {voiceOpen ? <VoicePanel /> : null}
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
        <select className="chat-mode" aria-label="Command mode" value={chatMode ? 'chat' : 'task'}
          onChange={(event) => onChatMode?.(event.target.value === 'chat')}>
          <option value="chat" disabled={!geminiReady && !chatMode}>Gemini Chat{!geminiReady ? " (unavailable)" : ""}</option><option value="task">Task</option>
        </select>
        <button type="submit" className="btn primary" disabled={busy || value.trim().length === 0}>
          {attachmentsArmed && geminiReady && chatMode ? 'Send with files' : 'Send'}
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

      <div className="dock-tools">
        <div className="audio-dock" ref={audioDockRef} role="group" aria-label="Audio controls" />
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

        {showFullscreen && <button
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
        </button>}
        {stopped ? (
          <button type="button" className="btn primary execution-toggle" disabled={busy} onClick={onResume}>
            Resume execution
          </button>
        ) : (
          <button type="button" className="btn danger execution-toggle" disabled={stopPending} aria-busy={stopPending} onClick={onStop}>
            {stopPending ? 'Stopping…' : 'Emergency stop'}
          </button>
        )}
      </div>
    </footer>
  );
}
