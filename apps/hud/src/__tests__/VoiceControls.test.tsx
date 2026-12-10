import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api';
import { VoiceDialog } from '../components/VoiceDialog';
import { BottomBar } from '../components/BottomBar';
import { ChatTranscript } from '../components/ChatTranscript';
import { VoiceSettings } from '../components/VoiceSettings';

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('labels captured speech by its source without attributing it to the person at the keyboard', () => {
  const draftNote = vi.fn();
  render(<ChatTranscript turns={[
    { id: 1, prompt: 'தமிழில் வணக்கம்', reply: null, source: 'microphone' },
    { id: 2, prompt: 'typed message', reply: null },
  ]} onDraftNote={draftNote} />);
  expect(screen.getByText('Microphone').parentElement).toHaveTextContent('தமிழில் வணக்கம்');
  expect(screen.getByText('You').parentElement).toHaveTextContent('typed message');
  expect(draftNote).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Save as note' }));
  expect(draftNote).toHaveBeenCalledWith('தமிழில் வணக்கம்');
});

it('keeps recognised speech visible when Gemini sends no playable audio', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'test-mic', name: 'Test mic' }], preferred_input: 'test-mic',
  });
  vi.spyOn(api, 'geminiTurn').mockResolvedValue({
    text: '', input_text: 'தமிழில் வணக்கம்', audio: '', mime_type: 'audio/wav',
    provider: 'Gemini Live', tier: 'free', capture_closed: true,
  });
  const onReply = vi.fn();
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} onReply={onReply} />);
  const talk = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(talk).toBeEnabled());
  fireEvent.click(talk);
  expect(await screen.findByText('Gemini did not return playable audio.')).toBeInTheDocument();
  expect(onReply).toHaveBeenCalledWith('தமிழில் வணக்கம்', 'No voice reply received.');
  expect(screen.queryByLabelText('Gemini voice reply')).not.toBeInTheDocument();
});

it('keeps Geminis local test unavailable if only the Windows default is available', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({devices: [], preferred_input: null});
  const check = vi.spyOn(api, 'checkMicrophone');
  const getUserMedia = vi.fn();
  const original = Object.getOwnPropertyDescriptor(navigator, 'mediaDevices');
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } });
  try {
    const turn = vi.spyOn(api, 'geminiTurn');
    render(<VoiceSettings enabled />);
    expect(screen.getByRole('button', { name: 'Test Windows default microphone' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Test speaker' })).toBeEnabled();
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
    expect(await screen.findByText(/No JARVIS microphone available/)).toBeVisible();
    expect(screen.getByRole('button', { name: 'Test Gemini input locally' })).toBeDisabled();
    expect(check).not.toHaveBeenCalled();
    expect(getUserMedia).not.toHaveBeenCalled();
    expect(turn).not.toHaveBeenCalled();
  } finally {
    if (original) Object.defineProperty(navigator, 'mediaDevices', original);
    else Reflect.deleteProperty(navigator, 'mediaDevices');
  }
});

it('blocks fresh capture until mute is acknowledged and fails closed on cancellation failure', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({ devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture' });
  vi.spyOn(api, 'geminiStatus').mockResolvedValue({ ready: true });
  const turn = vi.spyOn(api, 'geminiTurn').mockImplementation(() => new Promise(() => undefined));
  let rejectCancel!: (reason: Error) => void;
  const cancel = vi.spyOn(api, 'cancelGemini').mockImplementationOnce(() => new Promise((_, reject) => { rejectCancel = reject; }));
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} />);
  const talk = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(talk).toBeEnabled());
  fireEvent.click(talk);
  fireEvent.click(screen.getByRole('button', { name: 'Interrupt' }));
  expect(talk).toBeDisabled();
  await act(async () => rejectCancel(new Error('offline')));
  expect(talk).toBeDisabled();
  expect(screen.getByText('Closure unconfirmed')).toBeInTheDocument();
  cancel.mockResolvedValue({} as never);
  fireEvent.click(screen.getByRole('button', { name: 'Retry interrupt' }));
  await waitFor(() => expect(talk).toBeEnabled());
  expect(turn).toHaveBeenCalledTimes(1);
});

