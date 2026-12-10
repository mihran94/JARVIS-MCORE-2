import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../App';
import { api } from '../api';
import { LEGACY_MODE_STORAGE_KEY, VIEW_MODE_STORAGE_KEY } from '../design/placement';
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

  const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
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

/** A storage that works, so the tests can prove what is kept on this PC. */
function memoryStorage(): Storage {
  const values = new Map<string, string>();
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => void values.set(key, value),
    removeItem: (key: string) => void values.delete(key),
    clear: () => values.clear(),
    key: (index: number) => Array.from(values.keys())[index] ?? null,
    get length() {
      return values.size;
    },
  } as Storage;
}

beforeEach(() => {
  // This Node build has no usable localStorage, so every test gets one.
  vi.stubGlobal('localStorage', memoryStorage());
  vi.stubGlobal('WebSocket', FakeSocket);
  vi.stubGlobal('scrollIntoView', vi.fn());
  Element.prototype.scrollIntoView = vi.fn();
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };

});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('App', () => {
  it('renders real backend values and labels the mock provider', async () => {
    stubFetch();
    render(<App />);

    await waitFor(() => expect(screen.getByText('JARVIS M-CORE 2.0')).toBeInTheDocument());

    expect(await screen.findByText(/Task planner: Mock \(no AI inference\)/)).toBeInTheDocument();
    expect(screen.getByText('Execution: enabled')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Workspace' }));
    fireEvent.click(screen.getByRole('button', { name: 'Tasks & system' }));
    expect(screen.getByText(/23\.2 % of 8 logical/)).toBeInTheDocument();
    expect(screen.getByText(/47\.6 % of 31\.9 GiB/)).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Systems' }))
      .getByText(/Quadro M1000M \(2\.0 GiB\)/)).toBeInTheDocument();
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

  it('shows a cached-news brief only after a recorded opt-in and does not refresh externally', async () => {
    const fetchMock = stubFetch({ '/api/news': { items: [{ headline: 'Cached fixture headline' }], updated_at: null } });
    localStorage.setItem('jarvis.local-night.v1', JSON.stringify({
      enabled: false, startupBrief: true, speak: false, time: '23:30', language: 'en',
    }));
    render(<App />);
    const log = screen.getByRole('log', { name: 'Conversation' });
    expect(within(log).queryByText(/Cached fixture headline/)).not.toBeInTheDocument();
    await screen.findByText('Execution: enabled');
    act(() => FakeSocket.latest.dispatchEvent(new Event('open')));
    expect(await within(log).findByText(/Cached fixture headline/)).toBeVisible();
    expect(within(log).queryByText('You')).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false);
  });

  it('recalls only matching local notes in chat without invoking a provider', async () => {
    const fetchMock = stubFetch({ '/api/memory/notes/search': {
      items: [{ memory_id: 'sample', content: 'Book the blue meeting room', updated_at: 0 }],
    } });
    render(<App />);
    await screen.findByText('Execution: enabled');
    fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), { target: { value: '/recall meeting room' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    expect(await screen.findByText(/Book the blue meeting room/)).toBeVisible();
    const writes = fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST');
    expect(writes.map(([url]) => url)).toEqual(['/api/memory/notes/search']);
  });

  it('stages an explicitly dropped text file without sending it', async () => {
    const fetchMock = stubFetch();
    render(<App />);
    await screen.findByText('Execution: enabled');
    const attach = screen.getByRole('button', { name: 'Attach' });
    fireEvent.drop(attach, { dataTransfer: { files: [{
      name: 'example.txt', size: 12, webkitRelativePath: '',
      arrayBuffer: async () => new TextEncoder().encode('Local draft').buffer,
    }] } });
    const settings = await screen.findByRole('dialog', { name: 'Settings' });
    expect(within(settings).getByText('Local draft')).toBeVisible();
    expect(within(settings).getByRole('checkbox', { name: /send selected text/i })).not.toBeChecked();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false);
  });

  it('reports the actual mic session state on the core without opening on load or after interrupt', async () => {
    stubFetch();
    vi.spyOn(api, 'geminiStatus').mockResolvedValue({ ready: true });
    vi.spyOn(api, 'audioDevices').mockResolvedValue({
      devices: [{ device_id: 'fixture', name: 'Test microphone' }], preferred_input: 'fixture',
    });
    const capture = vi.spyOn(api, 'geminiTurn').mockImplementation(() => new Promise(() => undefined));
    const cancel = vi.spyOn(api, 'cancelGemini').mockResolvedValue({ capture_closed: true });
    render(<App />);
    const mic = () => screen.getByRole('button', { name: 'Mic' });
    expect(screen.getByText('Mic off', { exact: true })).toBeVisible();
    expect(capture).not.toHaveBeenCalled();
    await screen.findByText('Execution: enabled');
    act(() => FakeSocket.latest.dispatchEvent(new Event('open')));
    await waitFor(() => expect(mic()).toBeEnabled());
    fireEvent.click(mic());
    expect(await screen.findByText('Mic session on')).toBeVisible();
    await waitFor(() => expect(capture).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole('button', { name: 'Interrupt' }));
    await waitFor(() => expect(screen.getByText('Mic off', { exact: true })).toBeVisible());
    expect(cancel).toHaveBeenCalledTimes(1);
    expect(capture).toHaveBeenCalledTimes(1);
  });

  it('uses one workspace even when a legacy compact preference is stored', async () => {
    // The retired build stored 'compact' under its own key. This build does not
    // read that key, and 'compact' is not a mode this build understands, so the
    // assistant stays in the workspace.
    vi.stubGlobal('localStorage', { getItem: () => 'compact', removeItem: vi.fn() });
    stubFetch();
    render(<App />);
    await screen.findByText('IDLE');
    expect(screen.getByRole('main', { name: 'JARVIS workspace' })).toBeInTheDocument();
    expect(screen.queryByTestId('compact-corner')).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Voice controls' })).not.toBeInTheDocument();
    expect(screen.queryByRole('dialog', { name: 'Voice controls' })).not.toBeInTheDocument();
    const dock = screen.getByRole('group', { name: 'Audio controls' });
    expect(dock).toContainElement(screen.getByRole('button', { name: 'Mic' }));
    expect(dock).toContainElement(screen.getByRole('button', { name: 'Interrupt' }));
    expect(dock).toContainElement(screen.getByText('Off'));
    const hudDock = screen.getByRole('navigation', { name: 'Bottom bar' });
    expect(within(hudDock).getAllByRole('button').map(button => button.textContent?.trim()))
      .toEqual(['Settings', 'Controls', 'Look', 'Plugins', 'Memory', 'Screen', 'News']);
    const mock = vi.mocked(fetch);
    fireEvent.click(screen.getByRole('button', { name: 'Show news' }));
    fireEvent.click(screen.getByRole('button', { name: 'Close news' }));
    expect(screen.queryByRole('heading', { name: 'World News' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Show news' }));
    expect(screen.getByRole('heading', { name: 'World News' })).toBeVisible();
    expect(mock.mock.calls.map(([url]) => String(url)).some(url => url.includes('/news/refresh'))).toBe(false);
    expect(within(screen.getByRole('banner', { name: 'JARVIS header' })).queryByRole('button', { name: 'Settings' })).not.toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Settings' })).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Emergency stop' })).toBeInTheDocument();
    fireEvent.click(within(hudDock).getByRole('button', { name: 'Look' }));
    const dockSettings = screen.getByRole('dialog', { name: 'Settings' });
    expect(within(dockSettings).getByRole('button', { name: 'Appearance' })).toHaveAttribute('aria-current', 'true');
    fireEvent.click(within(dockSettings).getByRole('button', { name: 'Close' }));
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Voice & devices' }));
    const settings = screen.getByRole('dialog', { name: 'Settings' });
    expect(within(settings).getByRole('button', { name: 'Test Windows default microphone' })).toBeInTheDocument();
    expect(within(settings).getByRole('button', { name: 'Test speaker' })).toBeInTheDocument();
    expect(within(settings).getByRole('button', { name: 'Test Gemini input locally' })).toBeInTheDocument();
    expect(within(settings).queryByRole('region', { name: 'Voice controls' })).not.toBeInTheDocument();
    expect(within(settings).queryByRole('button', { name: /^Tools$/ })).not.toBeInTheDocument();
    fireEvent.click(within(settings).getByRole('button', { name: 'Appearance' }));
    expect(within(settings).getByRole('button', { name: 'Toggle fullscreen' })).toBeVisible();
    expect(within(settings).getByRole('button', { name: 'Reset HUD' })).toBeVisible();
    fireEvent.click(within(settings).getByRole('button', { name: 'Workspace' }));
    expect(within(settings).getByRole('button', { name: 'Copy tool report' })).toBeInTheDocument();
    expect(within(settings).queryByRole('region', { name: 'Computer control' })).not.toBeInTheDocument();
    fireEvent.click(within(settings).getByRole('button', { name: 'Computer Use' }));
    expect(within(settings).getByRole('region', { name: 'Computer control' })).toBeInTheDocument();
    expect(within(settings).queryByRole('region', { name: 'Self development' })).not.toBeInTheDocument();
    fireEvent.click(within(settings).getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('region', { name: 'Voice controls' })).not.toBeInTheDocument();
    expect(dock).toContainElement(screen.getByRole('button', { name: 'Mic' }));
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
    fireEvent.click(screen.getByRole('button', { name: 'Tasks & system' }));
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
    fireEvent.click(screen.getByRole('button', { name: 'Tasks & system' }));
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
    fireEvent.click(screen.getByRole('button', { name: 'Tasks & system' }));
    const queue = document.querySelector<HTMLElement>('.list.tasks')!;
    expect(queue.querySelectorAll('li')).toHaveLength(30);
    expect(within(queue).getByText(`${long} #0`)).toBeInTheDocument();
    expect(within(queue).getByText(`${long} #29`)).toBeInTheDocument();
  });
});

it('opens a local tool report from chat and copies only on explicit click', async () => {
  const calls = stubFetch();
  const writeText = vi.fn().mockResolvedValue(undefined);
  const old = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
  try {
    render(<App />);
    await screen.findByText('IDLE');
    const input = screen.getByRole('textbox', { name: 'Command or goal' });
    fireEvent.change(input, { target: { value: 'Jarvis, show tool report' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    const copy = await screen.findByRole('button', { name: 'Copy tool report' });
    expect(writeText).not.toHaveBeenCalled();
    await waitFor(() => expect(copy).toBeEnabled());
    fireEvent.click(copy);
    await waitFor(() => expect(writeText).toHaveBeenCalledWith('JARVIS tool report'));
    expect(calls.mock.calls.some(([url]) => String(url).includes('/api/providers/gemini'))).toBe(false);
  } finally {
    if (old) Object.defineProperty(navigator, 'clipboard', old);
    else Reflect.deleteProperty(navigator, 'clipboard');
  }
});

it('opens Computer Use from a command without starting a control session', async () => {
  const calls = stubFetch();
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), {target:{value:'Jarvis, open computer use'}});
  fireEvent.click(screen.getByRole('button', {name:'Send'}));
  const dialog = await screen.findByRole('dialog', { name: 'Settings' });
  expect(within(dialog).getByRole('region', {name:'Computer control'})).toBeInTheDocument();
  expect(within(dialog).getByRole('button', {name:'Computer Use'})).toHaveAttribute('aria-pressed','true');
  expect(calls.mock.calls.some(([url]) => /control.*(start|session)|gemini.*(turn|chat)/.test(String(url)))).toBe(false);
});

it('lists Windows apps from the main HUD only after clicking and clears them on Stop', async () => {
  const calls = stubFetch({
    '/api/control/targets?adapter=windows': {
      adapter_id: 'windows', targets: [
        { kind: 'window', window_title: 'Calculator', foreground: true },
      ],
    },
    '/api/emergency-stop': { ...STATUS, stopped: true },
  });
  render(<App />);
  const region = screen.getByRole('region', { name: 'Windows apps' });
  const button = within(region).getByRole('button', { name: 'List open apps' });
  await waitFor(() => expect(button).toBeEnabled());
  const controlCalls = () => calls.mock.calls.filter(([url]) => String(url).startsWith('/api/control/'));
  expect(controlCalls()).toHaveLength(0);
  fireEvent.click(button);
  expect(await within(region).findByText('Calculator')).toBeInTheDocument();
  expect(controlCalls().map(([url, init]) => [String(url), init?.method]))
    .toEqual([['/api/control/targets?adapter=windows', 'GET']]);
  fireEvent.click(screen.getByRole('button', { name: 'Emergency stop' }));
  expect(within(region).queryByText('Calculator')).not.toBeInTheDocument();
  expect(controlCalls()).toHaveLength(1);
});

it('opens Browser and Codex as separate routes without a task or fallback', async () => {
  const calls = stubFetch({
    '/api/control/status': { adapters: { windows: { available: true, detail: 'Windows ready' }, 'browser.chrome': { available: false, detail: 'Playwright is missing' } }, controller_on: false, session: null },
    '/api/control/apps': { apps: [] },
    '/api/selfdev/gaps': { gaps: [] },
    '/api/selfdev/providers': { providers: [{ provider_id: 'codex', available: false, status: 'not_authorised', detail: 'Codex is not authorised' }] },
  });
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
  fireEvent.click(screen.getByRole('button', { name: 'Workspace' }));
  const dialog = screen.getByRole('dialog', { name: 'Settings' });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Browser / Chrome' }));
  const browser = within(dialog).getByRole('region', { name: 'Browser control' });
  expect(within(browser).getByRole('combobox', { name: 'Computer Use adapter' })).toHaveValue('browser.chrome');
  expect(within(browser).getByRole('button', { name: 'Start scoped session' })).toBeDisabled();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Codex' }));
  expect(within(dialog).getByRole('heading', { name: 'Codex' })).toBeInTheDocument();
  expect(await within(dialog).findByText('Codex is not authorised')).toBeInTheDocument();
  expect(calls.mock.calls.some(([url]) => /selfdev.*run|control.*session/.test(String(url)))).toBe(false);
});

it('previews a named coding request and sends it only once after exact confirmation', async () => {
  const calls = stubFetch({
    '/api/providers/minimax/coding-preview': {
      approval_id: 'approval-1',
      provider_id: 'minimax',
      destination: 'https://api.minimax.io/v1/chat/completions',
      text: 'Propose a concise, reviewable software change.',
      redactions: [],
      sent: false,
      note: 'This is the exact text that will be sent. Nothing was sent.',
    },
    '/api/providers/minimax/coding-draft': { status: 'Draft received', model: 'fixture', reply: 'Suggested change' },
  });
  render(<App />);
  await screen.findByText('IDLE');
  const submit = (value: string) => {
    fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), { target: { value } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  };
  const writes = () => calls.mock.calls.filter(([url]) => String(url).endsWith('/coding-draft'));
  const previews = () => calls.mock.calls.filter(([url]) => String(url).endsWith('/coding-preview'));
  submit('Jarvis, ask MiniMax for code to rename a demo label');
  const preview = await screen.findByText(/Draft for MiniMax \(not sent\)/);
  // The preview is a read: it prepares the request and sends nothing.
  expect(previews()).toHaveLength(1);
  expect(writes()).toHaveLength(0);
  // The owner reads the server's copy of the text, not a local approximation.
  expect(preview.textContent).toContain('Propose a concise, reviewable software change.');
  const confirmation = preview.textContent?.match(/\/send-code \d+/)?.[0];
  expect(confirmation).toBeTruthy();
  submit(confirmation!);
  await screen.findByText(/Suggested change/);
  expect(writes()).toHaveLength(1);
  submit(confirmation!);
  await screen.findByText(/No matching coding draft to send/);
  expect(writes()).toHaveLength(1);
});

it('lists app tiles only on request, selects titles locally, and clears on Emergency Stop', async () => {
  const calls = stubFetch({
    '/api/control/targets?adapter=windows': { adapter_id: 'windows', targets: [
      { target_id: 'w1', kind: 'window', window_title: 'Fixture Notepad', process_name: 'notepad', foreground: true },
      { target_id: 'w1', kind: 'window', window_title: 'Duplicate identity', foreground: false },
      { target_id: 'w2', kind: 'window', window_title: '   ', foreground: false },
    ] },
  });
  render(<App />);
  const list = await screen.findByRole('button', { name: 'List open apps' });
  await waitFor(() => expect(list).toBeEnabled());
  expect(calls.mock.calls.some(([url]) => String(url).includes('/api/control/targets'))).toBe(false);
  fireEvent.click(list);
  const tile = await screen.findByText('Fixture Notepad');
  expect(screen.getByText('Foreground at scan')).toBeVisible();
  expect(screen.queryByText('Duplicate identity')).not.toBeInTheDocument();
  expect(screen.queryByText('notepad. Use Computer Use for scoped actions.')).not.toBeInTheDocument();
  expect(calls.mock.calls.some(([url, opts]) => String(url).startsWith('/api/control/')
    && opts?.method !== 'GET')).toBe(false);
  fireEvent.click(screen.getByRole('button', { name: 'Emergency stop' }));
  await waitFor(() => expect(tile).not.toBeInTheDocument());
});

it('does not show window tiles from a fallback adapter', async () => {
  stubFetch({
    '/api/control/targets?adapter=windows': { adapter_id: 'mock', targets: [
      { target_id: 'not-real', window_title: 'Mocked title', foreground: true },
    ] },
  });
  render(<App />);
  const list = await screen.findByRole('button', { name: 'List open apps' });
  await waitFor(() => expect(list).toBeEnabled());
  fireEvent.click(list);
  expect(await screen.findByText(/Windows inventory is unavailable/)).toBeVisible();
  expect(screen.queryByText('Mocked title')).not.toBeInTheDocument();
});

it('lists window titles locally from chat without creating a task', async () => {
  const calls = stubFetch({
    '/api/control/targets?adapter=windows': { adapter_id: 'windows', targets: [{ window_title: 'Fixture Notepad' }] },
  });
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), { target: { value: '/windows' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText(/Fixture Notepad/)).toHaveTextContent('No window contents read');
  expect(calls.mock.calls.some(([url]) => String(url).startsWith('/api/tasks'))).toBe(false);
});

it('ignores a saved Corner view and keeps one workspace with Emergency Stop', async () => {
  window.localStorage?.setItem(VIEW_MODE_STORAGE_KEY, 'corner');
  window.localStorage?.setItem(LEGACY_MODE_STORAGE_KEY, 'compact');
  stubFetch();
  render(<App />);
  await screen.findByText('IDLE');
  expect(screen.getAllByRole('main', { name: 'JARVIS workspace' })).toHaveLength(1);
  expect(screen.queryByTestId('compact-corner')).not.toBeInTheDocument();
  expect(screen.queryByTestId('mode-toggle')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Emergency stop' })).toBeVisible();
});

describe('the shared overlay frame', () => {
  it('is worn by the settings drawer', async () => {
    stubFetch();
    render(<App />);
    await screen.findByText('IDLE');
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    const settings = screen.getByRole('dialog', { name: 'Settings' });
    expect(settings.className).toContain('mc-overlay-frame');
    expect(settings.getAttribute('data-frame-brackets')).toBe('on');
    expect(settings.getAttribute('data-frame-scanlines')).toBe('on');
    expect(settings.getAttribute('data-frame-lit-edge')).toBe('on');
  });

});

it('routes Tanglish from the actual composer and shows a Tamil approval receipt', async () => {
  const calls = stubFetch({
    '/api/tasks': {
      task: { task_id: 'fixture-task', goal: 'Pc enna nadakutu', locale: 'tanglish', status: 'WAITING_APPROVAL', created_at: Date.now() / 1000 },
      actions: [{
        action_id: 'fixture-action', status: 'proposed', tool_id: 'fixture.report', tool_version: '1',
        seq: 1, risk: 'R1', effects: ['write_report'], expires_at: Date.now() / 1000 + 60,
        typed_args: {}, evidence: [], approvals: [], action_hash: 'fixture-hash',
      }],
      audit: [],
    },
  });
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), {
    target: { value: 'Pc enna nadakutu' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  const receipts = await screen.findAllByText(/தொடங்க உங்கள் அனுமதி வேண்டும்/);
  expect(receipts.length).toBeGreaterThan(0);
  const post = calls.mock.calls.find(([url, init]) => url === '/api/tasks' && init?.method === 'POST');
  expect(JSON.parse(String(post?.[1]?.body))).toEqual({ goal: 'Pc enna nadakutu', locale: 'auto', source: 'text' });
});

it('does not convert a selected Gemini chat into a task after Gemini becomes unavailable', async () => {
  const status = { ready: true, last_voice_turn: null };
  const calls = stubFetch({ '/api/gemini/status': status });
  render(<App />);
  const mode = await screen.findByRole('combobox', { name: 'Command mode' });
  await waitFor(() => expect(mode).toHaveValue('chat'));
  fireEvent.change(mode, { target: { value: 'task' } });
  fireEvent.change(mode, { target: { value: 'chat' } });
  status.ready = false;
  await act(async () => {
    FakeSocket.latest.dispatchEvent(new MessageEvent('message', { data: '{"type":"settings_changed"}' }));
  });
  expect(screen.getByRole('option', { name: 'Gemini Chat (unavailable)' })).toBeVisible();
  expect(mode).toHaveValue('chat');
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), {
    target: { value: 'Tell me something about the moon' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText(/Nothing was sent or queued/)).toBeVisible();
  expect(calls.mock.calls.some(([url, init]) => init?.method === 'POST' && ['/api/tasks','/api/gemini/turn'].includes(String(url)))).toBe(false);
});

it('opens built-in Computer Use from Plugins without creating or approving a control session', async () => {
  const calls = stubFetch({
    '/api/plugins': {
      plugins: [{ id: 'computer-use', name: 'Computer Use', enabled: true, description: 'Scoped control.' }],
    },
  });
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
  const dialog = await screen.findByRole('dialog', { name: 'Settings' });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Plugins' }));
  const panel = await within(dialog).findByRole('region', { name: 'Built-in plugins' });
  expect(within(panel).queryByText(/CapCut/)).not.toBeInTheDocument();
  fireEvent.click(await within(panel).findByRole('button', { name: 'Open Computer Use' }));
  expect(within(dialog).getByRole('region', { name: 'Computer control' })).toBeVisible();
  expect(calls.mock.calls.some(([, init]) => ['POST', 'PUT'].includes(init?.method ?? ''))).toBe(false);
});

it('offers a local NVIDIA coding preview without live send or provider fallback', async () => {
  const calls = stubFetch({
    '/api/providers/nvidia/coding-preview': {
      approval_id: 'fixture-nvidia', provider_id: 'nvidia',
      destination: 'https://integrate.api.nvidia.com/v1/chat/completions',
      text: 'Rename a synthetic label.', redactions: [], sent: false,
    },
  });
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), {
    target: { value: '/code nvidia Rename a synthetic label.' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText(/Intended model: Nemotron 3.5 Super VL/)).toBeVisible();
  expect(screen.queryByText(/To send once/)).not.toBeInTheDocument();
  expect(calls.mock.calls.some(([url, init]) => init?.method === 'POST'
    && ['/api/tasks','/api/gemini/turn','/api/providers/nvidia/coding-draft'].includes(String(url)))).toBe(false);
});


it('checks a saved CapCut draft from chat without preparing files or submitting a task', async () => {
  const calls = stubFetch({
    '/api/workbench/episode/check': {
      title: 'Fixture episode', clip_count: 0, missing_clips: ['Scene 01.mp4'],
      subtitle_status: 'missing', timeline_matches: true, verified: false,
    },
  });
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), {
    target: { value: 'Jarvis, check the CapCut draft' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText(/Missing media: Scene 01.mp4.*Tamil SRT file is missing.*No files changed/)).toBeVisible();
  expect(calls.mock.calls.filter(([url]) => url === '/api/workbench/episode/check')).toHaveLength(1);
  expect(calls.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false);
});


it('opens Dot Handoff from Plugins and clears the local draft when closed', async () => {
  const link = 'https://chatgpt.com/c/fixture-conversation';
  const calls = stubFetch({
    '/api/plugins': {
      plugins: [{ id: 'dot-handoff', name: 'Dot Handoff', enabled: true, description: 'Manual handoff.' }],
    },
    '/api/dot/preview': {
      handoff_id: 'fixture', destination: { url: link }, text: 'Fixture draft.',
      sent: false, dispatched: false, redactions: [],
    },
  });
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
  const settings = await screen.findByRole('dialog', { name: 'Settings' });
  fireEvent.click(within(settings).getByRole('button', { name: 'Plugins' }));
  const open = await within(settings).findByRole('button', { name: 'Open Dot Handoff' });
  fireEvent.click(open);
  expect(calls.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false);

  const panel = within(settings).getByRole('region', { name: 'Dot handoff' });
  fireEvent.change(within(panel).getByLabelText('Private ChatGPT conversation link'), { target: { value: link } });
  fireEvent.change(within(panel).getByLabelText('What should Dot review?'), { target: { value: 'Demo' } });
  fireEvent.click(within(panel).getByRole('button', { name: 'Preview draft' }));
  expect(await within(panel).findByLabelText('Prepared draft')).toHaveValue('Fixture draft.');
  fireEvent.click(within(settings).getByRole('button', { name: 'Close Dot Handoff' }));
  expect(within(settings).queryByLabelText('Prepared draft')).not.toBeInTheDocument();
  fireEvent.click(within(settings).getByRole('button', { name: 'Open Dot Handoff' }));
  expect(within(settings).getByLabelText('Private ChatGPT conversation link')).toHaveValue('');
  expect(calls.mock.calls.filter(([, init]) => init?.method === 'POST').map(([url]) => url)).toEqual(['/api/dot/preview']);
});

it('opens and closes the news tray without losing the core or execution controls', async () => {
  const request = stubFetch({});
  render(<App />);
  const core = screen.getByRole('region', { name: 'JARVIS assistant' });
  expect(within(core).queryByRole('heading', { name: 'World News' })).not.toBeInTheDocument();
  expect(request.mock.calls.some(([url]) => String(url).includes('/api/news'))).toBe(false);
  fireEvent.click(within(core).getByRole('button', { name: 'Show news' }));
  expect(core).toHaveAttribute('data-news-open', 'true');
  expect(within(core).getByRole('heading', { name: 'World News' })).toBeVisible();
  expect(screen.getByRole('button', { name: 'Emergency stop' })).toBeInTheDocument();
  fireEvent.click(within(core).getByRole('button', { name: 'Hide news' }));
  expect(core).toHaveAttribute('data-news-open', 'false');
  expect(within(core).queryByRole('heading', { name: 'World News' })).not.toBeInTheDocument();
});

it('routes a registered PC status phrase locally even with Gemini Chat selected', async () => {
  const calls = stubFetch({
    '/api/gemini/status': { ready: true, last_voice_turn: null },
    '/api/tasks': {
      task: { task_id: 'status-task', goal: 'pc status sollu', locale: 'tanglish',
        provider_id: 'local-workflow', status: 'SUCCEEDED' },
      actions: [{
        action_id: 'system-action', status: 'succeeded', tool_id: 'system.stats', tool_version: '1',
        seq: 1, risk: 'R0', effects: ['read_local_system_stats'], expires_at: Date.now() / 1000 + 60,
        typed_args: {}, evidence: [{ evidence_id: 'e1', verifier: 'system.stats/1', result: 'pass' }],
        approvals: [], action_hash: 'fixture-hash',
        result: { status: 'succeeded', output: { stats: { cpu_percent: 32, ram_percent: 48, disk_free_bytes: 4096 } } },
      }],
      audit: [],
    },
  });
  render(<App />);
  const mode = await screen.findByRole('combobox', { name: 'Command mode' });
  await waitFor(() => expect(mode).toHaveValue('chat'));
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), {
    target: { value: 'Hi Jarvis, PC status sollu!' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect((await screen.findAllByText(/கணினி நிலை · CPU 32.0 % · RAM 48.0 % · காலி இடம் 4.0 KiB/)).length).toBeGreaterThan(0);
  expect(calls.mock.calls.filter(([, init]) => init?.method === 'POST').map(([url]) => url)).toEqual(['/api/tasks']);
});

it('connects the F4 shortcut to the actual voice controls and never opens Mic on unmute', async () => {
  const calls = stubFetch({
    '/api/gemini/status': { ready: true, last_voice_turn: null },
    '/api/voice/devices': { devices: [{ device_id: 'test-mic', name: 'Test mic' }], preferred_input: 'test-mic' },
  });
  render(<App />);
  await screen.findByText('IDLE');
  act(() => FakeSocket.latest.dispatchEvent(new Event('open')));
  const mic = await screen.findByRole('button', { name: 'Mic' });
  await waitFor(() => expect(mic).toBeEnabled());
  fireEvent.keyDown(window, { key: 'F4' });
  expect(mic).toBeDisabled();
  expect(mic).toHaveTextContent('Muted');
  fireEvent.keyDown(window, { key: 'F4', repeat: true });
  expect(mic).toBeDisabled();
  fireEvent.keyDown(window, { key: 'F4' });
  await waitFor(() => expect(mic).toBeEnabled());
  expect(mic).toHaveTextContent('Off');
  expect(calls.mock.calls.some(([url, init]) => url === '/api/gemini/turn' && init?.method === 'POST')).toBe(false);
});

it('previews the exact public search before the owner explicitly opens it, even in Gemini chat', async () => {
  const calls = stubFetch({ '/api/gemini/status': { ready: true, last_voice_turn: null } });
  const open = vi.spyOn(window, 'open').mockReturnValue(null);
  render(<App />);
  const mode = await screen.findByRole('combobox', { name: 'Command mode' });
  await waitFor(() => expect(mode).toHaveValue('chat'));
  const query = 'தமிழ் audio & q=https://example.com/#test';
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), {
    target: { value: `/search ${query}` },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  const preview = await screen.findByRole('group', { name: 'Public web search preview' });
  expect(preview).toHaveTextContent(query);
  expect(preview).toHaveTextContent('Destination: DuckDuckGo (duckduckgo.com)');
  expect(open).not.toHaveBeenCalled();
  expect(calls.mock.calls.filter(([, init]) => init?.method === 'POST')).toEqual([]);

  fireEvent.click(within(preview).getByRole('button', { name: 'Open browser search' }));
  expect(open).toHaveBeenCalledTimes(1);
  const [target, disposition, features] = open.mock.calls[0];
  const url = new URL(String(target));
  expect(url.origin).toBe('https://duckduckgo.com');
  expect(url.searchParams.get('q')).toBe(query);
  expect([...url.searchParams.keys()]).toEqual(['q']);
  expect(disposition).toBe('_blank');
  expect(features).toBe('noopener,noreferrer');
});

it('does not open a pending search when emergency stop clears its preview', async () => {
  const open = vi.spyOn(window, 'open').mockReturnValue(null);
  stubFetch({ '/api/emergency-stop': { cancelled_tasks: [], in_flight_tasks: [] } });
  render(<App />);
  await screen.findByText('IDLE');
  fireEvent.change(screen.getByRole('textbox', { name: 'Command or goal' }), {
    target: { value: '/search headset' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByRole('group', { name: 'Public web search preview' })).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: /emergency stop/i }));
  await waitFor(() => expect(screen.queryByRole('group', { name: 'Public web search preview' })).not.toBeInTheDocument());
  expect(open).not.toHaveBeenCalled();
});
