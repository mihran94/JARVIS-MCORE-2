import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { api, setCsrfToken } from '../api';
import { ControlPanel } from '../components/ControlPanel';

const STATUS = {
  default_adapter: 'windows',
  controller_on: true,
  session: {
    session_id: 'ctl_1',
    owner_id: 'local-owner',
    state: 'active',
    created_at: 0,
    expires_at: 4102444800,
    max_actions: 20,
    actions_used: 3,
    allowed_apps: ['notepad'],
    allowed_categories: ['keyboard', 'text'],
    lease_holder: 'ctl_1',
    last_action: 'type_text',
    last_error: null,
  },
  adapters: {},
  applications: [],
  application_counts: {},
};

const APPS = {
  apps: [
    {
      app_id: 'notepad',
      name: 'Notepad',
      installed: true,
      adapter_available: true,
      capability_status: 'not_tested',
      note: '',
      source: 'known_table',
      evidence: null,
    },
  ],
};

function stubApi(overrides: Record<string, unknown> = {}) {
  const calls: { url: string; method: string }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input.toString();
    calls.push({ url, method: init?.method ?? 'GET' });
    let payload: unknown = { error_code: 'not_found', message: url };
    if (url.startsWith('/api/control/status')) {
      payload = overrides.status ?? STATUS;
    } else if (url.startsWith('/api/control/apps')) {
      payload = overrides.apps ?? APPS;
    }
    return {
      ok: true,
      status: 200,
      text: async () => JSON.stringify(payload),
      json: async () => payload,
    } as unknown as Response;
  });
  vi.stubGlobal('fetch', fetchMock);
  return { calls };
}

beforeEach(() => {
  setCsrfToken('test-csrf-token');
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('the computer control panel', () => {
  it('shows the activity, the scope and the last error of the session', async () => {
    stubApi({
      status: {
        ...STATUS,
        session: { ...STATUS.session, last_error: 'owner took over' },
      },
    });
    render(<ControlPanel onNotice={() => {}} />);
    await waitFor(() => expect(screen.getByText(/Session active/)).toBeInTheDocument());
    expect(screen.getByText('notepad')).toBeInTheDocument();
    expect(screen.getByText('owner took over')).toBeInTheDocument();
    expect(screen.getByText(/3\/20 actions used/)).toBeInTheDocument();
  });

  it('pauses and resumes the session through the API', async () => {
    const { calls } = stubApi();
    render(<ControlPanel onNotice={() => {}} />);
    await waitFor(() => expect(screen.getByText(/Session active/)).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Pause session' }));
    await waitFor(() =>
      expect(calls.some((call) => call.url === '/api/control/session/pause' && call.method === 'POST')).toBe(true),
    );

    fireEvent.click(screen.getByRole('button', { name: 'Resume session' }));
    await waitFor(() =>
      expect(calls.some((call) => call.url === '/api/control/session/resume' && call.method === 'POST')).toBe(true),
    );
  });

  it('keeps the emergency stop reachable next to the other controls', async () => {
    const { calls } = stubApi();
    render(<ControlPanel onNotice={() => {}} />);
    await waitFor(() => expect(screen.getByText(/Session active/)).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Emergency stop' }));
    await waitFor(() =>
      expect(calls.some((call) => call.url === '/api/control/emergency-stop' && call.method === 'POST')).toBe(true),
    );
  });

  it('keeps Stop available during a read and discards a late observation', async () => {
    const { calls } = stubApi();
    vi.spyOn(api, 'controlTargets').mockResolvedValue({
      adapter_id: 'simulator',
      targets: [{ target_id: 'sim:1', app_id: 'notepad', kind: 'window', pid: 1, hwnd: 2,
        window_title: 'Fixture Notepad', process_name: 'notepad.exe', geometry: null,
        selector: null, url: null, dpi_scale: 1, foreground: true }],
    });
    let finishRead!: (value: { result: Record<string, unknown> }) => void;
    vi.spyOn(api, 'engineObserve').mockImplementation(() => new Promise(resolve => { finishRead = resolve; }));
    render(<ControlPanel onNotice={() => {}} />);
    await screen.findByText(/Session active/);
    fireEvent.click(screen.getByRole('button', { name: 'List targets' }));
    fireEvent.click(await screen.findByRole('button', { name: /^Inspect$/ }));

    const stop = screen.getByRole('button', { name: 'Emergency stop' });
    expect(stop).toBeEnabled();
    fireEvent.click(stop);
    await waitFor(() => expect(calls.some(call => call.url === '/api/control/emergency-stop')).toBe(true));
    await act(async () => finishRead({ result: { text: 'Late private observation' } }));
    expect(screen.queryByLabelText('Computer Use observation')).not.toBeInTheDocument();
  });

  it('scopes the session to the applications and the categories the owner chose', async () => {
    const { calls } = stubApi();
    render(<ControlPanel onNotice={() => {}} />);
    await waitFor(() => expect(screen.getByText(/Session active/)).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Start scoped session' }));
    await waitFor(() =>
      expect(
        calls.some(
          (call) => call.url === '/api/control/session' && call.method === 'POST',
        ),
      ).toBe(true),
    );
  });
});
