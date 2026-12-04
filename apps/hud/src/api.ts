/**
 * Typed loopback API client.
 *
 * Every state change carries the CSRF header. A 401 clears the cached session so the HUD
 * can tell the owner to open a fresh bootstrap URL instead of retrying silently.
 */

import type {
  ApiError,
  AuditResponse,
  Capabilities,
  SessionInfo,
  StatusResponse,
  SystemStats,
  TaskView,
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

export const api = {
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
};
