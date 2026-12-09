import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { api, setCsrfToken } from '../api';
import { ProviderSettings } from '../components/ProviderSettings';

const ROWS = [
  {
    provider_id: 'gemini_live',
    title: 'Gemini Live (Google)',
    credential: 'missing' as const,
    owner_enabled: false,
    transport_available: false,
    live_audio: true,
    languages: ['en', 'fr', 'ta'],
    spending_cap: 0,
    spent: 0,
    can_incur_charges: true,
    blocked_reason: 'no credential',
    is_primary: true,
  },
  {
    provider_id: 'local',
    title: 'Offline local voice (fixtures only, no model)',
    credential: 'present' as const,
    owner_enabled: true,
    transport_available: true,
    live_audio: true,
    languages: ['en', 'fr', 'ta', 'tanglish'],
    spending_cap: 0,
    spent: 0,
    can_incur_charges: false,
    blocked_reason: '',
    is_primary: false,
  },
  { provider_id: 'openai', title: 'OpenAI voice', credential: 'missing' as const, owner_enabled: false, transport_available: false, live_audio: true, languages: ['en'], spending_cap: 0, spent: 0, can_incur_charges: true, blocked_reason: 'no credential', is_primary: false },
];

const SECRET = 'a-credential-value-that-must-not-be-shown';

function stubApi(overrides: Record<string, unknown> = {}) {
  const calls: { url: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input.toString();
    calls.push({ url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const payload = url.startsWith('/api/providers')
      ? init?.method === 'POST'
        ? { provider: ROWS[0] }
        : { providers: ROWS, live_requests_possible: false }
      : { error_code: 'not_found', message: url };
    return {
      ok: true,
      status: 200,
      text: async () => JSON.stringify(payload),
      json: async () => payload,
    } as unknown as Response;
  });
  vi.stubGlobal('fetch', fetchMock);
  return { calls, overrides };
}

beforeEach(() => {
  // The loopback API refuses a state change without the owner's CSRF token.
  setCsrfToken('test-csrf-token');
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('the provider settings panel', () => {
  it('shows the masked status and never a credential', async () => {
    stubApi();
    render(<ProviderSettings onNotice={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('provider-gemini_live')).toBeInTheDocument());
    expect(screen.queryByTestId('provider-openai')).not.toBeInTheDocument();
    expect(screen.queryByTestId('provider-local')).not.toBeInTheDocument();
    expect(screen.getByText('Coding & creative')).toBeInTheDocument();
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it('keeps the credential field masked', async () => {
    stubApi();
    render(<ProviderSettings onNotice={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('provider-gemini_live')).toBeInTheDocument());
    const field = document.querySelector('#key-gemini_live') as HTMLInputElement | null;
    expect(field).not.toBeNull();
    expect(field?.type).toBe('password');
    expect(field?.getAttribute('autocomplete')).toBe('off');
  });

  it('sends the credential to the loopback API and clears the field', async () => {
    const { calls } = stubApi();
    render(<ProviderSettings onNotice={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('provider-gemini_live')).toBeInTheDocument());
    const field = document.querySelector('#key-gemini_live') as HTMLInputElement;
    fireEvent.change(field, { target: { value: SECRET } });
    await waitFor(() => expect(field.value).toBe(SECRET));
    fireEvent.click(screen.getAllByRole('button', { name: 'Save' })[0]);
    await waitFor(() =>
      expect(calls.some((call) => call.url.includes('/api/providers/gemini_live'))).toBe(true),
    );
    const posted = calls.find((call) => call.url.includes('/api/providers/gemini_live'));
    expect((posted?.body as { credential?: string }).credential).toBe(SECRET);
    expect(field.value).toBe('');
  });

  it('saves a spending cap and refuses a negative one', async () => {
    const { calls } = stubApi();
    const notices: string[] = [];
    render(<ProviderSettings onNotice={(kind, text) => notices.push(kind + ':' + text)} />);
    await waitFor(() => expect(screen.getByTestId('provider-gemini_live')).toBeInTheDocument());
    fireEvent.click(screen.getByText('Advanced'));
    const cap = document.querySelector('#cap-gemini_live') as HTMLInputElement;
    fireEvent.change(cap, { target: { value: '-1' } });
    fireEvent.click(screen.getAllByRole('button', { name: 'Save the cap' })[0]);
    expect(notices.some((note) => note.startsWith('warn'))).toBe(true);
    expect(calls.some((call) => call.url.includes('/api/providers/gemini_live'))).toBe(false);
  });

  it('offers the primary provider first and marks it', async () => {
    stubApi();
    render(<ProviderSettings onNotice={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('provider-gemini_live')).toBeInTheDocument());
    expect(screen.getByText(/Gemini Live · Primary/)).toBeInTheDocument();
  });
});

it('shows only the selected coding provider and sends nothing on selection', async () => {
  const { calls } = stubApi();
  render(<ProviderSettings onNotice={() => {}} />);
  const dropdown = await screen.findByRole('combobox', { name: 'Add provider' });
  fireEvent.change(dropdown, { target: { value: 'openai' } });
  const selected = screen.getByTestId('provider-openai');
  expect(within(selected).getByLabelText('API key for OpenAI')).toBeInTheDocument();
  expect(screen.getByTestId('provider-gemini_live')).toBeInTheDocument();
  expect(calls.every(call => call.body === undefined)).toBe(true);
});

it('does not present a matching local Gemini record as a billing or audio check', async () => {
  vi.spyOn(api, 'providers').mockResolvedValue({
    providers: [{ ...ROWS[0], credential: 'present', owner_enabled: true, free_tier_verified: true }],
    live_requests_possible: false,
  });
  render(<ProviderSettings onNotice={() => {}} />);
  expect(await screen.findByText(/Free Tier record matches this key/)).toBeVisible();
  expect(screen.getByText(/Settings makes no Google request/)).toBeVisible();
});
