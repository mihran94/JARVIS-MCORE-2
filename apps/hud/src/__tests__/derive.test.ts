import { describe, expect, it } from 'vitest';

import {
  ALL_STATES,
  UNAVAILABLE_STATES,
  deriveCoreState,
  describeChain,
  formatBytes,
  formatGpu,
  formatPercent,
  formatTime,
  matchLocalCommand,
  matchStudioConfirmation,
} from '../derive';
import type { StatusResponse, TaskSummary } from '../types';

function task(status: TaskSummary['status']): TaskSummary {
  return {
    task_id: `tsk_${status}`,
    status,
    goal: 'check my pc',
    locale: 'en',
    source: 'text',
    created_at: 1,
    updated_at: 1,
    error_code: null,
  };
}

function status(overrides: Partial<StatusResponse> = {}): StatusResponse {
  return {
    provider: 'mock',
    profile: 'lite',
    providers: [],
    stopped: false,
    stopped_at: null,
    stopped_by: null,
    tasks: [],
    counts: { tasks: 0, actions: 0, approvals: 0, evidence: 0, audit_events: 0 },
    audit: { count: 0, chain: { intact: true, broken_at: null, checked: 0 } },
    workspace: 'C:/ws',
    audio: 'not_configured',
    voice: 'not_configured',
    browser: 'not_configured',
    memory: 'not_configured',
    ...overrides,
  };
}

describe('deriveCoreState', () => {
  it('does not claim the backend is unreachable before the first fetch', () => {
    const result = deriveCoreState(null, false, false);
    expect(result.state).toBe('disconnected');
    expect(result.detail).toBe('Connecting to the backend…');
  });

  it('reports disconnected when the backend is unreachable', () => {
    expect(deriveCoreState(status(), false).state).toBe('disconnected');
    expect(deriveCoreState(null, true).state).toBe('disconnected');
    expect(deriveCoreState(status(), false).detail).toContain('unreachable');
  });

  it('reports paused while emergency stop is active', () => {
    const result = deriveCoreState(status({ stopped: true }), true);
    expect(result.state).toBe('paused');
    expect(result.detail).toContain('in-flight work is not undone');
  });

  it('reports working while a task is executing', () => {
    for (const executing of ['RUNNING', 'VERIFYING'] as const) {
      expect(deriveCoreState(status({ tasks: [task(executing)] }), true).state).toBe('working');
    }
  });

  it('reports thinking while a task is planned or awaiting approval', () => {
    for (const planning of ['RECEIVED', 'PLANNED', 'WAITING_APPROVAL', 'QUEUED'] as const) {
      expect(deriveCoreState(status({ tasks: [task(planning)] }), true).state).toBe('thinking');
    }
  });

  it('reports idle when nothing is active', () => {
    expect(deriveCoreState(status({ tasks: [task('SUCCEEDED')] }), true).state).toBe('idle');
  });

  it('prefers paused over working when both are true', () => {
    const result = deriveCoreState(status({ stopped: true, tasks: [task('RUNNING')] }), true);
    expect(result.state).toBe('paused');
  });
});

describe('state legend', () => {
  it('marks listening and speaking unavailable in Phase 1', () => {
    expect(UNAVAILABLE_STATES.has('listening')).toBe(true);
    expect(UNAVAILABLE_STATES.has('speaking')).toBe(true);
    expect(UNAVAILABLE_STATES.has('idle')).toBe(false);
  });

  it('lists every blueprint state', () => {
    expect(ALL_STATES).toEqual([
      'idle',
      'listening',
      'thinking',
      'speaking',
      'working',
      'paused',
      'disconnected',
    ]);
  });
});

describe('formatters', () => {
  it('never turns a missing measurement into a zero', () => {
    expect(formatBytes(null)).toBe('not probed');
    expect(formatPercent(null)).toBe('not probed');
    expect(formatPercent(undefined)).toBe('not probed');
  });

  it('formats byte ranges', () => {
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(1024)).toBe('1.0 KiB');
    expect(formatBytes(1024 ** 3)).toBe('1.0 GiB');
  });

  it('formats percentages to one decimal', () => {
    expect(formatPercent(23.24)).toBe('23.2 %');
  });

  it('formats a GPU list and an unprobed value', () => {
    expect(formatGpu([{ name: 'Quadro M1000M', vram_total_bytes: 2147483648 }])).toBe(
      'Quadro M1000M (2.0 GiB)',
    );
    expect(formatGpu('not_probed')).toBe('not_probed');
  });

  it('describes the audit chain honestly', () => {
    expect(describeChain({ intact: true, broken_at: null, checked: 15 })).toBe('intact (15 checked)');
    expect(describeChain({ intact: false, broken_at: 7, checked: 15 })).toBe('BROKEN at seq 7');
    expect(describeChain(undefined)).toBe('--');
  });

  it('renders a missing timestamp as a placeholder', () => {
    expect(formatTime(null)).toBe('--');
    expect(formatTime(0)).toBe('--');
  });
});

describe('matchLocalCommand', () => {
  it('recognises the blueprint commands', () => {
    expect(matchLocalCommand('show tasks')?.kind).toBe('focus-tasks');
    expect(matchLocalCommand('Jarvis, show tasks')?.kind).toBe('focus-tasks');
    expect(matchLocalCommand('show settings')?.kind).toBe('open-settings');
    expect(matchLocalCommand('stop all tasks')?.kind).toBe('stop-all');
  });

  it('routes mute to closure and unmute to controls requiring a new click', () => {
    expect(matchLocalCommand('mute microphone')?.kind).toBe('mute-voice');
    expect(matchLocalCommand('interrupt')?.kind).toBe('mute-voice');
    expect(matchLocalCommand('unmute microphone')?.kind).toBe('open-voice');
  });

  it('treats anything else as a goal', () => {
    expect(matchLocalCommand('check my PC and create a system report')).toBeNull();
    expect(matchLocalCommand('   ')).toBeNull();
  });
});

it('matches only the requested video workspace in Tamil and English', () => {
  expect(matchLocalCommand('ஜார்விஸ், வீடியோ எடிட்டிங் திற.')?.kind).toBe('open-video-workspace');
  expect(matchLocalCommand('Jarvis, open video workspace')?.kind).toBe('open-video-workspace');
  expect(matchLocalCommand('download and export every video')).toBeNull();
});

it('routes observed Brio check and prepare phrases to distinct commands', () => {
  expect(matchLocalCommand('Jeeves, prepare the Kavalan track.')?.kind).toBe('prepare-studio-episode');
  expect(matchLocalCommand('காவலன் தயார் செய்.')?.kind).toBe('prepare-studio-episode');
  expect(matchLocalCommand('ஜார்விஸ், கேப்கட்டை ஓபன் பண்ணி டிராஃபை செக் பண்ணு.')?.kind).toBe('check-studio-episode');
  expect(matchLocalCommand('Jarvis, check the CapCut draft')?.kind).toBe('check-studio-episode');
  expect(matchLocalCommand('/check-capcut')?.kind).toBe('check-studio-episode');
  expect(matchLocalCommand('prepare another track')).toBeNull();
});

it('requires a named studio confirmation and ignores ambiguous speech', () => {
  expect(matchStudioConfirmation('காவலன் உறுதி.')).toBe('confirm');
  expect(matchStudioConfirmation('Confirm Kavalan')).toBe('confirm');
  expect(matchStudioConfirmation('காவலன் ரத்து')).toBe('cancel');
  expect(matchStudioConfirmation('yes')).toBeNull();
});