it('separates reply mute from capture and never replays automatically on unmute', async () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined);
  vi.spyOn(api, 'audioDevices').mockResolvedValue({ devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture' });
  const turn = vi.spyOn(api, 'geminiTurn').mockResolvedValue({ text: 'வணக்கம்', audio: 'AA==', mime_type: 'audio/wav' } as never);
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} />);
  fireEvent.click(screen.getByRole('button', { name: 'Mute replies' }));
  const talk = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(talk).toBeEnabled());
  fireEvent.click(talk);
  const audio = await screen.findByLabelText('Gemini voice reply') as HTMLAudioElement;
  expect(audio.muted).toBe(true);
  expect(audio.autoplay).toBe(false);
  fireEvent.click(screen.getByRole('button', { name: 'Unmute replies' }));
  expect(audio.autoplay).toBe(false);
  expect(turn).toHaveBeenCalledTimes(1);
  expect(audio.paused).toBe(true);
});

it('discards a delayed voice reply after mute and requires a fresh click after recovery', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({ devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture' } as never);
  vi.spyOn(api, 'geminiStatus').mockResolvedValue({ ready: true });
  const cancel = vi.spyOn(api, 'cancelGemini').mockResolvedValue({} as never);
  let finish!: (value: never) => void;
  const turn = vi.spyOn(api, 'geminiTurn').mockImplementation(() => new Promise(resolve => { finish = resolve; }));
  const reply = vi.fn();
  const props = { enabled: true, geminiReady: true, stopped: false, stopPending: false, onReply: reply };
  const view = render(<VoiceDialog {...props} />);
  const talk = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(talk).toBeEnabled());
  fireEvent.click(talk);
  fireEvent.click(talk);
  await waitFor(() => expect(cancel).toHaveBeenCalledWith(expect.any(String)));
  await act(async () => finish({ text: 'stale reply', audio: 'old', mime_type: 'audio/wav' } as never));
  expect(reply).not.toHaveBeenCalled();
  expect(screen.queryByLabelText('Gemini voice reply')).not.toBeInTheDocument();
  view.rerender(<VoiceDialog {...props} enabled={false} />);
  view.rerender(<VoiceDialog {...props} />);
  expect(turn).toHaveBeenCalledTimes(1);
});

it('opens a fresh capture only after playback finishes and stops on request', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture',
  });
  vi.spyOn(api, 'geminiStatus').mockResolvedValue({ ready: true });
  const cancel = vi.spyOn(api, 'cancelGemini').mockResolvedValue({} as never);
  const turn = vi.spyOn(api, 'geminiTurn')
    .mockResolvedValueOnce({ text: 'வணக்கம்', audio: 'AA==', mime_type: 'audio/wav' } as never)
    .mockImplementation(() => new Promise(() => undefined));
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} />);
  const start = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(start).toBeEnabled());
  fireEvent.click(start);
  const audio = await screen.findByLabelText('Gemini voice reply');
  fireEvent.playing(audio);
  fireEvent.pause(audio);
  expect(turn).toHaveBeenCalledTimes(1);
  fireEvent.ended(audio);
  await waitFor(() => expect(turn).toHaveBeenCalledTimes(2));
  const nextId = turn.mock.calls[1][2];
  expect(nextId).not.toBe(turn.mock.calls[0][2]);
  expect(turn).toHaveBeenLastCalledWith('', 'fixture', nextId, true);
  fireEvent.click(screen.getByRole('button', { name: 'Interrupt' }));
  await waitFor(() => expect(cancel).toHaveBeenCalledWith(nextId));
  expect(turn).toHaveBeenCalledTimes(2);
});

