import { useLayoutEffect, useRef, useState, type ReactNode } from 'react';

import { formatBytes } from '../derive';
import type { Capabilities, StatusResponse } from '../types';
import { ProviderSettings } from './ProviderSettings';
import { VoiceSettings } from './VoiceSettings';

const SECTIONS = [
  { id: 'providers', label: 'AI providers' },
  { id: 'voice', label: 'Voice & devices' },
  { id: 'limits', label: 'System & limits' },
  { id: 'tools', label: 'Tools' },
  { id: 'workspace', label: 'Workspace' },
] as const;

type Section = (typeof SECTIONS)[number]['id'];
type NoticeValue = { kind: 'ok' | 'warn' | 'error'; text: string };

interface SettingsDialogProps {
  initialSection?: 'providers' | 'workspace' | 'voice';
  devicesEnabled?: boolean;
  children?: ReactNode;
  capabilities: Capabilities | null;
  status: StatusResponse | null;
  stopPending: boolean;
  onClose: () => void;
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

export function SettingsDialog({ capabilities, status, stopPending, onClose, onStop, initialSection = 'providers', devicesEnabled = false, children }: SettingsDialogProps) {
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
      className="settings-dialog"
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
          <button type="button" className="btn" onClick={onClose}>Close</button>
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
            {section === 'voice' && <VoiceSettings enabled={devicesEnabled} />}
            <section hidden={section !== 'providers'} aria-labelledby="settings-providers">
              <h3 id="settings-providers">Providers, credentials and spending</h3>
              <p className="muted">Credentials are stored on this PC. Checking a credential runs locally.</p>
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
            <section hidden={section !== 'tools'} aria-labelledby="settings-tools">
              <h3 id="settings-tools">Registered tools</h3>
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
