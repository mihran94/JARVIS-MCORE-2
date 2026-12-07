import { useCallback, useEffect, useRef, useState } from 'react';

import { api, HudError, setCsrfToken } from './api';
import type {
  AuditResponse,
  CoreState,
  Capabilities,
  SessionInfo,
  StatusResponse,
  SystemStats,
  TaskView,
} from './types';
import { deriveCoreState, matchLocalCommand } from './derive';
import { CorePanel, Notice, TopBar } from './components/TopBar';
import { LeftPanel } from './components/LeftPanel';
import { RightPanel } from './components/RightPanel';
import { TaskDetail } from './components/TaskDetail';
import { ChatTranscript, type ChatTurn } from './components/ChatTranscript';
import { VoiceDialog } from './components/VoiceDialog';
import { BottomBar } from './components/BottomBar';
import { SettingsDialog } from './components/SettingsDialog';
import { ControlPanel } from './components/ControlPanel';
import { SelfDevPanel } from './components/SelfDevPanel';
import { CapabilitiesPanel } from './components/CapabilitiesPanel';
import { LocalDevices } from './components/LocalDevices';
import { MissionWorkflowsPanel } from './components/MissionWorkflowsPanel';
type NoticeState = { kind: 'ok' | 'warn' | 'error'; text: string } | null;

const POLL_INTERVAL_MS = 5000;
const WS_RETRY_MS = 3000;