it('plays the first Gemini PCM chunk before the response completes and resumes only after drain', async () => {
  const startAudio = vi.fn();
  const closeAudio = vi.fn().mockResolvedValue(undefined);
  const source = { start: startAudio, stop: vi.fn(), connect: vi.fn(), disconnect: vi.fn(), onended: null as (() => void) | null };
  vi.stubGlobal('AudioContext', class {
    state = 'running';
    currentTime = 0;
    resume = vi.fn().mockResolvedValue(undefined);
    close = closeAudio;
    createBuffer = () => ({ getChannelData: () => new Float32Array(2), duration: 2 / 24000 });
    createBufferSource = () => source;
  });
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture',
  });
  vi.spyOn(api, 'cancelGemini').mockResolvedValue({} as never);
  vi.spyOn(api, 'geminiStatus').mockImplementation(async (audioTurn, offset) => ({
    ready: true, turn_id: audioTurn, phase: 'thinking',
    reply_audio: { pcm: offset ? '' : 'AQACAA==', next_offset: 4, more: false, interrupted: false,
      speech_ended_at_ms: Date.now() - 1500 },
  }));
  let finish!: (value: never) => void;
  const turn = vi.spyOn(api, 'geminiTurn')
    .mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
    .mockImplementation(() => new Promise(() => undefined));
  const onReply = vi.fn();
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} onReply={onReply} />);
  const mic = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(mic).toBeEnabled());
  fireEvent.click(mic);
  await waitFor(() => expect(startAudio).toHaveBeenCalledTimes(1));
  expect(screen.getByText('Speaking')).toBeInTheDocument();
  await act(async () => finish({ input_text: 'வணக்கம்', text: 'சொல்லுங்க.', audio: 'AQACAA==' } as never));
  expect(onReply).toHaveBeenCalledWith('வணக்கம்', 'சொல்லுங்க.', expect.any(Number));
  expect(onReply.mock.calls[0][2]).toBeGreaterThanOrEqual(1500);
  expect(screen.queryByLabelText('Gemini voice reply')).not.toBeInTheDocument();
  expect(turn).toHaveBeenCalledTimes(1);
  act(() => source.onended?.());
  await waitFor(() => expect(turn).toHaveBeenCalledTimes(2));
  fireEvent.click(screen.getByRole('button', { name: 'Interrupt' }));
  expect(closeAudio).toHaveBeenCalledTimes(1);
});

it('sends on Enter, preserves Shift+Enter and does not send during IME composition', () => {
  const submit = vi.fn();
  render(<BottomBar stopped={false} busy={false} canCancelTask={false} onSubmit={submit}
    onStop={vi.fn()} onResume={vi.fn()} onCancelTask={vi.fn()} />);
  const input = screen.getByRole('textbox', { name: 'Command or goal' });
  fireEvent.change(input, { target: { value: 'Tamil\nmessage' } });
  fireEvent.keyDown(input, { key: 'Enter', shiftKey: true });
  fireEvent.keyDown(input, { key: 'Enter', isComposing: true });
  fireEvent.keyDown(input, { key: 'Enter', keyCode: 229 });
  expect(submit).not.toHaveBeenCalled();
  fireEvent.keyDown(input, { key: 'Enter' });
  expect(submit).toHaveBeenCalledExactlyOnceWith('Tamil\nmessage');
});

it('routes a completed voice transcript to the local workspace command without replaying the provider reply', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'test-mic', name: 'Test mic' }], preferred_input: 'test-mic',
  });
  const spoken = 'ஜார்விஸ், வீடியோ எடிட்டிங் திற.';
  const turn = vi.spyOn(api, 'geminiTurn').mockResolvedValue({
    text: 'Model reply', input_text: spoken, audio: 'AQACAA==', mime_type: 'audio/wav',
    provider: 'Gemini Live', tier: 'free', capture_closed: true,
  });
  const onCommand = vi.fn(() => true);
  const onReply = vi.fn();
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false}
    onCommand={onCommand} onReply={onReply} />);
  const mic = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(mic).toBeEnabled());
  fireEvent.click(mic);
  expect(await screen.findByText('Local command handled.')).toBeInTheDocument();
  expect(onCommand).toHaveBeenCalledExactlyOnceWith(spoken, true);
  expect(onReply).not.toHaveBeenCalled();
  expect(screen.queryByLabelText('Gemini voice reply')).not.toBeInTheDocument();
  expect(turn).toHaveBeenCalledTimes(1);
});

