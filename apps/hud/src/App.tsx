import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { api, HudError, setCsrfToken } from './api';
import type {
  AuditResponse,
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
import { BottomBar, SettingsDialog } from './components/BottomBar';
import { ControlPanel } from './components/ControlPanel';
import { SelfDevPanel } from './components/SelfDevPanel';
import { CapabilitiesPanel } from './components/CapabilitiesPanel';
import { LocalCamera } from './components/LocalCamera';
import { CompactCorner } from './components/CompactCorner';
import { MissionWorkflowsPanel } from './components/MissionWorkflowsPanel';
import {
  readStoredCorner,
  readStoredMode,
  writeStoredCorner,
  writeStoredMode,
  type Corner,
  type Mode,
} from './design/placement';

type NoticeState = { kind: 'ok' | 'warn' | 'error'; text: string } | null;

const POLL_INTERVAL_MS = 5000;
const WS_RETRY_MS = 3000;

/** The task statuses that mean the mission is still live. */
const LIVE_STATUSES = ['RECEIVED', 'PLANNED', 'WAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'];

/** Storage can be refused by the browser; the HUD still works without it. */
function safeStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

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
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [now, setNow] = useState(() => new Date());
  const [mode, setMode] = useState<Mode>(() => readStoredMode(safeStorage()));
  const [corner, setCorner] = useState<Corner>(() => readStoredCorner(safeStorage()));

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
      const [nextStatus, nextSystem, nextCapabilities, nextAudit] = await Promise.all([
        api.status(),
        api.system(),
        api.capabilities(),
        api.audit(40),
      ]);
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

      const local = matchLocalCommand(text);
      if (local) {
        if (local.kind === 'focus-tasks') {
          document.getElementById('task-list')?.scrollIntoView({ block: 'nearest' });
          setNotice({ kind: 'ok', text: local.message });
          return;
        }
        if (local.kind === 'open-settings') {
          setSettingsOpen(true);
          setNotice({ kind: 'ok', text: local.message });
          return;
        }
        if (local.kind === 'stop-all') {
          onStop();
          return;
        }
        setNotice({ kind: 'warn', text: local.message });
        return;
      }

      void guarded(async () => {
        const result = await api.createTask(text, 'en', 'text');
        setSelectedTaskId(result.task.task_id);
        setSelectedTask(result);
        const pending = result.actions.filter((action) => action.status === 'proposed').length;
        setNotice({
          kind: pending ? 'warn' : 'ok',
          text: pending
            ? `Planned ${result.actions.length} action(s); ${pending} need your exact approval before anything runs.`
            : `Planned ${result.actions.length} read-only action(s) and queued the task.`,
        });
      });
    },
    [guarded, onStop],
  );

  const core = deriveCoreState(status, connected, loaded);
  const cameraEnabled = connected && wsOpen && session !== null
    && session.expires_at * 1000 > now.getTime() && status?.stopped === false && !stopPending;

  const toggleMode = useCallback(() => {
    setMode((current) => {
      const next: Mode = current === 'workspace' ? 'compact' : 'workspace';
      writeStoredMode(safeStorage(), next);
      return next;
    });
  }, []);

  const changeCorner = useCallback((next: Corner) => {
    setCorner(next);
    writeStoredCorner(safeStorage(), next);
  }, []);

  const onCancelSelected = useCallback(() => {
    if (!selectedTask) return;
    onCancel(selectedTask.task.task_id);
  }, [onCancel, selectedTask]);

  const canCancelTask = Boolean(
    selectedTask && !['SUCCEEDED', 'FAILED', 'CANCELLED'].includes(selectedTask.task.status),
  );

  /** The task the compact assistant reports: the selected one, else the live one. */
  const activeTask = useMemo(() => {
    if (!status) return null;
    if (selectedTask) {
      const match = status.tasks.find((task) => task.task_id === selectedTask.task.task_id);
      if (match) return match;
    }
    return (
      status.tasks.find((task) => LIVE_STATUSES.includes(task.status)) ?? status.tasks[0] ?? null
    );
  }, [status, selectedTask]);

  const notify = useCallback((kind: 'ok' | 'warn' | 'error', text: string) => {
    setNotice({ kind, text });
  }, []);

  return (
    <>
      <a className="skip-link" href={mode === 'compact' ? '#compact-command-input' : '#command-input'}>
        Skip to command input
      </a>

      {mode === 'compact' ? (
        <CompactCorner
          corner={corner}
          onCornerChange={changeCorner}
          onExpand={toggleMode}
          state={core.state}
          detail={core.detail}
          stopped={status?.stopped ?? false}
          busy={busy}
          stopPending={stopPending}
          cameraEnabled={cameraEnabled}
          task={activeTask}
          notice={notice}
          onSubmit={onSubmit}
          onEmergencyStop={onStop}
        />
      ) : (
        <>
      <TopBar
        connected={connected}
        wsOpen={wsOpen}
        provider={status?.provider ?? null}
        stopped={status?.stopped ?? false}
        now={now}
        mode={mode}
        onToggleMode={toggleMode}
      />

      <main className="grid">
        <LeftPanel
          system={system}
          status={status}
          selectedTaskId={selectedTaskId}
          onSelectTask={(taskId) => setSelectedTaskId(taskId)}
        />

        <section className="panel center" aria-label="Core state">
          <CorePanel state={core.state} detail={core.detail} />
          <Notice notice={notice} />
          <LocalCamera enabled={cameraEnabled} />
          <TaskDetail
            task={selectedTask}
            busy={busy}
            onApprove={onApprove}
            onDeny={onDeny}
            onRun={onRun}
            onCancel={onCancel}
          />
        </section>

        <RightPanel
          audit={audit?.events ?? []}
          task={selectedTask}
          busy={busy}
          onApprove={onApprove}
          onDeny={onDeny}
        />
      </main>

      <div className="grid-extra">
        <ControlPanel onNotice={notify} />
        <SelfDevPanel onNotice={notify} />
        <CapabilitiesPanel onNotice={notify} />
        <MissionWorkflowsPanel ownerId={session?.owner_id ?? null} connected={connected} />
      </div>

      <BottomBar
        stopped={status?.stopped ?? false}
        busy={busy}
        canCancelTask={canCancelTask}
        stopPending={stopPending}
        onSubmit={onSubmit}
        onStop={onStop}
        onResume={onResume}
        onCancelTask={onCancelSelected}
        onOpenSettings={() => setSettingsOpen(true)}
      />
        </>
      )}

      <SettingsDialog
        open={settingsOpen}
        capabilities={capabilities}
        status={status}
        onClose={() => setSettingsOpen(false)}
        onNotice={notify}
      />

      <span className="visually-hidden" data-testid="session-owner">
        {session?.owner_id ?? 'no session'}
      </span>
    </>
  );
}
