import { useCallback, useEffect, useRef, useState } from 'react';

import { api, HudError, setCsrfToken, type ChatAttachment, type VoiceTurnStatus } from './api';
import type {
  AuditResponse,
  CoreState,
  Capabilities,
  SessionInfo,
  StatusResponse,
  SystemStats,
  TaskView,
} from './types';
import { deriveCoreState, diskLoad, formatGpu, gpuLoad, localSystemStatusReply, localWorkflowGoal, matchLocalCommand, matchStudioConfirmation } from './derive';
import { applyLook, loadLook, moduleOn, saveLook, type Look } from './design/look';
import type { DockDrawerId } from './design/dock';
import { CorePanel, Notice, TopBar } from './components/TopBar';
import { LeftPanel } from './components/LeftPanel';
import { RightPanel } from './components/RightPanel';
import { TaskDetail } from './components/TaskDetail';
import { MainAgentStatus } from './components/MainAgentStatus';
import { ChatTranscript, type ChatTurn } from './components/ChatTranscript';
import { VoiceDialog } from './components/VoiceDialog';
import { BottomBar } from './components/BottomBar';
import { HudDock } from './components/HudDock';
import { HudConnectors } from './components/HudConnectors';
import { RingGauge } from './components/RingGauge';
import { SettingsDialog } from './components/SettingsDialog';
import { ControlPanel } from './components/ControlPanel';
import { SelfDevPanel } from './components/SelfDevPanel';
import { CapabilitiesPanel } from './components/CapabilitiesPanel';
import { LookSettings } from './components/LookSettings';
import { MemoryNotes } from './components/MemoryNotes';
import { LocalDevices } from './components/LocalDevices';
import { MissionWorkflowsPanel } from './components/MissionWorkflowsPanel';
import { NewsPanel } from './components/NewsPanel';
import { AttachmentPanel } from './components/AttachmentPanel';
type NoticeState = { kind: 'ok' | 'warn' | 'error'; text: string } | null;

/** The sections of the settings panel. */
type SettingsSection = 'providers' | 'workspace' | 'voice' | 'memory' | 'attachments' | 'media';

/** The areas of the workspace hub. */
type WorkspaceView = 'overview' | 'computer' | 'browser' | 'codex' | 'tasks' | 'missions' | 'development' | 'diagnostics';

const POLL_INTERVAL_MS = 5000;
const WS_RETRY_MS = 3000;