it('stays silent on an unrecognized studio transcript and waits for another Mic click', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'test-mic', name: 'Test mic' }], preferred_input: 'test-mic',
  });
  const turn = vi.spyOn(api, 'geminiTurn').mockResolvedValue({
    text: 'Provider reply to discard', input_text: 'unrecognized', audio: 'AQACAA==',
    mime_type: 'audio/wav', provider: 'Gemini Live', tier: 'free', capture_closed: true,
  });
  const onReply = vi.fn();
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false}
    onCommand={() => false} onReply={onReply} />);
  fireEvent.click(screen.getByRole('button', { name: 'Studio commands' }));
  const mic = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(mic).toBeEnabled());
  fireEvent.click(mic);
  expect(await screen.findByText('கட்டளை தெளிவாகப் புரியவில்லை. மீண்டும் சொல்லுங்கள்.')).toBeInTheDocument();
  expect(onReply).toHaveBeenCalledExactlyOnceWith('unrecognized', expect.any(String));
  expect(screen.queryByLabelText('Gemini voice reply')).not.toBeInTheDocument();
  expect(turn).toHaveBeenCalledTimes(1);
});

it('releases default microphone tracks if the settings close during the permission prompt', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({devices: [], preferred_input: null});
  const descriptor = Object.getOwnPropertyDescriptor(navigator, 'mediaDevices');
  let allow!: (stream: MediaStream) => void;
  const getUserMedia = vi.fn(() => new Promise<MediaStream>(resolve => { allow = resolve; }));
  const close = vi.fn().mockResolvedValue(undefined);
  const stop = vi.fn();
  const Context = class {
    state = 'running';
    resume = vi.fn().mockResolvedValue(undefined);
    close = close;
  };
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } });
  vi.stubGlobal('AudioContext', Context);
  try {
    const view = render(<VoiceSettings enabled />);
    fireEvent.click(screen.getByRole('button', { name: 'Test Windows default microphone' }));
    expect(getUserMedia).toHaveBeenCalledWith({audio:true, video:false});
    view.unmount();
    await act(async () => allow({ getTracks: () => [{ stop }] } as unknown as MediaStream));
    expect(stop).toHaveBeenCalledTimes(1);
    expect(close).toHaveBeenCalled();
  } finally {
    if (descriptor) Object.defineProperty(navigator, 'mediaDevices', descriptor);
    else Reflect.deleteProperty(navigator, 'mediaDevices');
  }
});


it('tests the same chosen Gemini mic locally only after a click', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(key =>
    key === 'jarvis.voice.input-device' ? 'chosen' : null,
  );
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{device_id:'preferred', name:'Backend default'}, {device_id:'chosen', name:'Chosen headset'}],
    preferred_input: 'preferred',
  });
  const check = vi.spyOn(api, 'checkMicrophone').mockResolvedValue({
    device_id: 'chosen', passed: true, ended_closed: true, provider_calls: 0,
  });
  const live = vi.spyOn(api, 'geminiTurn');
  render(<VoiceSettings enabled />);
  expect(await screen.findByRole('combobox', { name: 'Gemini microphone' })).toHaveValue('chosen');
  expect(check).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Test Gemini input locally' }));
  expect(await screen.findByText(/Chosen headset: local capture and mute passed.*Live Gemini was not tested/)).toBeVisible();
  expect(check).toHaveBeenCalledExactlyOnceWith('chosen');
  expect(live).not.toHaveBeenCalled();
});


