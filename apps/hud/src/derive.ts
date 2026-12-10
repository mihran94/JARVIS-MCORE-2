/**
 * Pure derivations and formatters.
 *
 * Kept free of React and DOM so they can be unit tested directly, and so the rule that
 * "no status on screen is invented" is checkable in one place.
 */

import type { CoreState, StatusResponse, SystemStats, TaskSummary, TaskView } from './types';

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

/**
 * A load the backend measured, as a percentage and as the figure behind it.
 *
 * A load that was not measured is `null`, never zero: a gauge that cannot
 * read must not look like an idle machine.
 */
export interface Load {
  percent: number | null;
  text: string;
}

/** How full the system disk is. */
export function diskLoad(system: SystemStats | null): Load {
  const total = system?.disk_total_bytes ?? 0;
  if (!system || total <= 0) return { percent: null, text: 'N/A' };
  const used = Math.max(0, total - Math.max(0, system.disk_free_bytes));
  return { percent: Math.min(100, (used / total) * 100), text: formatBytes(used) };
}

/**
 * How full the graphics memory is.
 *
 * The backend measures the card's memory, not its load, so this is the one
 * number the GPU gauge can honestly show.
 */
export function gpuLoad(system: SystemStats | null): Load {
  const gpu = system?.gpu;
  if (!gpu || gpu === 'none_detected' || gpu === 'not_probed' || gpu.length === 0) {
    return { percent: null, text: 'N/A' };
  }
  const total = gpu.reduce((sum, device) => sum + Math.max(0, device.vram_total_bytes), 0);
  const free = gpu.reduce((sum, device) => sum + Math.max(0, device.vram_free_bytes), 0);
  if (total <= 0) return { percent: null, text: 'N/A' };
  const used = Math.max(0, total - free);
  return { percent: Math.min(100, (used / total) * 100), text: formatBytes(used) };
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
  kind: 'focus-tasks' | 'show-tool-report' | 'open-computer-use' | 'open-settings' | 'stop-all' | 'mute-voice' | 'open-voice' | 'open-video-workspace' | 'prepare-studio-episode' | 'check-studio-episode';
  message: string;
}

