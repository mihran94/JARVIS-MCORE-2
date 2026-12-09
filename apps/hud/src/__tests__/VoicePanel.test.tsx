import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { setCsrfToken } from '../api';
import { VoicePanel } from '../components/VoicePanel';

const STATUS = {
  providers: [
    {
      provider_id: 'gemini_live',
      title: 'Gemini Live (Google)',
      credential: 'missing' as const,
      owner_enabled: false,
      transport_available: true,
      live_audio: true,
      languages: ['en', 'fr', 'ta'],
      spending_cap: 0,
      spent: 0,
      can_incur_charges: true,
      blocked_reason: 'no credential',
      is_primary: true,
    },
  ],
  transports: {
    gemini_live: {
      state: 'not_authorised',
      detail: 'no credential in the credential store; the transport refuses to open a session',
      authorised: false,
      opened_sessions: 0,
      live_sessions: 0,
      evidence: 'the wire shape follows the Gemini Live API documentation; no live call was made in this build',
    },
  },
  devices: {
    backend: 'none',
    state: 'unavailable',
    detail: 'no audio device backend is configured',
    device_count: 0,
  },
  wake: {
    phrases: ['hey jarvis'],
    typed_turn: 'the typed turn looks for the phrase in the text',
    acoustic_detector: 'not_configured',
    acoustic_detail: 'the acoustic wake detector needs a recorded template',
  },
  usage: {},
  capabilities: {},
  live_sessions: 0,
  note: 'This report opens no socket and calls no vendor.',
};

const TURN = {
  status: 'answered',
  outcome: 'succeeded',
  wake_triggered: true,
  wake_mode: 'auto',
  transcript: 'Hey Jarvis, list the windows on this machine',
  transcript_source: 'typed',
  goal: 'list the windows on this machine',
  answer: 'Done. list the windows on this machine is finished.',
  reply_language: 'en',
  task_id: 'tsk_1',
  task_status: 'SUCCEEDED',
  task_error_code: null,
  task_error_detail: null,
  actions: [
    {
      action_id: 'act_1',
      tool_id: 'system.stats',
      risk: 'R0',
      status: 'succeeded',
      action_hash: 'a'.repeat(64),
      error_code: null,
    },
  ],
  spoken_chunks: 0,
  speaker: 'fixture',
  audio_written: false,
  reason: 'the utterance is in English, so the reply is in English',
};

function stubApi(turn: unknown = TURN, status: unknown = STATUS) {
  const calls: { url: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input.toString();
    calls.push({ url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const payload = url.startsWith('/api/voice/status') ? status : turn;
    return {
      ok: true,
      status: 200,
      text: async () => JSON.stringify(payload),
      json: async () => payload,
    } as unknown as Response;
  });
  vi.stubGlobal('fetch', fetchMock);
  return calls;
}

beforeEach(() => {
  setCsrfToken('test-csrf-token');
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('the voice panel', () => {
  it('says out loud that there is no microphone and no live session', async () => {
    stubApi();
    render(<VoicePanel />);

    await waitFor(() => expect(screen.getByText(/Microphone: not configured/)).toBeInTheDocument());
    expect(screen.getByText(/Live sessions: 0/)).toBeInTheDocument();
    expect(screen.getByText(/no credential in the credential store/)).toBeInTheDocument();
  });

  it('says the readiness could not be read when the read fails', async () => {
    const fetchMock = vi.fn(async () => {
      throw new Error('Backend unreachable.');
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<VoicePanel />);

    await waitFor(() =>
      expect(screen.getByText('The voice readiness could not be read.')).toBeInTheDocument(),
    );
    expect(screen.queryByText('The voice readiness is being read.')).not.toBeInTheDocument();
  });

  it('runs a turn and shows the answer and the task', async () => {
    const calls = stubApi();
    render(<VoicePanel />);

    const input = await screen.findByLabelText('Say it to JARVIS');
    fireEvent.change(input, { target: { value: 'Hey Jarvis, list the windows on this machine' } });
    fireEvent.click(screen.getByRole('button', { name: 'Speak' }));

    await waitFor(() => expect(screen.getByText(/is finished/)).toBeInTheDocument());
    // The wake phrase was typed, not heard: there is no microphone here.
    expect(screen.getByText(/the wake phrase was typed/)).toBeInTheDocument();
    expect(screen.getByText(/task: SUCCEEDED/)).toBeInTheDocument();
    expect(screen.getByTestId('voice-outcome')).toHaveTextContent('succeeded');
    const turnCall = calls.find((call) => call.url.startsWith('/api/voice/turn'));
    expect(turnCall?.body).toEqual({
      text: 'Hey Jarvis, list the windows on this machine',
      wake: 'auto',
    });
  });

  it('shows a turn the wake gate ignored, and never claims audio', async () => {
    stubApi({
      ...TURN,
      status: 'ignored',
      outcome: 'ignored',
      wake_triggered: false,
      goal: '',
      answer: '',
      task_id: null,
      task_status: null,
    });
    render(<VoicePanel />);

    const input = await screen.findByLabelText('Say it to JARVIS');
    fireEvent.change(input, { target: { value: 'list the windows on this machine' } });
    fireEvent.click(screen.getByRole('button', { name: 'Speak' }));

    await waitFor(() => expect(screen.getByText(/no wake phrase, nothing ran/)).toBeInTheDocument());
    expect(screen.getByText(/No audio is produced here/)).toBeInTheDocument();
  });

  it('waits for the owner when an action needs an exact approval', async () => {
    stubApi({
      ...TURN,
      outcome: 'awaiting_approval',
      task_status: 'WAITING_APPROVAL',
      answer: 'I need your approval before I do that, so I stopped there.',
      actions: [{ ...TURN.actions[0], status: 'proposed', tool_id: 'notepad.save' }],
    });
    render(<VoicePanel />);

    const input = await screen.findByLabelText('Say it to JARVIS');
    fireEvent.change(input, { target: { value: 'Hey Jarvis, save the document' } });
    fireEvent.click(screen.getByRole('button', { name: 'Speak' }));

    await waitFor(() => expect(screen.getByText(/waits for your approval/)).toBeInTheDocument());
    expect(screen.getByTestId('voice-outcome')).toHaveTextContent('awaiting_approval');
  });

  it('shows the reason a task was blocked, and never calls it a success', async () => {
    stubApi({
      ...TURN,
      outcome: 'blocked',
      task_status: 'BLOCKED',
      task_error_code: 'policy_denied',
      task_error_detail: 'Policy denied an action: notepad.save is not allowed here',
      answer: 'I could not finish it. The task is blocked.',
    });
    render(<VoicePanel />);

    const input = await screen.findByLabelText('Say it to JARVIS');
    fireEvent.change(input, { target: { value: 'Hey Jarvis, save the document' } });
    fireEvent.click(screen.getByRole('button', { name: 'Speak' }));

    await waitFor(() => expect(screen.getByText(/error: policy_denied/)).toBeInTheDocument());
    expect(screen.getByText(/Policy denied an action/)).toBeInTheDocument();
    expect(screen.getByTestId('voice-outcome')).toHaveTextContent('blocked');
    expect(screen.getByTestId('voice-outcome')).not.toHaveTextContent('succeeded');
  });
});