it('does not claim F4 mute has closed capture before the backend acknowledges it', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture',
  });
  const turn = vi.spyOn(api, 'geminiTurn').mockImplementation(() => new Promise(() => undefined));
  let finishCancel!: (result: never) => void;
  vi.spyOn(api, 'cancelGemini').mockImplementation(() => new Promise(resolve => { finishCancel = resolve; }));
  const props = { enabled: true, geminiReady: true, stopped: false, stopPending: false };
  const display = render(<VoiceDialog {...props} />);
  const mic = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(mic).toBeEnabled());
  fireEvent.click(mic);
  display.rerender(<VoiceDialog {...props} muted />);
  expect(screen.getByText('Closing microphone')).toBeVisible();
  expect(mic).toBeDisabled();
  await act(async () => finishCancel({ closed: true } as never));
  expect(mic).toHaveTextContent('Muted');
  expect(mic).toBeDisabled();
  display.rerender(<VoiceDialog {...props} />);
  await waitFor(() => expect(mic).toBeEnabled());
  expect(turn).toHaveBeenCalledTimes(1);
});

it('autoplays the completed WAV when Web Audio had no streamed PCM to play', async () => {
  vi.stubGlobal('AudioContext', class {
    state = 'running';
    resume() { return Promise.resolve(); }
    close() { return Promise.resolve(); }
  });
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture',
  });
  vi.spyOn(api, 'geminiStatus').mockResolvedValue({ ready: true });
  const turn = vi.spyOn(api, 'geminiTurn').mockResolvedValue({
    input_text: 'வணக்கம்', text: 'வணக்கம்', audio: 'AA==', mime_type: 'audio/wav',
    provider: 'Gemini Live', tier: 'free', capture_closed: true,
  });
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} />);
  const mic = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(mic).toBeEnabled());
  fireEvent.click(mic);
  const audio = await screen.findByLabelText('Gemini voice reply') as HTMLAudioElement;
  expect(audio.autoplay).toBe(true);
  expect(turn).toHaveBeenCalledTimes(1);
});

it('never gives a local command permission to speak while replies are muted', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture',
  });
  vi.spyOn(api, 'geminiTurn').mockResolvedValue({
    input_text: 'கணினி நிலையைச் சொல்', text: 'Status', audio: 'AA==', mime_type: 'audio/wav',
    provider: 'Gemini Live', tier: 'free', capture_closed: true,
  });
  const command = vi.fn(() => true);
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} onCommand={command} />);
  fireEvent.click(screen.getByRole('button', { name: 'Mute replies' }));
  const mic = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(mic).toBeEnabled());
  fireEvent.click(mic);
  await waitFor(() => expect(command).toHaveBeenCalledExactlyOnceWith('கணினி நிலையைச் சொல்', false));
  expect(screen.queryByLabelText('Gemini voice reply')).not.toBeInTheDocument();
});

it('uses the owner-selected microphone in both local test and live capture', async () => {
  let saved: string | null = null;
  vi.stubGlobal('localStorage', {
    getItem: () => saved,
    setItem: (_key: string, value: string) => { saved = value; },
    removeItem: () => { saved = null; },
  });
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'default', name: 'Default input' }, { device_id: 'headset', name: 'Headset' }],
    preferred_input: 'default',
  });
  const check = vi.spyOn(api, 'checkMicrophone').mockResolvedValue({
    device_id: 'headset', passed: true, ended_closed: true, provider_calls: 0,
  });
  const live = vi.spyOn(api, 'geminiTurn').mockResolvedValue({
    audio: '', mime_type: 'audio/wav', text: '', input_text: '', provider: 'Gemini Live', tier: 'free', capture_closed: true,
  });
  const settings = render(<VoiceSettings enabled />);
  const picker = await screen.findByRole('combobox', { name: 'Gemini microphone' });
  fireEvent.change(picker, { target: { value: 'headset' } });
  expect(saved).toBe('headset');
  expect(check).not.toHaveBeenCalled();
  expect(live).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Test Gemini input locally' }));
  await screen.findByText(/Headset: local capture and mute passed/);
  expect(check).toHaveBeenCalledExactlyOnceWith('headset');
  settings.unmount();
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} />);
  const mic = screen.getByRole('button', { name: 'Mic' });
  await waitFor(() => expect(mic).toBeEnabled());
  fireEvent.click(mic);
  await screen.findByText('Gemini did not return playable audio.');
  expect(live).toHaveBeenCalledExactlyOnceWith('', 'headset', expect.any(String), true);
});