export const LOCAL_COMMANDS: readonly LocalCommand[] = [
  {
    pattern: /^(?:(?:jarvis|jeeves|ஜார்விஸ்)[,،]?\s*)?(?:prepare\s+(?:the\s+)?(?:kaavalan|kavalan)\s+(?:episode|draft|track)|(?:kaavalan|kavalan)\s+draft\s+ready\s+pannu|காவலன்\s+(?:டிராஃப்ட்|டிராப்ட்|டிராஃப்டை|டிராப்டை|டிராக்|டிராக்கை)\s+தயார்\s+(?:செய்|பண்ணு)|காவலன்\s+தயார்\s+செய்)[-.!।]?$/i,
    kind: 'prepare-studio-episode',
    message: 'Preparing the episode media and Tamil subtitle file. The CapCut draft will not be edited or exported.',
  },
  {
    pattern: /^(?:(?:jarvis|jeeves|ஜார்விஸ்)[,،]?\s*)?(?:\/check-capcut|check\s+(?:the\s+)?capcut\s+draft|(?:கேப்கட்(?:டை|டில்)?|capcut)\s+(?:ஓபன்\s+பண்ணி\s+)?(?:டிராஃப்ட்(?:டை)?|டிராப்ட்(?:டை)?|டிராஃபை|draft)\s+(?:செக்\s+பண்ணு|சரிபார்))[-.!।]?$/i,
    kind: 'check-studio-episode',
    message: 'Checking the episode clips, Tamil subtitles and saved CapCut draft.',
  },
  {
    pattern: /^(?:(?:jarvis|ஜார்விஸ்)[,،]?\s*)?(?:open\s+(?:the\s+)?video\s+workspace|video\s+editing\s+open\s+pannu|வீடியோ\s+எடிட்டிங்\s+திற(?:க்கவும்)?|காவலன்\s+வீடியோ\s+வேலைப்பகுதியைத்\s+திற)[.!।]?$/i,
    kind: 'open-video-workspace',
    message: 'Video editors opened. Review the Flow project and prepare editable Tamil captions for CapCut here.',
  },
  {
    pattern: /^(?:(?:jarvis|ஜார்விஸ்)[,،]?\s*)?(?:open (?:the )?computer (?:use|control)|computer (?:use|control) (?:open pannu|திற|திறந்து காட்டு))[.!?]?$/i,
    kind: 'open-computer-use',
    message: 'Computer Use opened. No control session was started.',
  },
  {
    pattern: /^(?:(?:jarvis|ஜார்விஸ்)[,،]?\s*)?(?:show (?:the )?tool report|tool report kaatu|tool report காட்டு)[.!?]?$/i,
    kind: 'show-tool-report',
    message: 'Tool report opened in Workspace. Use Copy tool report to copy it.',
  },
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

export function matchStudioConfirmation(text: string): 'confirm' | 'cancel' | null {
  const spoken = text.trim().toLowerCase().replace(/[.!?।]+$/, '').trim();
  if (/^(?:confirm (?:kaavalan|kavalan)|காவலன் உறுதி|காவலன் உறுதி செய்)$/.test(spoken)) return 'confirm';
  if (/^(?:cancel (?:kaavalan|kavalan)|காவலன் ரத்து|காவலன் ரத்து செய்)$/.test(spoken)) return 'cancel';
  return null;
}

export function matchLocalCommand(text: string): LocalCommand | null {
  const trimmed = text.trim();
  if (!trimmed) return null;
  return LOCAL_COMMANDS.find((command) => command.pattern.test(trimmed)) ?? null;
}


/** Match the exact registered local workflows before any Gemini or attachment routing. */
export function localWorkflowGoal(text: string): string | null {
  const goal = text.normalize('NFC').trim()
    .replace(/^(?:(?:hey|hi)\s+jarvis|ஹே\s+ஜார்விஸ்)(?:[\s,!:]+|$)/iu, '')
    .trim().replace(/\s+/gu, ' ').replace(/[.!?]+$/u, '').toLowerCase();
  return [
    '/system-status',
    'show my pc status',
    'pc status sollu',
    'கணினி நிலையைச் சொல்',
    '/agent-check',
    'check my pc and workspace',
    'pc and workspace check pannu',
    'கணினியையும் வேலை கோப்பகத்தையும் சரிபார்',
    '/snapshot',
    'check my pc and save a verified system snapshot',
    'pc check panni verified system snapshot save pannu',
    'கணினியைச் சரிபார்த்து உறுதிசெய்த கணினி நிலையைச் சேமி',
  ].includes(goal) ? goal : null;
}


export function localSystemStatusReply(view: TaskView): string | null {
  const action = view.actions.length === 1 ? view.actions[0] : null;
  if (view.task.status !== 'SUCCEEDED' || view.task.provider_id !== 'local-workflow' ||
    action?.tool_id !== 'system.stats' || action.result?.status !== 'succeeded' ||
    !action.evidence.some(item => item.verifier === 'system.stats/1' && item.result === 'pass')) return null;
  const stats = action.result.output.stats;
  if (!stats || typeof stats !== 'object') return null;
  const value = stats as Record<string, unknown>;
  const pct = (n: unknown) => typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 100
    ? formatPercent(n) : '—';
  const free = typeof value.disk_free_bytes === 'number' && Number.isFinite(value.disk_free_bytes) &&
    value.disk_free_bytes >= 0 ? formatBytes(value.disk_free_bytes) : '—';
  const tamil = view.task.locale === 'ta' || view.task.locale === 'tanglish';
  const heading = tamil ? 'கணினி நிலை' : view.task.locale === 'fr' ? 'État du PC' : 'PC status';
  return `${heading} · CPU ${pct(value.cpu_percent)} · RAM ${pct(value.ram_percent)} · ${tamil
    ? 'காலி இடம்' : view.task.locale === 'fr' ? 'Espace libre' : 'Disk free'} ${free}`;
}


/** Summarize only the verified results of the two pinned local specialists. */
export function localAgentCheckReply(view: TaskView): string | null {
  if (view.task.status !== 'SUCCEEDED' || view.task.provider_id !== 'local-workflow' ||
    view.actions.length !== 2) return null;
  const [diagnostics, workspace] = view.actions;
  if (diagnostics.tool_id !== 'system.stats' || workspace.tool_id !== 'workspace.health' ||
    diagnostics.risk !== 'R0' || workspace.risk !== 'R0' ||
    workspace.result?.status !== 'succeeded' ||
    !workspace.evidence.some(item => item.verifier === 'workspace.health/1' && item.result === 'pass')) return null;
  const pc = localSystemStatusReply({ ...view, actions: [diagnostics] });
  const result = workspace.result.output.workspace_health;
  if (!pc || !result || typeof result !== 'object') return null;
  const facts = result as Record<string, unknown>;
  if (facts.directory_observed !== true || typeof facts.free_bytes !== 'number' ||
    !Number.isFinite(facts.free_bytes) || facts.free_bytes < 0) return null;
  const free = formatBytes(facts.free_bytes);
  const tamil = view.task.locale === 'ta' || view.task.locale === 'tanglish';
  if (tamil) return `2 local agents சரிபார்த்தன.
கணினி: ${pc}
வேலை கோப்பகம்: ${free} காலி. Report file எழுதல.`;
  if (view.task.locale === 'fr') return `Deux agents locaux ont vérifié ces données.
PC : ${pc}
Dossier de travail : ${free} libres. Aucun rapport créé.`;
  return `Two local agents verified these readings.
Diagnostics: ${pc}
Workspace: ${free} free. No report file created.`;
}