function speakStudioReadback(text: string) {
  const speech = window.speechSynthesis;
  const tamil = speech?.getVoices().find((voice) => voice.localService && voice.lang.toLowerCase().startsWith('ta'));
  if (!tamil || typeof SpeechSynthesisUtterance !== 'function') return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = tamil;
  utterance.lang = tamil.lang;
  speech.cancel();
  speech.speak(utterance);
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
  const [newsOpen, setNewsOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [wsOpen, setWsOpen] = useState(false);
  const [notice, setNotice] = useState<NoticeState>(null);
  const [busy, setBusy] = useState(false);
  const [stopPending, setStopPending] = useState(false);
  const stopInFlight = useRef(false);
  const [geminiReady, setGeminiReady] = useState(false);
  const [lastVoiceTurn, setLastVoiceTurn] = useState<VoiceTurnStatus | null>(null);
  const [commandMode, setCommandMode] = useState<boolean | null>(null);
  const chatMode = commandMode ?? geminiReady;
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const turnSequence = useRef(0);
  const codingReview = useRef<{ id: number; provider: string; label: string; approvalId: string; message: string; expires: number } | null>(null);
  const studioVoicePending = useRef<number | null>(null);
  const [audioDock, setAudioDock] = useState<HTMLDivElement | null>(null);
  const [voiceSessionActive, setVoiceSessionActive] = useState(false);
  const [voiceInterrupt, setVoiceInterrupt] = useState(0);
  const [voiceMuted, setVoiceMuted] = useState(false);
  const [voicePhase, setVoicePhase] = useState<CoreState | null>(null);
  const [settingsSection, setSettingsSection] = useState<SettingsSection>('providers');
  const [memoryDraft, setMemoryDraft] = useState('');
  const [memoryQuery, setMemoryQuery] = useState('');
  const [attachments, setAttachments] = useState<ChatAttachment[]>([]);
  const [attachmentsArmed, setAttachmentsArmed] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  // The dock shows one drawer at a time, and the settings panel is the other
  // pop-up: the window never has two of them open.
  const [dockDrawer, setDockDrawer] = useState<DockDrawerId | null>(null);
  const [look, setLook] = useState<Look>(() => loadLook(typeof localStorage === 'undefined' ? null : localStorage));
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(
    () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches,
  );
  const [workspaceView, setWorkspaceView] = useState<WorkspaceView>('overview');
  const [voiceSettingsDock, setVoiceSettingsDock] = useState<HTMLDivElement | null>(null);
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

  // One pop-up at a time. The settings panel and the dock drawer are the
  // window's two pop-ups, and only one of them is ever open.
  const openSettings = useCallback((section: SettingsSection, view?: WorkspaceView) => {
    setDockDrawer(null);
    setSettingsSection(section);
    if (view) setWorkspaceView(view);
    setSettingsOpen(true);
  }, []);

  const openDock = useCallback((id: DockDrawerId | null) => {
    if (id !== null) setSettingsOpen(false);
    setDockDrawer(id);
  }, []);

  const toggleFullscreen = useCallback(() => {
    if (document.fullscreenElement) {
      void document.exitFullscreen().catch(() => undefined);
    } else {
      void document.documentElement.requestFullscreen().catch(() => undefined);
    }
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
        api.geminiStatus().catch(() => ({ ready: false, last_voice_turn: null })),
      ]);
      setGeminiReady(nextGemini.ready);
      setLastVoiceTurn(nextGemini.last_voice_turn ?? null);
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
    codingReview.current = null;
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

  useEffect(() => {
    if (!connected || status?.stopped || stopPending) {
      studioVoicePending.current = null;
    }
  }, [connected, status?.stopped, stopPending]);

  const checkEpisode = useCallback((reply: (message: string) => void) => {
    void guarded(async () => {
      try {
        const job = await api.checkStudioEpisode();
        if (job.verified) {
          reply(`${job.title}. Verified ${job.clip_count} clips and the Tamil captions in the saved CapCut draft. No files changed.`);
          return;
        }
        const findings = [`${job.clip_count} verified local clips.`];
        if (job.missing_clips.length) findings.push(`Missing media: ${job.missing_clips.join(', ')}.`);
        if (job.subtitle_status === 'missing') findings.push('The Tamil SRT file is missing.');
        if (job.subtitle_status === 'mismatch') findings.push('The Tamil SRT does not match the episode recipe.');
        if (!job.timeline_matches) findings.push('The saved CapCut timeline could not be verified against the recipe.');
        reply(`${job.title}. ${findings.join(' ')} No files changed.`);
      } catch (error) {
        reply(error instanceof Error ? error.message : 'Could not check the saved episode.');
        throw error;
      }
    });
  }, [guarded]);

  const prepareEpisode = useCallback((reply: (message: string) => void) => {
    void guarded(async () => {
      try {
        const job = await api.prepareStudioEpisode();
        const restored = job.restored_clips.length ? ` Restored ${job.restored_clips.length} verified browser downloads.` : '';
        if (job.status === 'draft_verified') {
          reply(`${job.title}. Verified ${job.clip_count} clips and the editable Tamil captions in the saved CapCut draft.${restored}`);
          return;
        }
        if (job.status === 'flow_download_required') {
          reply(`Flow download needed for ${job.missing_clips.join(', ')}.${restored}`);
          return;
        }
        reply(`${job.clip_count} clips ready. The saved CapCut timeline does not yet match the Tamil captions at ${job.subtitle_path}.`);
      } catch (error) {
        reply(error instanceof Error ? error.message : 'Could not prepare the episode.');
        throw error;
      }
    });
  }, [guarded]);

  const confirmStudioEpisode = useCallback((confirmation: 'confirm' | 'cancel', reply: (message: string) => void) => {
    const expires = studioVoicePending.current;
    studioVoicePending.current = null;
    if (expires === null || expires < Date.now()) {
      reply('உறுதி செய்யக் காத்திருக்கும் காவலன் கட்டளை இல்லை. மீண்டும் கட்டளையைச் சொல்லுங்கள்.');
      return;
    }
    if (confirmation === 'cancel') {
      reply('காவலன் கட்டளை ரத்து செய்யப்பட்டது.');
      return;
    }
    prepareEpisode(reply);
  }, [prepareEpisode]);

  const onSubmit = useCallback(
    (raw: string, source: 'text' | 'voice' = 'text') => {
      const text = raw.trim();
      if (!text) return;

      const openMemory = text.match(/^\/memory(?:\s+([\s\S]+))?$/i);
      if (openMemory) {
        setMemoryDraft('');
        setMemoryQuery((openMemory[1] ?? '').trim().slice(0, 200));
        openSettings('memory');
        return;
      }
      const remember = text.match(/^\/remember(?:\s+([\s\S]+))?$/i);
      if (remember) {
        const content = remember[1]?.trim();
        if (!content) {
          setNotice({ kind: 'warn', text: 'Enter /remember followed by the note you want to save.' });
          return;
        }
        void guarded(async () => {
          await api.saveNote(content);
          setNotice({ kind: 'ok', text: 'Private note saved on this PC.' });
        });
        return;
      }

      const id = ++turnSequence.current;
      setTurns((current) => [...current, {
        id, prompt: text, reply: null, ...(source === 'voice' ? { source: 'microphone' as const } : {}),
      }]);
      const workflowGoal = localWorkflowGoal(text);
      const reply = (message: string) => {
        setTurns((current) => current.map((turn) => turn.id === id ? { ...turn, reply: message } : turn));
      };

      if (/^\/(?:windows|open-windows)$/i.test(text)) {
        void guarded(async () => {
          try {
            const result = await api.controlTargets('windows');
            if (result.adapter_id !== 'windows') {
              reply('Windows window inventory unavailable. No other adapter was used.');
              return;
            }
            const windows = result.targets.filter(target => target.window_title?.trim());
            reply(windows.length
              ? 'Visible window titles only. No window contents read.\n\n' + windows.slice(0, 12).map((target, index) =>
                  String(index + 1) + '. ' + target.window_title!.replace(/[\r\n]/g, ' ').slice(0, 160)).join('\n')
              : 'No window titles are available. No window contents were read.');
          } catch {
            reply('Could not read the Windows window inventory.');
          }
        });
        return;
      }

      const codingConfirmation = text.match(/^\/send-code\s+(\d+)$/i);
      if (codingConfirmation) {
        const draft = codingReview.current;
        if (!draft || draft.id !== Number(codingConfirmation[1]) || Date.now() >= draft.expires) {
          reply('No matching coding draft to send. Prepare a new one with /code.');
          return;
        }
        codingReview.current = null;
        if (status?.stopped !== false || stopInFlight.current) {
          reply('Coding request not sent. JARVIS is stopped or not connected.');
          return;
        }
        void guarded(async () => {
          try {
            const response = await api.requestCodingDraft(draft.provider, draft.approvalId);
            reply(response.reply
              ? draft.label + ': ' + response.status + ' (' + response.model + ')\n\n' + response.reply + '\n\nDraft only. No files were changed.'
              : draft.label + ': ' + response.status + '. No provider was substituted.');
          } catch (error) {
            reply(error instanceof Error ? error.message + ' Not retried.' : 'Delivery unknown. Not retried.');
            throw error;
          }
        });
        return;
      }

      const codeCommand = text.match(/^\/code(?:\s+([\s\S]+))?$/i);
      const namedProvider = text.match(/\b(minimax|openai|groq|nvidia)\b/i)?.[1]?.toLowerCase();
      const namedCoding = namedProvider && /\b(?:code|coding|prompt|patch)\b|கோட்|கோடு|குறியீடு/iu.test(text);
      if (codeCommand || namedCoding) {
        codingReview.current = null;
        let selection = '';
        try { selection = localStorage.getItem('jarvis.coding.provider') ?? ''; } catch { /* No stored choice. */ }
        const providers: Record<string, string> = { minimax: 'MiniMax', openai: 'OpenAI', groq: 'Groq', nvidia: 'NVIDIA NIM' };
        const target = namedProvider ?? selection;
        if (!Object.hasOwn(providers, target)) {
          reply('Choose a coding provider in Settings → AI providers, or name MiniMax, OpenAI, Groq, or NVIDIA.');
          return;
        }
        const goal = (codeCommand ? codeCommand[1] : text)?.trim();
        if (!goal || goal.length > 2750) {
          reply('Enter a coding request of 1 to 2750 characters after /code.');
          return;
        }
        const label = providers[target];
        const message = 'Propose a concise, reviewable software change for the request below. Return code or a patch and relevant tests for human review; do not claim changes were applied.\n\n' + goal;
        void guarded(async () => {
          try {
            // The server records the request and answers with the exact text that will
            // be sent. The owner reads that copy, so what is shown is what goes out.
            const preview = await api.previewCodingDraft(target, message);
            codingReview.current = {
              id,
              provider: target,
              label,
              approvalId: preview.approval_id,
              message: preview.text,
              expires: Date.now() + 120000,
            };
            reply('Draft for ' + label + ' (not sent). Only the text below will be shared; no files or chat history.\n\n'
              + preview.text
              + (preview.redactions.length ? '\n\nRemoved before sending: ' + preview.redactions.join(', ') + '.' : '')
              + (target === 'nvidia'
                ? '\n\nIntended model: Nemotron 3.5 Super VL. Destination: ' + preview.destination
                  + '. Preview only; live sending is blocked.'
                : '\n\nTo send once, type /send-code ' + id + ' within two minutes.'));
          } catch (error) {
            reply(error instanceof Error ? error.message + ' Not retried.' : 'No draft prepared. Not retried.');
          }
        });
        return;
      }

      const studioConfirmation = matchStudioConfirmation(text);
      if (studioConfirmation) {
        confirmStudioEpisode(studioConfirmation, reply);
        return;
      }

      const studioCommand = matchLocalCommand(text);
      if (studioCommand?.kind === 'check-studio-episode') {
        checkEpisode(reply);
        return;
      }
      if (studioCommand?.kind === 'prepare-studio-episode') {
        reply(studioCommand.message);
        prepareEpisode(reply);
        return;
      }
      if (studioCommand?.kind === 'open-video-workspace') {
        openSettings('media');
        reply(studioCommand.message);
        return;
      }

      if (/^\/help$/i.test(text)) {
        reply('/memory [search] opens private notes. /remember <note> saves a note locally. /attach previews files. /news shows cached BBC headlines. /snapshot plans a verified local system snapshot. /windows lists window titles locally. /code <request> previews a coding prompt. Say “show tasks” to open the task queue.');
        return;
      }
      if (/^\/(?:attach|files|folders)$/i.test(text)) {
        openSettings('attachments');
        reply('Files & folders opened.');
        return;
      }
      if (/^\/news$/i.test(text)) {
        void guarded(async () => {
          try {
            const headlines = (await api.news()).items ?? [];
            reply(headlines.length
              ? headlines.map((item, index) => `${index + 1}. ${item.headline}`).join('\n')
              : 'No headlines cached. Use Refresh news in World News first.');
          } catch (error) {
            reply('Could not read the cached headlines.');
            throw error;
          }
        });
        return;
      }

      const local = studioCommand;
      if (local) {
        reply(local.message);
        if (local.kind === 'focus-tasks' || local.kind === 'show-tool-report' || local.kind === 'open-computer-use') {
          openSettings(
            'workspace',
            local.kind === 'open-computer-use' ? 'computer' : local.kind === 'focus-tasks' ? 'tasks' : 'overview',
          );
          setNotice({ kind: 'ok', text: local.message });
          return;
        }
        if (local.kind === 'open-settings') {
          openSettings('providers');
          setNotice({ kind: 'ok', text: local.message });
          return;
        }
        if (local.kind === 'stop-all') {
          onStop();
          return;
        }
        if (local.kind === 'mute-voice') setVoiceInterrupt((value) => value + 1);
        if (local.kind === 'open-voice') audioDock?.querySelector<HTMLButtonElement>('.dock-mic')?.focus();
        setNotice({ kind: 'warn', text: local.message });
        return;
      }

      void guarded(async () => {
        try {
          if (chatMode && !workflowGoal) {
            if (!geminiReady) {
              reply('Gemini Chat is unavailable. Nothing was sent or queued. Select Task to use the local task planner.');
              return;
            }
            setCommandMode(true);
            const selected = attachmentsArmed && attachments.length ? attachments : undefined;
            if (selected) {
              setAttachmentsArmed(false);
              setAttachments([]);
            }
            const response = await api.geminiTurn(text, undefined, undefined, undefined, selected);
            reply(response.text);
            return;
          }
          if (attachmentsArmed && !workflowGoal) {
            reply('Select Gemini Chat with a verified Free tier key to send the staged files.');
            return;
          }
          const result = await api.createTask(workflowGoal ?? text, 'auto', source);
          setSelectedTaskId(result.task.task_id);
          setSelectedTask(result);
          const pending = result.actions.filter((action) => action.status === 'proposed').length;
          const count = result.actions.length;
          const tamil = result.task.locale === 'ta' || result.task.locale === 'tanglish';
          const french = result.task.locale === 'fr';
          const status = result.task.status;
          const systemStatus = localSystemStatusReply(result);
          let message: string;
          let warned = true;
          if (systemStatus) {
            warned = false;
            message = systemStatus;
          } else if (status === 'NEEDS_RECONCILIATION') {
            message = tamil ? 'செயல் நடந்ததா என்று உறுதியாகத் தெரியவில்லை. முதலில் சரிபாருங்கள்.'
              : french ? 'Le résultat est incertain. Vérifiez-le avant de réessayer.'
              : 'The outcome is uncertain. Check what happened before trying again.';
          } else if (['BLOCKED', 'FAILED', 'CANCELLED'].includes(status)) {
            message = tamil ? 'இந்த வேலையைத் தொடர முடியவில்லை. Task detail-ஐப் பாருங்கள்.'
              : french ? 'La tâche n’a pas pu continuer. Consultez le détail.'
              : 'The task could not continue. See Task detail.';
          } else if (pending) {
            message = tamil ? `${count} செயல்களைத் திட்டமிட்டேன். அதில் ${pending} தொடங்க உங்கள் அனுமதி வேண்டும்.`
              : french ? `${count} action(s) prévue(s) ; ${pending} nécessitent votre autorisation avant exécution.`
              : `Planned ${count} action(s); ${pending} need your exact approval before anything runs.`;
          } else if (status === 'QUEUED') {
            warned = false;
            message = tamil ? 'வேலை வரிசையில் உள்ளது; இன்னும் தொடங்கவில்லை.'
              : french ? 'La tâche est en file d’attente ; elle n’a pas démarré.'
              : 'The task is queued and has not run yet.';
          } else {
            message = tamil ? 'தற்போதைய நிலையை Task detail-ல் பாருங்கள்.'
              : french ? 'Consultez le détail pour connaître l’état de la tâche.'
              : 'See Task detail for its current status.';
          }
          reply(message);
          setNotice({ kind: warned ? 'warn' : 'ok', text: message });
        } catch (error) {
          reply(error instanceof Error ? error.message : 'Task submission failed.');
          throw error;
        }
      });
    },
    [guarded, onStop, geminiReady, chatMode, audioDock, attachments, attachmentsArmed, checkEpisode, prepareEpisode, confirmStudioEpisode, status?.stopped, openSettings],
  );

  const core = deriveCoreState(status, connected, loaded);
  // The gauges read the machine, never a guess: a load the backend did not
  // measure stays empty.
  const disk = diskLoad(system);
  const gpu = gpuLoad(system);
  const devicesAvailable = connected && wsOpen && session !== null
    && session.expires_at * 1000 > now.getTime() && status?.stopped === false && !stopPending;
  const cameraEnabled = devicesAvailable && !settingsOpen && !voiceSessionActive;

  useEffect(() => {
    if (!voiceSessionActive || settingsOpen) return;
    const interrupt = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !event.defaultPrevented && !event.isComposing) {
        event.preventDefault();
        setVoiceInterrupt((value) => value + 1);
      }
    };
    window.addEventListener('keydown', interrupt);
    return () => window.removeEventListener('keydown', interrupt);
  }, [voiceSessionActive, settingsOpen]);

  // The two shortcuts the dock advertises: F4 mutes the microphone and F11
  // takes the window full screen. Both work whether a voice session is open
  // or not, and neither fires while the owner is typing into a field.
  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.repeat || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
      const target = event.target as HTMLElement | null;
      if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
      if (event.key === 'F4') {
        event.preventDefault();
        setVoiceMuted((value) => !value);
        return;
      }
      if (event.key === 'F11') {
        event.preventDefault();
        if (document.fullscreenElement) {
          void document.exitFullscreen().catch(() => undefined);
        } else {
          void document.documentElement.requestFullscreen().catch(() => undefined);
        }
      }
    };
    window.addEventListener('keydown', shortcut);
    return () => window.removeEventListener('keydown', shortcut);
  }, []);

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

  // LOOK is applied to the document root and kept on this PC. The operating system's
  // motion preference is the ceiling: the HUD never animates against it.
  useEffect(() => {
    applyLook(document.documentElement, look, prefersReducedMotion);
    saveLook(typeof localStorage === 'undefined' ? null : localStorage, look);
  }, [look, prefersReducedMotion]);

  useEffect(() => {
    if (typeof matchMedia !== 'function') return;
    const query = matchMedia('(prefers-reduced-motion: reduce)');
    const onChange = () => setPrefersReducedMotion(query.matches);
    onChange();
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, []);

  const resetHud = () => {
    setVoiceInterrupt((value) => value + 1);
    setSelectedTaskId(null);
    setSelectedTask(null);
    setCommandMode(true);
    setSettingsOpen(false);
    setNotice({ kind: 'ok', text: 'HUD reset. Saved settings and conversation kept.' });
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    void refreshAll();
  };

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
        onOpenSettings={() => openSettings('providers', 'overview')}
      />

      <main className="grid prime-workspace mark-workspace" tabIndex={0} aria-label="JARVIS workspace">

        <HudConnectors
          coreSelector=".core-summary"
          panelSelector=".mark-workspace .panel[data-hud-index]"
          animated={look.motion !== 'still' && !prefersReducedMotion}
        />

        <section className="panel prime-assistant" aria-label="JARVIS assistant"
          data-news-open={newsOpen && moduleOn(look.modules, 'news')}>
          <CorePanel
            voiceAvailable={devicesAvailable && geminiReady}
            state={devicesAvailable && voicePhase ? voicePhase : core.state}
            detail={devicesAvailable && voicePhase ? `Voice: ${voicePhase}` : core.detail}
            cpu={system?.cpu_percent ?? null}
            memory={system?.ram_percent ?? null}
            voicePhase={devicesAvailable ? voicePhase : null}
            centre={look.centre}
          />
          {moduleOn(look.modules, 'news') && (
            <div className="core-news">
              <button type="button" className="btn small core-news-toggle"
                aria-expanded={newsOpen} aria-controls="core-news-content"
                onClick={() => setNewsOpen((open) => !open)}>
                {newsOpen ? 'Hide news' : 'Show news'}
              </button>
              <div id="core-news-content" className="core-news-content" hidden={!newsOpen}>
                <NewsPanel enabled={newsOpen && connected && status?.stopped === false && !stopPending} />
              </div>
            </div>
          )}
          <Notice notice={notice} />
        </section>

        <div className="panel prime-chat" data-hud-index="04" data-hud-side="right">
          <ChatTranscript turns={turns} onDraftNote={(draft) => {
            setMemoryDraft(draft.slice(0, 4000));
            setMemoryQuery('');
            openSettings('memory');
          }} />
        <div className="voice-composer-stack">
        <VoiceDialog
          settingsDock={voiceSettingsDock}
          enabled={devicesAvailable && !settingsOpen}
          onPhase={setVoicePhase}
          geminiReady={geminiReady}
          lastVoiceTurn={lastVoiceTurn}
          onCommand={(prompt, allowSpokenReply) => {
            if (localWorkflowGoal(prompt)) {
              onSubmit(prompt, 'voice');
              return true;
            }
            const command = matchLocalCommand(prompt);
            const confirmation = matchStudioConfirmation(prompt);
            if (!confirmation && command?.kind !== 'open-video-workspace' && command?.kind !== 'prepare-studio-episode' && command?.kind !== 'check-studio-episode' && command?.kind !== 'show-tool-report' && command?.kind !== 'open-computer-use') {
              return false;
            }
            const id = ++turnSequence.current;
            setTurns((current) => [...current, { id, prompt, reply: null, source: 'microphone' }]);
            const reply = (message: string) => {
              setTurns((current) => current.map((turn) => turn.id === id ? { ...turn, reply: message } : turn));
            };
            if (confirmation) {
              confirmStudioEpisode(confirmation, reply);
            } else if (command?.kind === 'check-studio-episode') {
              checkEpisode(reply);
            } else if (command?.kind === 'prepare-studio-episode') {
              studioVoicePending.current = Date.now() + 60_000;
              const understood = 'காவலன் clips-ஐ cached downloads-லிருந்து தேவைப்பட்டால் மீட்டெடுத்து, தமிழ் SRT file இல்லையென்றால் உருவாக்குவேன். CapCut draft-ஐ edit அல்லது export செய்ய மாட்டேன்.';
              reply(`${understood} சரி என்றால் Mic அழுத்தி “காவலன் உறுதி” என்று சொல்லுங்கள் அல்லது chat-ல் தட்டச்சு செய்யுங்கள்.`);
              if (allowSpokenReply) speakStudioReadback(`${understood} தயவுசெய்து உறுதி செய்யுங்கள்.`);
            } else if (command) {
              reply(command.message);
              const isWorkspace = command.kind === 'show-tool-report' || command.kind === 'open-computer-use';
              if (isWorkspace) setWorkspaceView(command.kind === 'open-computer-use' ? 'computer' : 'overview');
              openSettings(isWorkspace ? 'workspace' : 'media');
            }
            return true;
          }}
          onReply={(prompt, reply, replyDelayMs) => {
            const id = ++turnSequence.current;
            setTurns((current) => [...current, { id, prompt, reply, source: 'microphone', replyDelayMs }]);
          }}
          stopped={status?.stopped ?? false}
          stopPending={stopPending}
          dock={audioDock}
          interruptRequest={voiceInterrupt}
          muted={voiceMuted}
          onSessionChange={setVoiceSessionActive}
        />
        <BottomBar
        stopped={status?.stopped ?? false}
        busy={busy}
        canCancelTask={canCancelTask}
        geminiReady={geminiReady}
        chatMode={chatMode}
        onChatMode={setCommandMode}
        audioDockRef={setAudioDock}
        onAttachments={() => openSettings('attachments')}
        attachmentCount={attachments.length}
        attachmentsArmed={attachmentsArmed}
        stopPending={stopPending}
        onSubmit={onSubmit}
        onStop={onStop}
        onResume={onResume}
        onCancelTask={onCancelSelected}
        />
        </div>
        </div>

        <div className="hud-side">
          {moduleOn(look.modules, 'systems') && (
          <section className="panel dashboard-summary" data-hud-index="01" data-hud-side="left" aria-labelledby="mark-systems">
            <h2 id="mark-systems">Systems</h2>
            <div className="mark-gauges">
              <RingGauge label="CPU" value={system?.cpu_percent ?? null} />
              <RingGauge label="MEM" value={system?.ram_percent ?? null} />
              <RingGauge label="GPU" value={gpu.percent} detail={gpu.percent === null ? undefined : gpu.text} />
              <RingGauge label="DISK" value={disk.percent} detail={disk.percent === null ? undefined : disk.text} />
            </div>
            <dl className="mark-status-list">
              <div><dt>GPU</dt><dd>{system ? formatGpu(system.gpu) : 'Unavailable'}</dd></div>
              <div><dt>Disk</dt><dd>{disk.text}</dd></div>
              <div><dt>Temperature</dt><dd>Unavailable</dd></div>
            </dl>
          </section>
          )}
          {moduleOn(look.modules, 'status') && (
          <section className="panel dashboard-summary" data-hud-index="02" data-hud-side="left" aria-labelledby="mark-status">
            <h2 id="mark-status">Status</h2>
            <dl className="mark-status-list">
              <div><dt>Platform</dt><dd>{system?.os ?? 'Unavailable'}</dd></div>
              <div><dt>Backend</dt><dd>{connected ? 'Online' : 'Offline'}</dd></div>
              <div><dt>Voice engine</dt><dd>{geminiReady ? 'Gemini Live' : 'Unavailable'}</dd></div>
              <div><dt>Local Free Tier record</dt><dd>{geminiReady ? 'Matches saved key' : 'Unconfirmed'}</dd></div>
            </dl>
            <div className="btn-row">
              <button className="btn" onClick={() => openSettings('workspace', 'computer')}>Computer Use</button>
            </div>
          </section>
          )}
          {moduleOn(look.modules, 'tasks') && (
          <section className="panel mission-panel" data-hud-index="03" data-hud-side="left" aria-label="Mission Control">
          <h2>Tasks</h2>
          <MainAgentStatus tasks={status?.tasks ?? []} current={selectedTask}
            connected={connected} stopped={!!status?.stopped || stopPending} onInspect={setSelectedTaskId} />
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
          )}
          <details className="workspace-inspector"><summary>Camera</summary>
            <LocalDevices enabled={cameraEnabled} workspace />
          </details>
          {moduleOn(look.modules, 'activity') && (
          <RightPanel
            audit={audit?.events ?? []}
            task={selectedTask}
            busy={busy}
            onApprove={onApprove}
            onDeny={onDeny}
          />
          )}
        </div>

        {/* The dock: the window's foot. One drawer at a time, opening upward
            over the button that opened it. */}
        <HudDock
          open={dockDrawer}
          onOpen={openDock}
          status={[
            {
              label: `ENGINE · ${(status?.provider ?? 'unknown').toUpperCase()}`,
              tone: connected ? 'ok' : 'muted',
            },
            {
              label: voiceMuted ? (voiceSessionActive ? 'MIC · MUTE REQUESTED' : 'MIC · MUTED')
                : voiceSessionActive ? 'MIC · LIVE' : 'MIC · READY',
              tone: voiceMuted ? 'warn' : voiceSessionActive ? 'ok' : 'muted',
            },
            { label: `PROTOCOL · ${status?.version ?? '—'}`, tone: 'accent' },
          ]}
          hints="F4 MUTE  ·  F11 FULLSCREEN  ·  ESC INTERRUPT"
          drawers={{
            setup: (
              <div className="hud-drawer-section">
                <dl className="mark-status-list">
                  <div><dt>Backend</dt><dd>{connected ? (wsOpen ? 'Online (live)' : 'Online (polling)') : 'Offline'}</dd></div>
                  <div><dt>Task planner</dt><dd>{status?.provider ?? 'Unknown'}</dd></div>
                  <div><dt>Voice engine</dt><dd>{geminiReady ? 'Gemini Live' : 'Unavailable'}</dd></div>
                  <div><dt>Execution</dt><dd>{status?.stopped ? 'Stopped' : 'Enabled'}</dd></div>
                  <div><dt>Platform</dt><dd>{system?.os ?? 'Unavailable'}</dd></div>
                </dl>
                <div className="btn-row">
                  <button type="button" className="btn small" onClick={() => openSettings('providers')}>AI providers</button>
                  <button type="button" className="btn small" onClick={() => openSettings('voice')}>Voice</button>
                  <button type="button" className="btn small" onClick={() => openSettings('workspace', 'overview')}>Workspace</button>
                </div>
              </div>
            ),
            controls: (
              <ControlPanel mode="desktop" onNotice={notify} executionBlocked={status?.stopped !== false || stopPending} />
            ),
            look: (
              <LookSettings look={look} prefersReducedMotion={prefersReducedMotion} onChange={setLook} />
            ),
            plugins: (
              <CapabilitiesPanel onNotice={notify} />
            ),
            memory: (
              <MemoryNotes initialDraft={memoryDraft} initialQuery={memoryQuery} />
            ),
            screen: (
              <div className="hud-drawer-section">
                <div className="btn-row">
                  <button type="button" className="btn small" onClick={toggleFullscreen}>Fullscreen</button>
                  <button type="button" className="btn small" onClick={resetHud}>Reset the HUD</button>
                </div>
                <p className="muted">One window: the core, the systems and the dock share a single screen.</p>
              </div>
            ),
          }}
        />

      </main>

      {settingsOpen && (
        <SettingsDialog
          capabilities={capabilities}
          status={status}
          stopPending={stopPending}
          onClose={() => setSettingsOpen(false)}
          onReviewTask={(id) => {
            setSelectedTaskId(id);
            setSettingsOpen(false);
            void refreshAll();
          }}
          onResetHud={resetHud}
          onOpenComputerUse={() => setWorkspaceView('computer')}
          onStop={onStop}
          initialSection={settingsSection}
          memoryDraft={settingsSection === 'memory' ? memoryDraft : ''}
          memoryQuery={settingsSection === 'memory' ? memoryQuery : ''}
          attachmentPanel={<AttachmentPanel attachments={attachments} armed={attachmentsArmed}
            onChange={setAttachments} onArmed={setAttachmentsArmed} />}
          devicesEnabled={devicesAvailable && !voiceSessionActive && !voiceMuted}
          voiceControlsRef={setVoiceSettingsDock}
          showToolReport={workspaceView === 'overview'}
          look={look}
          prefersReducedMotion={prefersReducedMotion}
          onLookChange={setLook}
        >
          <section className="workspace-hub" aria-label="Workspace tools">
            <h3>Workspace</h3>
            <div className="workspace-nav" role="group" aria-label="Workspace views">
              {([
                ['overview', 'Overview'], ['computer', 'Computer Use'], ['browser', 'Browser / Chrome'], ['codex', 'Codex'], ['tasks', 'Tasks & system'],
                ['missions', 'Missions'], ['development', 'Self-development'], ['diagnostics', 'Diagnostics'],
              ] as const).map(([id, label]) => (
                <button key={id} type="button" className="btn small" aria-pressed={workspaceView === id}
                  onClick={() => setWorkspaceView(id)}>{label}</button>
              ))}
            </div>
            {workspaceView === 'overview' && <p className="muted">Pick an area to see its controls. Opening a view never starts work.</p>}
            <div className="workspace-view" hidden={workspaceView !== 'computer'}>
              <ControlPanel mode="desktop" onNotice={notify} executionBlocked={status?.stopped !== false || stopPending} />
            </div>
            {workspaceView === 'browser' && <div className="workspace-view">
              <ControlPanel mode="browser" onNotice={notify} executionBlocked={status?.stopped !== false || stopPending} />
            </div>}
            {workspaceView === 'codex' && <div className="workspace-view"><SelfDevPanel providerOnly="codex" onNotice={notify} /></div>}
            <div className="workspace-view" hidden={workspaceView !== 'tasks'}>
              <LeftPanel system={system} status={status} selectedTaskId={selectedTaskId} onSelectTask={setSelectedTaskId} />
            </div>
            <div className="workspace-view" hidden={workspaceView !== 'missions'}>
              <MissionWorkflowsPanel ownerId={session?.owner_id ?? null} connected={connected} />
            </div>
            <div className="workspace-view" hidden={workspaceView !== 'development'}><SelfDevPanel onNotice={notify} /></div>
            <div className="workspace-view" hidden={workspaceView !== 'diagnostics'}><CapabilitiesPanel onNotice={notify} /></div>
          </section>
        </SettingsDialog>
      )}

      <span className="visually-hidden" data-testid="session-owner">
        {session?.owner_id ?? 'no session'}
      </span>
    </>
  );
}