it('does not silently substitute a different microphone when the chosen one is missing', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(key =>
    key === 'jarvis.voice.input-device' ? 'missing-headset' : null,
  );
  vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [{ device_id: 'default', name: 'Default input' }], preferred_input: 'default',
  });
  const turn = vi.spyOn(api, 'geminiTurn');
  render(<><VoiceSettings enabled /><VoiceDialog enabled geminiReady stopped={false} stopPending={false} /></>);
  expect(await screen.findByText('Selected microphone unavailable. Reconnect it or choose another.')).toBeVisible();
  expect(screen.getByRole('button', { name: 'Test Gemini input locally' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Mic' })).toBeDisabled();
  expect(turn).not.toHaveBeenCalled();
});

it('stops an active turn on device removal and never restarts it with the default mic', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(key =>
    key === 'jarvis.voice.input-device' ? 'headset' : null,
  );
  const fallback = { device_id: 'default', name: 'Default input' };
  const report = vi.spyOn(api, 'audioDevices').mockResolvedValue({
    devices: [fallback, { device_id: 'headset', name: 'Headset' }], preferred_input: fallback.device_id,
  });
  const turn = vi.spyOn(api, 'geminiTurn').mockImplementation(() => new Promise(() => undefined));
  const cancel = vi.spyOn(api, 'cancelGemini').mockResolvedValue({ closed: true });
  const descriptor = Object.getOwnPropertyDescriptor(navigator, 'mediaDevices');
  const media = new EventTarget();
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: media });
  try {
    const view = render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} />);
    const mic = screen.getByRole('button', { name: 'Mic' });
    await waitFor(() => expect(mic).toBeEnabled());
    fireEvent.click(mic);
    expect(turn).toHaveBeenCalledExactlyOnceWith('', 'headset', expect.any(String), true);
    report.mockResolvedValue({ devices: [fallback], preferred_input: fallback.device_id });
    act(() => media.dispatchEvent(new Event('devicechange')));
    await waitFor(() => expect(cancel).toHaveBeenCalledExactlyOnceWith(turn.mock.calls[0][2]));
    expect(mic).toBeDisabled();
    expect(turn).toHaveBeenCalledTimes(1);
    view.unmount();
  } finally {
    if (descriptor) Object.defineProperty(navigator, 'mediaDevices', descriptor);
    else Reflect.deleteProperty(navigator, 'mediaDevices');
  }
});

it('saves mic opt-in for the next launch without testing or opening any microphone', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({ devices: [], preferred_input: null });
  vi.spyOn(api, 'localAudioPreference').mockResolvedValue({
    enabled: false, active_this_launch: false, restart_required: false,
  });
  const save = vi.spyOn(api, 'setLocalAudioPreference').mockResolvedValue({
    enabled: true, active_this_launch: false, restart_required: true,
  });
  const check = vi.spyOn(api, 'checkMicrophone');
  const live = vi.spyOn(api, 'geminiTurn');
  render(<VoiceSettings enabled />);
  const button = await screen.findByRole('button', { name: 'Enable on next launch' });
  expect(save).not.toHaveBeenCalled();
  fireEvent.click(button);
  expect(await screen.findByText('Restart JARVIS to apply the saved choice.')).toBeVisible();
  expect(save).toHaveBeenCalledExactlyOnceWith(true);
  expect(check).not.toHaveBeenCalled();
  expect(live).not.toHaveBeenCalled();
});
