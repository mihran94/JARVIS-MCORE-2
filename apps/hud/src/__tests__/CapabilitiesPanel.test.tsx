import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { setCsrfToken } from '../api';
import { CapabilitiesPanel } from '../components/CapabilitiesPanel';

function stubApi() {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input.toString();
    calls.push({
      url,
      method: init?.method ?? 'GET',
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    });
    let payload: unknown = {};
    if (url.startsWith('/api/capabilities/extended')) {
      payload = { mobile: { capabilities: { pairing: 'available' } } };
    } else if (url.startsWith('/api/mobile/bind')) {
      payload = {
        loopback_only_by_default: true,
        authorisation: null,
        recorded_authorisations: [],
      };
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

describe('the phone companion bind authorisation', () => {
  it('says that the API is loopback only and shows the authorisation entry point', async () => {
    stubApi();
    render(<CapabilitiesPanel onNotice={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'Mobile' }));
    await waitFor(() => expect(screen.getByText('Phone companion')).toBeInTheDocument());
    expect(screen.getByText(/The API is loopback only/)).toBeInTheDocument();
    expect(screen.getByLabelText('The bind address to authorise')).toBeInTheDocument();
    expect(screen.getByLabelText('Why this address may be reached')).toBeInTheDocument();
  });

  it('records an authorisation through the desktop route', async () => {
    const { calls } = stubApi();
    render(<CapabilitiesPanel onNotice={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'Mobile' }));
    await waitFor(() => expect(screen.getByText('Phone companion')).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText('The bind address to authorise'), {
      target: { value: '192.168.1.20' },
    });
    fireEvent.change(screen.getByLabelText('Why this address may be reached'), {
      target: { value: 'the owner phone' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Authorise bind' }));

    await waitFor(() => {
      const call = calls.find((item) => item.url === '/api/mobile/bind/authorise');
      expect(call).toBeTruthy();
      expect(call?.method).toBe('POST');
      expect(call?.body).toEqual({
        host: '192.168.1.20',
        reason: 'the owner phone',
        ttl_seconds: 3600,
      });
    });
  });

  it('cannot authorise without an address and a reason', async () => {
    stubApi();
    render(<CapabilitiesPanel onNotice={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: 'Mobile' }));
    await waitFor(() => expect(screen.getByText('Phone companion')).toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Authorise bind' })).toBeDisabled();
  });
});
