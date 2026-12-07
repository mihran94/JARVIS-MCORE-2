/**
 * Pure derivations and formatters.
 *
 * Kept free of React and DOM so they can be unit tested directly, and so the rule that
 * "no status on screen is invented" is checkable in one place.
 */

import type { CoreState, StatusResponse, TaskSummary } from './types';

/** States the Phase 1 HUD can actually enter. Listening and speaking need audio. */
export const UNAVAILABLE_STATES: ReadonlySet<CoreState> = new Set<CoreState>(['listening', 'speaking']);

export const ALL_STATES: readonly CoreState[] = [
  'idle',
  'listening',
  'thinking',
  'speaking',
  'working',
  'paused',
  'disconnected',
];

const PLANNING: ReadonlySet<TaskSummary['status']> = new Set([
  'RECEIVED',
  'PLANNED',
  'WAITING_APPROVAL',
  'QUEUED',
]);

const EXECUTING: ReadonlySet<TaskSummary['status']> = new Set(['RUNNING', 'VERIFYING']);

/**
 * Derive the core state from backend data only. Never from a timer or an animation.
 *
 * `loaded` distinguishes "nothing has been fetched yet" from "a fetch failed", so the
 * first paint does not claim the backend is unreachable when nothing has been tried.
 */
export function deriveCoreState(
  status: StatusResponse | null,
  connected: boolean,
  loaded = true,
): { state: CoreState; detail: string } {
  if (!loaded) {
    return { state: 'disconnected', detail: 'Connecting to the backend…' };
  }
  if (!connected || status === null) {
    return { state: 'disconnected', detail: 'Backend unreachable. No status is shown.' };
  }
  if (status.stopped) {
    return {
      state: 'paused',
      detail: 'Emergency stop active. New dispatch is blocked; in-flight work is not undone.',
    };
  }
  const tasks = status.tasks ?? [];
  if (tasks.some((task) => EXECUTING.has(task.status))) {
    return { state: 'working', detail: 'Executing an approved task through the tool broker.' };
  }
  if (tasks.some((task) => PLANNING.has(task.status))) {
    return { state: 'thinking', detail: 'A task is planned, queued or awaiting your approval.' };
  }
  return { state: 'idle', detail: 'No active task. Type a goal below.' };
}

const BYTE_UNITS = ['B', 'KiB', 'MiB', 'GiB', 'TiB'] as const;

export function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return 'not probed';
  let amount = Number(value);
  let index = 0;
  while (amount >= 1024 && index < BYTE_UNITS.length - 1) {
    amount /= 1024;
    index += 1;
  }
  return `${amount.toFixed(index === 0 ? 0 : 1)} ${BYTE_UNITS[index]}`;
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) return 'not probed';
  return `${Number(value).toFixed(1)} %`;
}

export function formatTime(timestamp: number | null | undefined): string {
  if (!timestamp) return '--';
  return new Date(timestamp * 1000).toLocaleString();
}

export function formatGpu(gpu: StatusResponse extends never ? never : unknown): string {
  if (Array.isArray(gpu) && gpu.length > 0) {
    const first = gpu[0] as { name?: string; vram_total_bytes?: number };
    return `${first.name ?? 'unknown'} (${formatBytes(first.vram_total_bytes ?? null)})`;
  }
  return String(gpu);
}

export function describeChain(chain: { intact: boolean; broken_at: number | null; checked: number } | undefined): string {
  if (!chain) return '--';
  return chain.intact ? `intact (${chain.checked} checked)` : `BROKEN at seq ${chain.broken_at}`;
}

/**
 * Local commands the HUD answers itself. Anything else is submitted as a goal.
 * Microphone, mute and barge-in are reported as unavailable rather than pretended.
 */
export interface LocalCommand {
  pattern: RegExp;
  kind: 'focus-tasks' | 'open-settings' | 'stop-all' | 'mute-voice' | 'open-voice';
  message: string;
}

export const LOCAL_COMMANDS: readonly LocalCommand[] = [
  {
    pattern: /^(jarvis,?\s*)?show\s+tasks$/i,
    kind: 'focus-tasks',
    message: 'Task queue opened in Workspace.',
  },
  {
    pattern: /^(jarvis,?\s*)?show\s+settings$/i,
    kind: 'open-settings',
    message: 'Settings opened.',
  },
  {
    pattern: /^(jarvis,?\s*)?stop\s+all\s+tasks$/i,
    kind: 'stop-all',
    message: 'Emergency stop engaged.',
  },
  {
    pattern: /^(jarvis,?\s*)?(mute\s+microphone|interrupt)$/i,
    kind: 'mute-voice',
    message: 'Voice closed. Stop requested; buffered output discarded.',
  },
  {
    pattern: /^(jarvis,?\s*)?unmute\s+microphone$/i,
    kind: 'open-voice',
    message: 'Voice controls opened. Click Talk to start a fresh turn.',
  },
];

export function matchLocalCommand(text: string): LocalCommand | null {
  const trimmed = text.trim();
  if (!trimmed) return null;
  return LOCAL_COMMANDS.find((command) => command.pattern.test(trimmed)) ?? null;
}
