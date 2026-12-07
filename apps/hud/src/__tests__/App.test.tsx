import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../App';
import { MODE_STORAGE_KEY } from '../design/placement';
import type { StatusResponse, SystemStats } from '../types';

const SYSTEM: SystemStats = {
  os: 'Windows',
  os_release: '10',
  os_version: '10.0.19045',
  machine: 'AMD64',
  python: '3.12.4',
  logical_cpus: 8,
  physical_cores: 4,
  cpu_percent: 23.2,
  ram_total_bytes: 34249461760,
  ram_available_bytes: 17948745728,
  ram_percent: 47.6,
  disk_anchor: 'C:/ws',
  disk_total_bytes: 510099714048,
  disk_free_bytes: 278967836672,
  gpu: [{ name: 'Quadro M1000M', vram_total_bytes: 2147483648, vram_free_bytes: 2105344000, driver: '513.63' }],
  vram_bytes: 2147483648,
  profile: 'lite',
  profile_reason: 'below Hybrid: physical cores 4 < 8; RAM 31.9 GiB < 32 GiB',
  probes: { psutil: true, pynvml: true },
  audio: 'not_probed',
  network: 'not_probed',
  provider: 'mock',
  network_requests: false,
};

const STATUS: StatusResponse = {
  provider: 'mock',
  profile: 'lite',
  providers: [
    {
      provider_id: 'mock',
      selected: true,
      title: 'Deterministic mock planner (no AI inference)',
      inference: false,
      network: false,
      live_audio: false,
      streaming: false,
      languages: ['en'],
      healthy: true,
      detail: 'local rule-based planner',
    },
  ],
  stopped: false,
  stopped_at: null,
  stopped_by: null,
  tasks: [],
  counts: { tasks: 0, actions: 0, approvals: 0, evidence: 0, audit_events: 3 },
  audit: { count: 3, chain: { intact: true, broken_at: null, checked: 3 } },
  workspace: 'C:/ws',
  audio: 'not_configured',
  voice: 'not_configured',
  browser: 'not_configured',
  memory: 'not_configured',
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function stubFetch(overrides: Record<string, unknown> = {}) {
  const routes: Record<string, unknown> = {
    '/api/session': { owner_id: 'local-owner', csrf_token: 'csrf-token', expires_at: Date.now() / 1000 + 300 },
    '/api/status': STATUS,
    '/api/missions': { missions: [] },
    '/api/workflows': { workflows: [] },
    '/api/system': SYSTEM,
    '/api/capabilities': {
      phase: 1,
      profile: 'lite',
      tools: [],
      providers: [],
      risk_policy: {},
      limits: {
        max_actions: 8,
        max_tool_calls: 16,
        max_runtime_seconds: 120,
        max_cost: 0,
        max_output_bytes: 1048576,
      },
      locales: ['en', 'fr', 'ta', 'tanglish'],
      not_configured: ['voice', 'browser'],
    },
    '/api/audit?limit=40': { chain: STATUS.audit.chain, count: 3, events: [] },
    ...overrides,
  };

  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input.toString();
    const key = Object.keys(routes).find((route) => url.startsWith(route));
    if (!key) return jsonResponse({ error_code: 'not_found', message: url }, 404);
    return jsonResponse(routes[key]);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

class FakeSocket extends EventTarget {
  static latest: FakeSocket;
  constructor() {
    super();
    FakeSocket.latest = this;
  }
  close(): void {}
}

beforeEach(() => {
  window.localStorage?.removeItem(MODE_STORAGE_KEY);
  vi.stubGlobal('WebSocket', FakeSocket);
  vi.stubGlobal('scrollIntoView', vi.fn());
  Element.prototype.scrollIntoView = vi.fn();
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };

});

afterEach(() => {
  window.localStorage?.removeItem(MODE_STORAGE_KEY);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('App', () => {
  it('renders real backend values and labels the mock provider', async () => {
    stubFetch();
    render(<App />);

    await waitFor(() => expect(screen.getByText('JARVIS M-CORE 2.0')).toBeInTheDocument());

    expect(await screen.findByText(/Provider: mock \(no AI inference\)/)).toBeInTheDocument();
    expect(screen.getByText('Execution: enabled')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Workspace' }));
    expect(screen.getByText(/23\.2 % of 8 logical/)).toBeInTheDocument();
    expect(screen.getByText(/47\.6 % of 31\.9 GiB/)).toBeInTheDocument();
    expect(screen.getByText(/Quadro M1000M \(2\.0 GiB\)/)).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'System and queue' })).getByText('lite')).toBeInTheDocument();
    expect(screen.getByText(/below Hybrid: physical cores 4 < 8/)).toBeInTheDocument();
    expect(screen.getByText('intact (3 checked)')).toBeInTheDocument();
  });

  it('shows idle with no active task', async () => {
    stubFetch();
    render(<App />);
    expect(await screen.findByText('IDLE')).toBeInTheDocument();
    expect(screen.getByText('No active task. Type a goal below.')).toBeInTheDocument();
  });

  it('shows paused and a resume control while emergency stop is active', async () => {
    stubFetch({ '/api/status': { ...STATUS, stopped: true } });
    render(<App />);
    expect(await screen.findByText('PAUSED')).toBeInTheDocument();
    // The bottom bar and the control panel both have an emergency stop, so scope the
    // assertion to the bottom bar.
    const footer = document.querySelector('footer') as HTMLElement;
    expect(within(footer).getByRole('button', { name: 'Resume execution' })).toBeInTheDocument();
    expect(within(footer).queryByRole('button', { name: 'Emergency stop' })).not.toBeInTheDocument();
  });

  it('marks listening and speaking as unavailable', async () => {
    stubFetch();
    render(<App />);
    await screen.findByText('IDLE');
    const listening = document.querySelector('.state-legend li[data-state="listening"]');
    const speaking = document.querySelector('.state-legend li[data-state="speaking"]');
    const idle = document.querySelector('.state-legend li[data-state="idle"]');
    expect(listening?.getAttribute('data-available')).toBe('false');
    expect(speaking?.getAttribute('data-available')).toBe('false');
    expect(idle?.getAttribute('data-available')).toBe('true');
    expect(idle?.getAttribute('data-active')).toBe('true');
  });

  it('labels absent capabilities as not configured rather than working', async () => {
    stubFetch();
    render(<App />);
    await screen.findByText('IDLE');
    expect(screen.queryByRole('button', { name: 'Live voice: off' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Stop speaking: not configured' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancel task' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Stage files: not configured' })).not.toBeInTheDocument();
    expect(screen.getByText(/No external data source is connected in Phase 1/)).toBeInTheDocument();
  });

  it('shows an owner-session notice when the session is missing', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => jsonResponse({ error_code: 'unauthenticated', message: 'no session' }, 401)),
    );
    render(<App />);
    expect(await screen.findByText(/No owner session/)).toBeInTheDocument();
  });

  it('shows disconnected when the backend is unreachable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new Error('network down');
      }),
    );
    render(<App />);
    expect(await screen.findByText('DISCONNECTED')).toBeInTheDocument();
    expect(screen.getByText('Backend: offline')).toBeInTheDocument();
  });
});

  it('releases the camera on socket loss and stays off on reconnect', async () => {
    const track = Object.assign(new EventTarget(), { readyState: 'live', stop: vi.fn() });
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [track], getVideoTracks: () => [track], getAudioTracks: () => [],
    });
    const original = Object.getOwnPropertyDescriptor(navigator, 'mediaDevices');
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } });
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible');
    stubFetch();

    const view = render(<App />);
    try {
      await waitFor(() => expect(screen.getByTestId('session-owner')).toHaveTextContent('local-owner'));
      const start = () => screen.getByRole('button', { name: 'Start camera' });
      expect(start()).toBeDisabled();
      act(() => FakeSocket.latest.dispatchEvent(new Event('open')));
      await waitFor(() => expect(start()).toBeEnabled());
      fireEvent.click(start());
      await screen.findByText(/Starting camera/);
      const video = screen.getByLabelText<HTMLVideoElement>('Local camera video');
      fireEvent.playing(video);

      vi.useFakeTimers();
      act(() => FakeSocket.latest.dispatchEvent(new Event('close')));
      expect(track.stop).toHaveBeenCalledTimes(1);
      expect(video.srcObject).toBeNull();
      expect(start()).toBeDisabled();
      act(() => vi.advanceTimersByTime(3000));
      act(() => FakeSocket.latest.dispatchEvent(new Event('open')));
      expect(start()).toBeEnabled();
      expect(video.srcObject).toBeNull();
      expect(getUserMedia).toHaveBeenCalledTimes(1);
    } finally {
      view.unmount();
      vi.useRealTimers();
      if (original) Object.defineProperty(navigator, 'mediaDevices', original);
      else Reflect.deleteProperty(navigator, 'mediaDevices');
    }
  });

  it('uses one workspace even when a legacy compact preference is stored', async () => {
    vi.stubGlobal('localStorage', { getItem: () => 'compact', removeItem: vi.fn() });
    stubFetch();
    render(<App />);
    await screen.findByText('IDLE');
    expect(screen.getByRole('main', { name: 'JARVIS workspace' })).toBeInTheDocument();
    expect(screen.queryByTestId('mode-toggle')).not.toBeInTheDocument();
    expect(screen.queryByTestId('compact-corner')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^Voice$/ }));
    expect(screen.getByRole('region', { name: 'Voice controls' })).toBeInTheDocument();
    expect(screen.queryByRole('dialog', { name: 'Voice controls' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^Close$/ }));
    expect(screen.queryByRole('region', { name: 'Voice controls' })).not.toBeInTheDocument();
  });

