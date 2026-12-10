import { useLayoutEffect, useRef, useState, type ReactNode } from 'react';

import { formatBytes } from '../derive';
import { OVERLAY_FRAME_CLASS, overlayFrameAttribute } from '../design/overlay';
import type { Look } from '../design/look';
import type { Capabilities, StatusResponse } from '../types';
import { LookSettings } from './LookSettings';
import { PluginsPanel } from './PluginsPanel';
import { ProviderSettings } from './ProviderSettings';
import { VoiceSettings } from './VoiceSettings';
import { BusinessDrafts, MediaHandoffs, SavedProjects } from './Workbench';
import { MemoryNotes } from './MemoryNotes';

const SECTIONS = [
  { id: 'providers', label: 'AI providers' },
  { id: 'voice', label: 'Voice & devices' },
  { id: 'workspace', label: 'Workspace' },
  { id: 'plugins', label: 'Plugins' },
  { id: 'look', label: 'Appearance' },
  { id: 'memory', label: 'Memory' },
  { id: 'attachments', label: 'Files & folders' },
  { id: 'limits', label: 'System & limits' },
  { id: 'projects', label: 'Saved projects' },
  { id: 'media', label: 'Video editors' },
  { id: 'business', label: 'Business drafts' },
] as const;

type Section = (typeof SECTIONS)[number]['id'];
type NoticeValue = { kind: 'ok' | 'warn' | 'error'; text: string };

interface SettingsDialogProps {
  initialSection?: Section;
  attachmentPanel?: ReactNode;
  memoryDraft?: string;
  memoryQuery?: string;
  devicesEnabled?: boolean;
  onStageLocalTranscript?: (text: string) => string | null;
  showToolReport?: boolean;
  voiceControlsRef?: (element: HTMLDivElement | null) => void;
  localNightSettings?: ReactNode;
  look: Look;
  prefersReducedMotion: boolean;
  onLookChange?: (look: Look) => void;
  children?: ReactNode;
  capabilities: Capabilities | null;
  status: StatusResponse | null;
  stopPending: boolean;
  onClose: () => void;
  onReviewTask?: (id: string) => void;
  onResetHud?: () => void;
  onFullscreen?: () => void;
  onOpenComputerUse?: () => void;
  onStop: () => void;
}

export function SettingsButton({ onClick }: { onClick: () => void }) {
  return (
    <button className="btn settings-trigger" type="button" aria-haspopup="dialog" onClick={onClick}>
      <span className="settings-mark" aria-hidden="true" />
      Settings
    </button>
  );
}

