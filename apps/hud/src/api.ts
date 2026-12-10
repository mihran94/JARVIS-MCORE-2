/**
 * Typed loopback API client.
 *
 * Every state change carries the CSRF header. A 401 clears the cached session so the HUD
 * can tell the owner to open a fresh bootstrap URL instead of retrying silently.
 */

import type {
  DotHandoffPreview,
  DotReplyPreview,
  BuiltInPlugin,
  MobileBindAuthorisation,
  MobileBindStatus,
  ApiError,
  Mission,
  Workflow,
  AuditResponse,
  Capabilities,
  ControlApp,
  ControlSession,
  ControlStatus,
  ControlTarget,
  CodingPreview,
  ProviderSettings,
  ProviderSettingsRequest,
  SessionInfo,
  SelfDevBundle,
  SelfDevGaps,
  SelfDevStatus,
  StatusResponse,
  SystemStats,
  TaskView,
  VoiceStatus,
  VoiceTurnRecord,
} from './types';

const CSRF_HEADER = 'X-Jarvis-CSRF';

export class HudError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(message: string, code: string, status: number) {
    super(message);
    this.name = 'HudError';
    this.code = code;
    this.status = status;
  }
}

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = init.method ?? 'GET';
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (method !== 'GET') {
    if (!csrfToken) {
      throw new HudError('No owner session. Open the bootstrap URL printed by run_jarvis.cmd serve.', 'no_session', 0);
    }
    headers.set(CSRF_HEADER, csrfToken);
  }
  if (init.body !== undefined) {
    headers.set('Content-Type', 'application/json');
  }

  let response: Response;
  try {
    response = await fetch(path, { ...init, method, headers, credentials: 'same-origin' });
  } catch {
    throw new HudError('Backend unreachable.', 'network', 0);
  }

  const raw = await response.text();
  let data: unknown = null;
  try {
    data = raw ? JSON.parse(raw) : null;
  } catch {
    data = null;
  }

  if (response.status === 401) {
    csrfToken = null;
    throw new HudError('Session missing or expired. Open the bootstrap URL again.', 'unauthenticated', 401);
  }
  if (!response.ok) {
    const body = data as ApiError | null;
    throw new HudError(
      body?.message ?? response.statusText ?? 'Request failed',
      body?.error_code ?? 'error',
      response.status,
    );
  }
  return data as T;
}

export interface GeminiReply {
  text: string;
  input_text: string;
  audio: string;
  mime_type: string;
  provider: string;
  tier: string;
  capture_closed: boolean;
}

export interface VoiceTurnStatus {
  state: 'opening' | 'capturing' | 'waiting' | 'finished' | 'failed' | 'cancelled';
  transcribed: boolean;
  audio_ready: boolean;
}

interface GeminiStatus {
  ready: boolean;
  reason?: string;
  phase?: 'listening' | 'thinking' | 'idle';
  turn_id?: string;
  last_voice_turn?: VoiceTurnStatus | null;
  reply_audio?: { pcm: string; next_offset: number; more: boolean; interrupted: boolean; speech_ended_at_ms?: number | null };
}

export interface NewsSnapshot {
  items: { headline: string; source: string; published_at: number | null; url: string | null }[];
  updated_at: number | null;
}

export interface PrivateNote {
  memory_id: string;
  content: string;
  updated_at: number;
}

export interface ChatAttachment {
  name: string;
  text: string;
}

export type EditorId = 'vscode' | 'notepad' | 'capcut' | 'aftereffects';
export type MediaEditor = Extract<EditorId, 'capcut' | 'aftereffects'>;
export interface SavedProject { name: string; folder: string; editor: EditorId }