describe('disconnect, reconnect and long content', () => {
  it('shows no invented telemetry while the backend is unreachable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new Error('network down');
      }),
    );
    render(<App />);
    expect(await screen.findByText('DISCONNECTED')).toBeInTheDocument();
    // A missing fact is reported as missing, never as a number.
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Workspace' }));
    expect(screen.getByText('No system data yet.')).toBeInTheDocument();
    expect(screen.queryByText(/of 8 logical/)).not.toBeInTheDocument();
  });

  it('recovers when the backend comes back', async () => {
    const working = stubFetch();
    let down = true;
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        if (down) throw new Error('network down');
        // The route stub answers on the path alone.
        return working(input);
      }),
    );
    render(<App />);
    expect(await screen.findByText('DISCONNECTED')).toBeInTheDocument();
    expect(screen.getByText('Backend: offline')).toBeInTheDocument();

    down = false;
    // The safety-net poll is the path that recovers without a reload.
    await waitFor(() => expect(screen.getByText('IDLE')).toBeInTheDocument(), { timeout: 9000 });
    expect(screen.getByText(/Backend: online/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Workspace' }));
    expect(screen.getByText(/23\.2 % of 8 logical/)).toBeInTheDocument();
  }, 15000);

  it('renders a long multilingual goal and a large queue without losing anything', async () => {
    const long =
      'உங்கள் கணினியின் நிலையை முழுமையாகப் பதிவு செய்து, எழுத்துரு அளவை குறிப்பிட்டு, ' +
      'சுத்தமான பதிவு கோப்பை உருவாக்கி, sha256 எனும் கைரேகையை கணிக்கவும் ' +
      "veuillez vérifier l'état complet de l'ordinateur et produire un rapport vérifiable";
    const tasks = Array.from({ length: 30 }, (_, index) => ({
      task_id: `tsk-${index}`,
      status: 'QUEUED' as const,
      goal: `${long} #${index}`,
      locale: 'en',
      source: 'text',
      created_at: 1,
      updated_at: 2,
      error_code: null,
    }));
    stubFetch({ '/api/status': { ...STATUS, tasks } });
    render(<App />);
    // Thirty queued tasks mean the core is thinking, not idle.
    await screen.findByText('THINKING');
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Workspace' }));
    const queue = document.querySelector('.list.tasks');
    expect(queue?.querySelectorAll('li').length).toBe(30);
    expect(screen.getByText(`${long} #0`)).toBeInTheDocument();
    expect(screen.getByText(`${long} #29`)).toBeInTheDocument();
  });
});