export function SettingsDialog({ capabilities, status, stopPending, onClose, onResetHud, onFullscreen, onStop, onReviewTask,
  initialSection = 'providers', memoryDraft, memoryQuery, attachmentPanel, devicesEnabled = false, voiceControlsRef, onStageLocalTranscript, localNightSettings,
  showToolReport = true, look, prefersReducedMotion, onLookChange, onOpenComputerUse, children }: SettingsDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const [section, setSection] = useState<Section>(initialSection);
  const [notice, setNotice] = useState<NoticeValue | null>(null);
  const limits = capabilities?.limits;

  useLayoutEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  return (
    <dialog
      className={`settings-dialog ${OVERLAY_FRAME_CLASS}`}
      {...overlayFrameAttribute()}
      ref={dialog}
      aria-labelledby="settings-title"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <div className="settings-shell">
        <header className="settings-header">
          <h2 id="settings-title">Settings</h2>
          <div className="settings-header-actions">
            <button type="button" className="btn" onClick={onClose}>Close</button>
          </div>
        </header>
        <div className="settings-layout">
          <nav className="settings-nav" aria-label="Settings sections">
            {SECTIONS.map(({ id, label }) => (
              <button key={id} type="button" className="btn" aria-current={section === id ? 'true' : undefined}
                onClick={() => {
                  setSection(id);
                  if (content.current) content.current.scrollTop = 0;
                }}
              >
                {label}
              </button>
            ))}
          </nav>
          <div className="settings-content" ref={content}>
            {notice && <div className="notice" data-kind={notice.kind} role="status">{notice.text}</div>}
            <div hidden={section !== 'workspace'} className="settings-workspace">{children}</div>
            {section === 'workspace' && showToolReport && <section className="provider-row" aria-labelledby="tool-report-title">
              <h3 id="tool-report-title">Tool report</h3>
              <p>See what JARVIS can use. Copying the report never runs a tool or sends anything.</p>
              <button type="button" className="btn small" disabled={!capabilities} onClick={async () => {
                if (!capabilities) return;
                const line = (value: string) => value.replace(/[\x00-\x1f\x7f]/g, ' ').slice(0, 170);
                const report = ['JARVIS tool report', ...capabilities.tools.map(tool =>
                  [tool.tool_id, tool.title, tool.risk, tool.effects.join(', ')].map(line).join(' | '))].join('\n');
                try {
                  await navigator.clipboard.writeText(report);
                  setNotice({ kind: 'ok', text: 'Tool report copied to your clipboard.' });
                } catch { setNotice({ kind: 'warn', text: 'Clipboard unavailable. Open Registered tools to read the report.' }); }
              }}>Copy tool report</button>
              <details><summary>Registered tools ({capabilities?.tools.length ?? '—'})</summary>
                {capabilities ? <ul className="list">{capabilities.tools.map(tool => (
                  <li key={tool.tool_id}><strong>{tool.title}</strong><div className="muted">{tool.tool_id} · {tool.risk} · {tool.effects.join(', ')}</div></li>
                ))}</ul> : <p>Tool information unavailable.</p>}
              </details>
            </section>}
            {section === 'voice' && <><VoiceSettings enabled={devicesEnabled} onStageLocalTranscript={onStageLocalTranscript} />{localNightSettings}</>}
            {section === 'plugins' && <PluginsPanel stopped={status?.stopped !== false || stopPending}
              onOpenComputerUse={() => {
                onOpenComputerUse?.();
                setSection('workspace');
                if (content.current) content.current.scrollTop = 0;
              }} />}
            {section === 'look' && (
              <>
                <LookSettings look={look} prefersReducedMotion={prefersReducedMotion}
                  onChange={(next) => onLookChange?.(next)} />
                <div className="btn-row" role="group" aria-label="Window controls">
                  {onFullscreen && <button type="button" className="btn small" onClick={onFullscreen}>Toggle fullscreen</button>}
                  {onResetHud && <button type="button" className="btn small" onClick={onResetHud}>Reset HUD</button>}
                </div>
              </>
            )}
            {section === 'memory' && <MemoryNotes initialDraft={memoryDraft} initialQuery={memoryQuery} />}
            {section === 'attachments' && attachmentPanel}
            {section === 'projects' && <SavedProjects onReviewTask={onReviewTask} stopped={status?.stopped === true || stopPending} />}
            {section === 'media' && <>
              <div ref={voiceControlsRef} className="btn-row" />
              <MediaHandoffs stopped={status?.stopped === true || stopPending} onReviewTask={onReviewTask} />
            </>}
            {section === 'business' && <BusinessDrafts />}
            <section hidden={section !== 'providers'} aria-labelledby="settings-providers">
              <h3 id="settings-providers">AI providers</h3>
              <p className="muted">Keys are stored on this PC. Saving a key does not send a request.</p>
              <ProviderSettings onNotice={(kind, text) => setNotice({ kind, text })} />
            </section>
            <section hidden={section !== 'limits'} aria-labelledby="settings-limits">
              <h3 id="settings-limits">System &amp; limits</h3>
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
            </section>

          </div>
        </div>
        <footer className="settings-footer">
          {status?.stopped ? (
            <span className="pill" data-state="danger">Execution stopped</span>
          ) : (
            <button type="button" className="btn danger" onClick={onStop}
              disabled={stopPending} aria-busy={stopPending}
            >
              {stopPending ? 'Stopping...' : 'Emergency stop'}
            </button>
          )}
        </footer>
      </div>
    </dialog>
  );
}