export const api = {
  savedProjects: () => request<{ projects: SavedProject[] }>('/api/workbench/projects'),
  saveProject: (body: SavedProject) => request<{ projects: SavedProject[] }>('/api/workbench/projects', {
    method: 'PUT', body: JSON.stringify(body),
  }),
  removeProject: (name: string) => request<{ projects: SavedProject[] }>(
    `/api/workbench/projects?name=${encodeURIComponent(name)}`, { method: 'DELETE' },
  ),
  exportEditorHandoff: (body: { title: string; target: MediaEditor; timeline: string }) =>
    request<{ path: string }>('/api/workbench/media', { method: 'POST', body: JSON.stringify(body) }),
  checkStudioEpisode: () => request<{
    title: string;
    clip_count: number;
    missing_clips: string[];
    subtitle_status: 'matching' | 'missing' | 'mismatch';
    timeline_matches: boolean;
    verified: boolean;
  }>('/api/workbench/episode/check'),
  prepareStudioEpisode: () => request<{
    title: string;
    status: 'draft_verified' | 'flow_download_required' | 'capcut_edit_required';
    clip_count: number;
    missing_clips: string[];
    restored_clips: string[];
    subtitle_path: string;
    capcut_directory: string;
  }>('/api/workbench/episode/prepare', { method: 'POST' }),
  requestFlow: (url: string) => request<{ task: { task_id: string } }>('/api/control/actions', {
    method: 'POST', body: JSON.stringify({ tool_id: 'control.app_open',
      typed_args: { app_id: 'chrome', flow_url: url } }),
  }),
  requestNotepad: () => request<{ task: { task_id: string } }>('/api/control/actions', {
    method: 'POST', body: JSON.stringify({ tool_id: 'control.app_open', typed_args: { app_id: 'notepad' } }),
  }),
  news: () => request<NewsSnapshot>('/api/news'),
  refreshNews: () => request<NewsSnapshot>('/api/news/refresh', { method: 'POST' }),
  privateNotes: (query = '') => request<{ items: PrivateNote[] }>(
    query ? '/api/memory/notes/search' : '/api/memory/notes',
    query ? { method: 'POST', body: JSON.stringify({ query }) } : undefined,
  ),
  saveNote: (content: string, id?: string) => request<PrivateNote>(
    id ? `/api/memory/notes/${encodeURIComponent(id)}` : '/api/memory/notes',
    { method: id ? 'PUT' : 'POST', body: JSON.stringify({ content }) },
  ),
  deleteNote: (id: string) => request<{ deleted: string }>(`/api/memory/notes/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  geminiStatus: (audioTurn?: string, offset = 0) => request<GeminiStatus>(audioTurn
    ? `/api/gemini/status?audio_turn=${encodeURIComponent(audioTurn)}&offset=${offset}`
    : '/api/gemini/status'),
  geminiTurn: (text: string, deviceId?: string, turnId?: string, live?: true, attachments?: ChatAttachment[]) => request<GeminiReply>('/api/gemini/turn', {
    method: 'POST', body: JSON.stringify({text, device_id: deviceId ?? null, turn_id: turnId ?? null, live, attachments}),
  }),
  geminiHoldTurn: (deviceId: string, turnId: string) => request<GeminiReply>('/api/gemini/turn', {
    method: 'POST', body: JSON.stringify({ device_id: deviceId, turn_id: turnId, hold: true }),
  }),
  finishGeminiHold: (turnId: string) => request<{ accepted: boolean }>('/api/gemini/finish-hold', {
    method: 'POST', body: JSON.stringify({ turn_id: turnId }),
  }),
  cancelGemini: (turnId: string) => request('/api/gemini/cancel', {method: 'POST', body: JSON.stringify({turn_id: turnId})}),

  previewDotHandoff: (link: string, goal: string) => request<DotHandoffPreview>('/api/dot/preview', {
    method: 'POST', body: JSON.stringify({ link, goal }),
  }),
  previewDotReply: (handoffId: string, text: string) => request<DotReplyPreview>('/api/dot/reply', {
    method: 'POST', body: JSON.stringify({ handoff_id: handoffId, text }),
  }),
  plugins: () => request<{plugins: BuiltInPlugin[]}>('/api/plugins'),
  setPlugin: (id: string, enabled: boolean) => request<{plugins: BuiltInPlugin[]}>(`/api/plugins/${encodeURIComponent(id)}`, {
    method: 'PUT', body: JSON.stringify({ enabled }),
  }),
  engineObserve: (adapterId: string, target: ControlTarget, operation: 'inspect' | 'tree' | 'capture' | 'ocr') =>
    request<{result: Record<string, unknown>}>('/api/control/engine/observe', {
      method: 'POST', body: JSON.stringify({adapter_id: adapterId, target, operation}),
    }),
  localQuietHours: () => request<LocalQuietHours>('/api/scheduler/local-quiet-hours'),
  setLocalQuietHours: (enabled: boolean, start: string, end: string) =>
    request<LocalQuietHours>('/api/scheduler/local-quiet-hours', {
      method: 'PUT', body: JSON.stringify({ enabled, start, end }),
    }),
  localRoutines: () => request<{ items: LocalRoutineSummary[] }>('/api/scheduler/local-routines'),
  dueLocalReminders: () => request<{ items: LocalRoutineSummary[] }>('/api/scheduler/due-local-reminders'),
  scheduleLocalReminder: (title: string, dueAt: number, recurrence: 'none' | 'daily' | 'weekly' = 'none', timezone?: string) =>
    request<LocalRoutineSummary>('/api/scheduler/local-routines', {
      method: 'POST', body: JSON.stringify({ title, due_at: dueAt, recurrence, timezone }),
    }),
  markLocalReminderSeen: (scheduleId: string, dueAt: number) => request<LocalRoutineSummary>(
    `/api/scheduler/local-routines/${encodeURIComponent(scheduleId)}/seen`,
    { method: 'POST', body: JSON.stringify({ due_at: dueAt }) },
  ),
  cancelLocalReminder: (scheduleId: string) => request<LocalRoutineSummary>(
    `/api/scheduler/local-routines/${encodeURIComponent(scheduleId)}/cancel`, { method: 'POST' },
  ),
  armLocalWake: (deviceId: string) => request<{ token: string }>('/api/voice/local-wake/arm', {
    method: 'POST', body: JSON.stringify({ device_id: deviceId }),
  }),
  localWakePhase: (token: string) => request<{ phase: string }>(`/api/voice/local-wake/${encodeURIComponent(token)}`),
  listenLocalWake: (token: string) => request<{ status: 'ready' | 'not_detected'; phrase: string | null;
    microphone_closed: boolean }>(`/api/voice/local-wake/${encodeURIComponent(token)}/listen`, { method: 'POST' }),
  cancelLocalWake: (token: string) => request(`/api/voice/local-wake/${encodeURIComponent(token)}`, { method: 'DELETE', keepalive: true }),
  localSpeechStatus: () => request<{ configured: boolean; reason: string; code: string }>('/api/voice/offline-stt'),
  transcribeLocalWav: (audio: string, language: 'auto' | 'en' | 'fr' | 'ta') =>
    request<{ text: string; language: string; engine: string }>('/api/voice/offline-stt', {
      method: 'POST', body: JSON.stringify({ audio, language }),
    }),
  localAudioPreference: () => request<{enabled: boolean; active_this_launch: boolean; restart_required: boolean}>('/api/voice/local-audio'),
  setLocalAudioPreference: (enabled: boolean) => request<{enabled: boolean; active_this_launch: boolean; restart_required: boolean}>('/api/voice/local-audio', {
    method: 'PUT', body: JSON.stringify({ enabled }),
  }),
  audioDevices: () => request<{devices: {device_id: string; name: string}[]; preferred_input: string | null}>('/api/voice/devices'),
  checkMicrophone: (deviceId: string) => request<{device_id: string; passed: boolean; ended_closed: boolean; provider_calls: number}>('/api/voice/microphone/check', {
    method: 'POST', body: JSON.stringify({device_id: deviceId}),
  }),
  missions: () => request<{ missions: Mission[] }>('/api/missions'),
  createMission: (goal: string, checkpoints: string[]) =>
    request<Mission>('/api/missions', {
      method: 'POST', body: JSON.stringify({ goal, checkpoints }),
    }),
  advanceMission: (mission: Mission, checkpointId: string) =>
    request(`/api/missions/${encodeURIComponent(mission.mission_id)}/advance`, {
      method: 'POST', body: JSON.stringify({ expected_plan_version: mission.plan_version, checkpoint_id: checkpointId }),
    }),
  recoverMission: (id: string) => request(`/api/missions/${encodeURIComponent(id)}/recover`, { method: 'POST' }),
  resumeMission: (id: string) => request<Mission>(`/api/missions/${encodeURIComponent(id)}/resume`, { method: 'POST' }),
  cancelMission: (id: string) => request<Mission>(`/api/missions/${encodeURIComponent(id)}/cancel`, {
    method: 'POST', body: JSON.stringify({ reason: 'Owner cancelled from the HUD' }),
  }),
  completeMission: (id: string) =>
    request<Mission>(`/api/missions/${encodeURIComponent(id)}/complete`, { method: 'POST' }),
  workflows: () => request<{ workflows: Workflow[] }>('/api/workflows'),
  proposeWorkflow: (name: string, steps: string[]) =>
    request<Workflow>('/api/workflows', {
      method: 'POST', body: JSON.stringify({ name, steps, source: 'owner' }),
    }),
  approveWorkflow: (workflow: Workflow, ownerId: string) =>
    request<Workflow>(`/api/workflows/${encodeURIComponent(workflow.workflow_id)}/approve`, {
      method: 'POST', body: JSON.stringify({ owner_id: ownerId, expected_version: workflow.version }),
    }),
  rejectWorkflow: (workflow: Workflow, ownerId: string) =>
    request<Workflow>(`/api/workflows/${encodeURIComponent(workflow.workflow_id)}/reject`, {
      method: 'POST', body: JSON.stringify({ owner_id: ownerId, expected_version: workflow.version }),
    }),
  publishWorkflowVersion: (id: string, version: number, name: string, steps: string[]) =>
    request<Workflow>(`/api/workflows/${encodeURIComponent(id)}/versions`, {
      method: 'POST', body: JSON.stringify({ name, steps, expected_version: version }),
    }),
  deleteWorkflow: (workflow: Workflow, ownerId: string) =>
    request<{ deleted: string }>(`/api/workflows/${encodeURIComponent(workflow.workflow_id)}`, {
      method: 'DELETE', body: JSON.stringify({ owner_id: ownerId, expected_version: workflow.version }),
    }),
  setWorkflowEnabled: (id: string, enabled: boolean) =>
    request<Workflow>(`/api/workflows/${encodeURIComponent(id)}/${enabled ? 'enable' : 'disable'}`, {
      method: 'POST',
    }),
  workflowVersions: (id: string) => request<{
    versions: Array<{ content_version: number; name: string; steps: string[] }>;
  }>(`/api/workflows/${encodeURIComponent(id)}/versions`),
  session: () => request<SessionInfo>('/api/session'),
  status: () => request<StatusResponse>('/api/status'),
  system: () => request<SystemStats>('/api/system'),
  capabilities: () => request<Capabilities>('/api/capabilities'),
  audit: (limit = 40) => request<AuditResponse>(`/api/audit?limit=${limit}`),
  task: (taskId: string) => request<TaskView>(`/api/tasks/${encodeURIComponent(taskId)}`),

  createTask: (goal: string, locale = 'en', source = 'text') =>
    request<TaskView>('/api/tasks', { method: 'POST', body: JSON.stringify({ goal, locale, source }) }),
  runTask: (taskId: string) =>
    request<TaskView>(`/api/tasks/${encodeURIComponent(taskId)}/run`, { method: 'POST' }),
  cancelTask: (taskId: string) =>
    request<TaskView>(`/api/tasks/${encodeURIComponent(taskId)}/cancel`, { method: 'POST' }),
  approveAction: (actionId: string, actionHash: string) =>
    request<TaskView>(`/api/actions/${encodeURIComponent(actionId)}/approve`, {
      method: 'POST',
      body: JSON.stringify({ action_hash: actionHash }),
    }),
  denyAction: (actionId: string) =>
    request<TaskView>(`/api/actions/${encodeURIComponent(actionId)}/deny`, { method: 'POST' }),
  emergencyStop: () => request<StatusResponse>('/api/emergency-stop', { method: 'POST' }),
  emergencyResume: () => request<StatusResponse>('/api/emergency-resume', { method: 'POST' }),

  // ---------------------------------------------------------------- providers
  providers: () =>
    request<{ providers: ProviderSettings[]; live_requests_possible: boolean }>('/api/providers'),
  previewCodingDraft: (providerId: string, message: string) =>
    request<CodingPreview>(
      `/api/providers/${encodeURIComponent(providerId)}/coding-preview`,
      { method: 'POST', body: JSON.stringify({ message }) },
    ),
  requestCodingDraft: (providerId: string, approvalId: string) =>
    request<{ status: string; model: string | null; reply: string | null }>(
      `/api/providers/${encodeURIComponent(providerId)}/coding-draft`,
      { method: 'POST', body: JSON.stringify({ approval_id: approvalId }) },
    ),
  updateProvider: (providerId: string, body: ProviderSettingsRequest) =>
    request<{ provider: ProviderSettings }>(`/api/providers/${encodeURIComponent(providerId)}`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  // ------------------------------------------------------------------ control
  controlStatus: () => request<ControlStatus>('/api/control/status'),
  controlApps: () => request<{ apps: ControlApp[] }>('/api/control/apps'),
  controlTargets: (adapter?: string) =>
    request<{ adapter_id: string; targets: ControlTarget[] }>(
      `/api/control/targets${adapter ? `?adapter=${encodeURIComponent(adapter)}` : ''}`,
    ),
  requestBrowserNavigation: (adapterId: string, target: ControlTarget, url: string) => request<TaskView>('/api/control/actions', {
    method: 'POST', body: JSON.stringify({ tool_id: 'control.browser_navigate', typed_args: {
      target, adapter_id: adapterId, url,
    } }),
  }),
  requestPublicSearchRead: (navigationTaskId: string) => request<TaskView>(
    `/api/control/public-search/${encodeURIComponent(navigationTaskId)}/read-task`, { method: 'POST' },
  ),
  requestWindowsFocus: (target: ControlTarget) => request<TaskView>('/api/control/actions', {
    method: 'POST', body: JSON.stringify({ tool_id: 'control.window', typed_args: {
      target, adapter_id: 'windows', close: false,
    } }),
  }),
  startControlSession: (body: {
    allowed_apps: string[];
    allowed_origins: string[];
    allowed_categories: string[];
    ttl_seconds?: number;
    max_actions?: number;
  }) => request<ControlSession>('/api/control/session', { method: 'POST', body: JSON.stringify(body) }),
  stopControlSession: () => request<ControlSession | { state: string }>('/api/control/session/stop', { method: 'POST' }),
  pauseControlSession: () => request<ControlSession | { state: string }>('/api/control/session/pause', { method: 'POST' }),
  resumeControlSession: () => request<ControlSession | { state: string }>('/api/control/session/resume', { method: 'POST' }),
  controlEmergencyStop: () => request<Record<string, unknown>>('/api/control/emergency-stop', { method: 'POST' }),
  controlCapture: (body: { target: Record<string, unknown>; label?: string }) =>
    request<Record<string, unknown>>('/api/control/capture', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  // ------------------------------------------------------------------ mobile
  mobilePairingReview: () => request<MobilePairingReview>('/api/mobile/pairing-review'),
  approveReadOnlyPhone: (requestId: string, confirmation: string) =>
    request<MobilePairingCode>(`/api/mobile/pairing-review/${encodeURIComponent(requestId)}/approve`, {
      method: 'POST', body: JSON.stringify({ confirmed_request_id: confirmation }),
    }),
  mobileBindStatus: () => request<MobileBindStatus>('/api/mobile/bind'),
  authoriseMobileBind: (body: { host: string; reason: string; ttl_seconds?: number }) =>
    request<MobileBindAuthorisation>('/api/mobile/bind/authorise', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  revokeMobileBind: (body: { host: string }) =>
    request<MobileBindAuthorisation>('/api/mobile/bind/revoke', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  // --------------------------------------------------- delivered phases (read-only)
  extendedCapabilities: () => request<Record<string, unknown>>('/api/capabilities/extended'),

  // ------------------------------------------------------------------- voice
  voiceStatus: () => request<VoiceStatus>('/api/voice/status'),
  voiceTurn: (text: string, wake = 'auto') =>
    request<VoiceTurnRecord>('/api/voice/turn', {
      method: 'POST',
      body: JSON.stringify({ text, wake }),
    }),

  // ------------------------------------------------------------------ selfdev
  selfDevStatus: () => request<SelfDevStatus>('/api/selfdev/status'),
  selfDevGaps: () => request<SelfDevGaps>('/api/selfdev/gaps'),
  selfDevProviders: () => request<{ providers: SelfDevStatus['providers'] }>('/api/selfdev/providers'),
  runSelfDev: (body: { gap_id?: string | null; provider_id?: string; max_retries?: number }) =>
    request<SelfDevBundle>('/api/selfdev/run', { method: 'POST', body: JSON.stringify(body) }),
};


export interface LocalQuietHours {
  enabled: boolean;
  start: string;
  end: string;
  active: boolean;
}

export interface LocalRoutineSummary {
  schedule_id: string;
  kind: string;
  title: string;
  due_at: number;
  recurrence: string;
  timezone?: string;
  can_mark_seen?: boolean;
  can_cancel: boolean;
}


export interface MobilePairingReview {
  requests: { request_id: string; label: string; expires_at: number }[];
  devices: { device_id: string; label: string; active: boolean; scopes: string[] }[];
  can_pair: boolean;
}

export interface MobilePairingCode {
  request_id: string;
  code: string;
  expires_at: number;
}