export default function App() {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [system, setSystem] = useState<SystemStats | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [audit, setAudit] = useState<AuditResponse | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [selectedTask, setSelectedTask] = useState<TaskView | null>(null);
  const [connected, setConnected] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [wsOpen, setWsOpen] = useState(false);
  const [notice, setNotice] = useState<NoticeState>(null);
  const [busy, setBusy] = useState(false);
  const [stopPending, setStopPending] = useState(false);
  const stopInFlight = useRef(false);
  const [geminiReady, setGeminiReady] = useState(false);
  const [chatMode, setChatMode] = useState(true);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const turnSequence = useRef(0);
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [voicePhase, setVoicePhase] = useState<CoreState | null>(null);
  const [settingsSection, setSettingsSection] = useState<'providers' | 'workspace' | 'voice'>('providers');
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [now, setNow] = useState(() => new Date());

  const sessionRef = useRef<SessionInfo | null>(null);

  const reportError = useCallback((error: unknown) => {
    if (error instanceof HudError) {
      if (error.code === 'unauthenticated' || error.code === 'no_session') {
        sessionRef.current = null;
        setSession(null);
        setCsrfToken(null);
        setNotice({
          kind: 'warn',
          text: 'No owner session. Start JARVIS with run_jarvis.cmd serve and open the one-time URL it prints.',
        });
        return;
      }
      setNotice({ kind: 'error', text: `${error.message} [${error.code}]` });
      return;
    }
    setNotice({ kind: 'error', text: error instanceof Error ? error.message : 'Unexpected error' });
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      if (!sessionRef.current) {
        const info = await api.session();
        sessionRef.current = info;
        setCsrfToken(info.csrf_token);
        setSession(info);
      }
      const [nextStatus, nextSystem, nextCapabilities, nextAudit, nextGemini] = await Promise.all([
        api.status(),
        api.system(),
        api.capabilities(),
        api.audit(40),
        api.geminiStatus().catch(() => ({ ready: false })),
      ]);
      setGeminiReady(nextGemini.ready);
      setStatus(nextStatus);
      setSystem(nextSystem);
      setCapabilities(nextCapabilities);
      setAudit(nextAudit);
      setConnected(true);
      setLoaded(true);
    } catch (error) {
      setConnected(false);
      setLoaded(true);
      reportError(error);
    }
  }, [reportError]);

  const loadTask = useCallback(
    async (taskId: string) => {
      setSelectedTaskId(taskId);
      try {
        setSelectedTask(await api.task(taskId));
      } catch (error) {
        reportError(error);
      }
    },
    [reportError],
  );

  // Keep the selected task in step with the backend.
  useEffect(() => {
    if (!selectedTaskId) {
      setSelectedTask(null);
      return;
    }
    void loadTask(selectedTaskId);
  }, [selectedTaskId, loadTask, status?.counts.actions, status?.counts.audit_events]);

  // Initial load and safety-net poll. The event stream is the primary update path.
  useEffect(() => {
    void refreshAll();
    const timer = window.setInterval(() => void refreshAll(), POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [refreshAll]);

  // Local event stream.
  useEffect(() => {
    let socket: WebSocket | null = null;
    let retry: number | undefined;
    let cancelled = false;

    const connect = () => {
      if (cancelled) return;
      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
      socket = new WebSocket(`${protocol}://${window.location.host}/ws/events`);
      socket.addEventListener('open', () => setWsOpen(true));
      socket.addEventListener('message', (event) => {
        let payload: { type?: string } | null = null;
        try {
          payload = JSON.parse(event.data as string) as { type?: string };
        } catch {
          return;
        }
        if (payload?.type === 'heartbeat') return;
        void refreshAll();
      });
      socket.addEventListener('close', () => {
        setWsOpen(false);
        if (!cancelled) retry = window.setTimeout(connect, WS_RETRY_MS);
      });
      socket.addEventListener('error', () => setWsOpen(false));
    };

    connect();
    return () => {
      cancelled = true;
      if (retry !== undefined) window.clearTimeout(retry);
      socket?.close();
    };
  }, [refreshAll]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const guarded = useCallback(
    async (action: () => Promise<void>) => {
      setBusy(true);
      try {
        setNotice(null);
        await action();
      } catch (error) {
        reportError(error);
      } finally {
        setBusy(false);
      }
      await refreshAll();
    },
    [refreshAll, reportError],
  );

  const onApprove = useCallback(
    (actionId: string, actionHash: string) =>
      void guarded(async () => {
        const result = await api.approveAction(actionId, actionHash);
        setSelectedTask(result);
        setNotice({
          kind: 'ok',
          text: 'Approved. The approval is single-use and bound to that exact action hash.',
        });
      }),
    [guarded],
  );

  const onDeny = useCallback(
    (actionId: string) =>
      void guarded(async () => {
        const result = await api.denyAction(actionId);
        setSelectedTask(result);
        setNotice({ kind: 'warn', text: 'Denied. No action of that task was executed.' });
      }),
    [guarded],
  );

  const onRun = useCallback(
    (taskId: string) =>
      void guarded(async () => {
        const result = await api.runTask(taskId);
        setSelectedTask(result);
        setNotice({
          kind: result.task.status === 'SUCCEEDED' ? 'ok' : 'warn',
          text: `Task finished as ${result.task.status}${
            result.task.error_code ? ` (${result.task.error_code})` : ''
          }.`,
        });
      }),
    [guarded],
  );

  const onCancel = useCallback(
    (taskId: string) =>
      void guarded(async () => {
        setSelectedTask(await api.cancelTask(taskId));
        setNotice({ kind: 'warn', text: 'Task cancelled.' });
      }),
    [guarded],
  );

  const onStop = useCallback(async () => {
    if (stopInFlight.current) return;
    stopInFlight.current = true;
    setStopPending(true);
    try {
      const report = await api.emergencyStop();
      setStatus((current) => current && { ...current, stopped: true });
      setNotice({
        kind: 'error',
        text: `Emergency stop engaged. ${(report.cancelled_tasks ?? []).length} task(s) cancelled; ${
          (report.in_flight_tasks ?? []).length
        } in flight and not undone.`,
      });
      await refreshAll();
    } catch (error) {
      reportError(error);
    } finally {
      stopInFlight.current = false;
      setStopPending(false);
    }
  }, [refreshAll, reportError]);

  const onResume = useCallback(
    () =>
      void guarded(async () => {
        await api.emergencyResume();
        setNotice({ kind: 'ok', text: 'Execution resumed. Cancelled tasks stay cancelled.' });
      }),
    [guarded],
  );

  const onSubmit = useCallback(
    (raw: string) => {
      const text = raw.trim();
      if (!text) return;

      const id = ++turnSequence.current;
      setTurns((current) => [...current.slice(-29), { id, prompt: text, reply: null }]);
      const reply = (message: string) => {
        setTurns((current) => current.map((turn) => turn.id === id ? { ...turn, reply: message } : turn));
      };

      const local = matchLocalCommand(text);
      if (local) {
        reply(local.message);
        if (local.kind === 'focus-tasks') {
          setSettingsSection('workspace'); setSettingsOpen(true);
          setNotice({ kind: 'ok', text: local.message });
          return;
        }
        if (local.kind === 'open-settings') {
          setSettingsSection('providers'); setSettingsOpen(true);
          setNotice({ kind: 'ok', text: local.message });
          return;
        }
        if (local.kind === 'stop-all') {
          onStop();
          return;
        }
        if (local.kind === 'mute-voice') { setVoiceOpen(false); setVoicePhase(null); }
        if (local.kind === 'open-voice') setVoiceOpen(true);
        setNotice({ kind: 'warn', text: local.message });
        return;
      }

      void guarded(async () => {
        try {
          if (geminiReady && chatMode) {
            const response = await api.geminiTurn(text);
            reply(response.text);
            return;
          }
          const locale = /[\u0B80-\u0BFF]/.test(text) ? 'ta' : 'en';
          const result = await api.createTask(text, locale, 'text');
          setSelectedTaskId(result.task.task_id);
          setSelectedTask(result);
          const pending = result.actions.filter((action) => action.status === 'proposed').length;
          const message = pending
            ? `Planned ${result.actions.length} action(s); ${pending} need your exact approval before anything runs.`
            : `Planned ${result.actions.length} read-only action(s) and queued the task.`;
          reply(message);
          setNotice({ kind: pending ? 'warn' : 'ok', text: message });
        } catch (error) {
          reply(error instanceof Error ? error.message : 'Task submission failed.');
          throw error;
        }
      });
    },
    [guarded, onStop, geminiReady, chatMode],
  );

  const core = deriveCoreState(status, connected, loaded);
  const devicesAvailable = connected && wsOpen && session !== null
    && session.expires_at * 1000 > now.getTime() && status?.stopped === false && !stopPending;
  const cameraEnabled = devicesAvailable && !settingsOpen && !voiceOpen;

  const onCancelSelected = useCallback(() => {
    if (!selectedTask) return;
    onCancel(selectedTask.task.task_id);
  }, [onCancel, selectedTask]);

  const canCancelTask = Boolean(
    selectedTask && !['SUCCEEDED', 'FAILED', 'CANCELLED'].includes(selectedTask.task.status),
  );

  const notify = useCallback((kind: 'ok' | 'warn' | 'error', text: string) => {
    setNotice({ kind, text });
  }, []);

  return (
    <>
      <a className="skip-link" href="#command-input">
        Skip to command input
      </a>

      <TopBar
        geminiReady={geminiReady}
        connected={connected}
        wsOpen={wsOpen}
        provider={status?.provider ?? null}
        stopped={status?.stopped ?? false}
        now={now}
        onOpenSettings={() => { setSettingsSection('providers'); setSettingsOpen(true); }}
      />

      <main className="grid" tabIndex={0} aria-label="JARVIS workspace">

        <section className="panel center" aria-label="Chat and selected task">
          <CorePanel state={devicesAvailable && voicePhase ? voicePhase : core.state} detail={devicesAvailable && voicePhase ? `Voice: ${voicePhase}` : core.detail} />
          <ChatTranscript turns={turns} />
      {voiceOpen && (
        <VoiceDialog
          enabled={devicesAvailable && !settingsOpen}
          onPhase={setVoicePhase}
          geminiReady={geminiReady}
          onReply={(prompt, reply) => {
            const id = ++turnSequence.current;
            setTurns((current) => [...current.slice(-29), { id, prompt, reply }]);
          }}
          stopped={status?.stopped ?? false}
          stopPending={stopPending}
          onClose={() => setVoiceOpen(false)}
          onSettings={() => { setSettingsSection('voice'); setSettingsOpen(true); }}
          onStop={onStop}
        />
      )}


          <Notice notice={notice} />
        </section>

        <div className="hud-side">
          <section className="panel dashboard-summary" aria-label="System and tools">
            <h2>Command center</h2>
            <p>CPU: {system?.cpu_percent == null ? 'Unavailable' : `${system.cpu_percent}%`} · RAM: {system?.ram_percent == null ? 'Unavailable' : `${system.ram_percent}%`}</p>
            <p>Weather: not connected</p>
            <div className="btn-row">
              <button className="btn" onClick={() => { setSettingsSection('workspace'); setSettingsOpen(true); }}>Computer Use &amp; self-development</button>
            </div>
          </section>
          <section className="panel mission-panel" aria-label="Mission Control">
          <label className="current-work">Current work
            <select aria-label="Current work" value={selectedTaskId ?? ''} onChange={(event) => setSelectedTaskId(event.target.value || null)}>
              <option value="">Select a task</option>
              {status?.tasks.map(task => <option key={task.task_id} value={task.task_id}>{task.goal} · {task.status}</option>)}
            </select>
          </label>
          <TaskDetail
            task={selectedTask}
            busy={busy}
            onApprove={onApprove}
            onDeny={onDeny}
            onRun={onRun}
            onCancel={onCancel}
          />
          </section>
          <LocalDevices enabled={cameraEnabled} workspace />
          <RightPanel
            audit={audit?.events ?? []}
            task={selectedTask}
            busy={busy}
            onApprove={onApprove}
            onDeny={onDeny}
          />
        </div>
      </main>



      <BottomBar
        stopped={status?.stopped ?? false}
        busy={busy}
        canCancelTask={canCancelTask}
        geminiReady={geminiReady}
        chatMode={chatMode}
        onChatMode={setChatMode}
        onOpenVoice={() => setVoiceOpen(true)}
        stopPending={stopPending}
        onSubmit={onSubmit}
        onStop={onStop}
        onResume={onResume}
        onCancelTask={onCancelSelected}
      />

      {settingsOpen && (
        <SettingsDialog
          capabilities={capabilities}
          status={status}
          stopPending={stopPending}
          onClose={() => setSettingsOpen(false)}
          onStop={onStop}
          initialSection={settingsSection}
          devicesEnabled={devicesAvailable}
        >
      <section className="grid-extra" tabIndex={0} aria-label="Workspace tools">
        <LeftPanel
          system={system}
          status={status}
          selectedTaskId={selectedTaskId}
          onSelectTask={(taskId) => setSelectedTaskId(taskId)}
        />

        <ControlPanel onNotice={notify} />
        <SelfDevPanel onNotice={notify} />
        <CapabilitiesPanel onNotice={notify} />
        <MissionWorkflowsPanel ownerId={session?.owner_id ?? null} connected={connected} />
      </section>
        </SettingsDialog>
      )}

      <span className="visually-hidden" data-testid="session-owner">
        {session?.owner_id ?? 'no session'}
      </span>
    </>
  );
}
