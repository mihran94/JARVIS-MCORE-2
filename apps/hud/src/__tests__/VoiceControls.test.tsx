import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api';
import { VoiceDialog } from '../components/VoiceDialog';
import { BottomBar } from '../components/BottomBar';
import { VoiceSettings, preferredMicrophone } from '../components/VoiceSettings';

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('keeps device selection in Settings without opening capture and falls back if a saved device disappears', async () => {
  const setItem = vi.fn();
  vi.stubGlobal('localStorage', { getItem: () => 'missing-device', setItem });
  const report = { devices: [{ device_id: 'default', name: 'Default mic' }, { device_id: 'usb', name: 'USB mic' }], preferred_input: 'default' };
  expect(preferredMicrophone(report)?.device_id).toBe('default');
  vi.spyOn(api, 'audioDevices').mockResolvedValue(report);
  const turn = vi.spyOn(api, 'geminiTurn');
  const check = vi.spyOn(api, 'checkMicrophone');
  render(<VoiceSettings enabled />);
  const selector = screen.getByRole('combobox', { name: 'Conversation microphone' });
  await waitFor(() => expect(selector).toHaveValue('default'));
  fireEvent.change(selector, { target: { value: 'usb' } });
  expect(setItem).toHaveBeenCalledWith('jarvis.voice.input-device', 'usb');
  expect(turn).not.toHaveBeenCalled();
  expect(check).not.toHaveBeenCalled();
});

it('blocks fresh capture until mute is acknowledged and fails closed on cancellation failure', async () => {
  vi.spyOn(api, 'audioDevices').mockResolvedValue({ devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture' });
  vi.spyOn(api, 'geminiStatus').mockResolvedValue({ ready: true });
  const turn = vi.spyOn(api, 'geminiTurn').mockImplementation(() => new Promise(() => undefined));
  let rejectCancel!: (reason: Error) => void;
  const cancel = vi.spyOn(api, 'cancelGemini').mockImplementationOnce(() => new Promise((_, reject) => { rejectCancel = reject; }));
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} onClose={vi.fn()} onStop={vi.fn()} />);
  const talk = screen.getByRole('button', { name: 'Talk for 4 seconds' });
  await waitFor(() => expect(talk).toBeEnabled());
  fireEvent.click(talk);
  fireEvent.click(screen.getByRole('button', { name: 'Mute / interrupt' }));
  expect(talk).toBeDisabled();
  await act(async () => rejectCancel(new Error('offline')));
  expect(talk).toBeDisabled();
  expect(screen.getByText('Closure unconfirmed')).toBeInTheDocument();
  cancel.mockResolvedValue({} as never);
  fireEvent.click(screen.getByRole('button', { name: 'Mute / interrupt' }));
  await waitFor(() => expect(talk).toBeEnabled());
  expect(turn).toHaveBeenCalledTimes(1);
});

it('separates reply mute from capture and never replays automatically on unmute', async () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined);
  vi.spyOn(api, 'audioDevices').mockResolvedValue({ devices: [{ device_id: 'fixture', name: 'Fixture mic' }], preferred_input: 'fixture' });
  const turn = vi.spyOn(api, 'geminiTurn').mockResolvedValue({ text: 'வணக்கம்', audio: 'AA==', mime_type: 'audio/wav' } as never);
  render(<VoiceDialog enabled geminiReady stopped={false} stopPending={false} onClose={vi.fn()} onStop={vi.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: 'Replies on' }));
  const talk = screen.getByRole('button', { name: 'Talk for 4 seconds' });
  await waitFor(() => expect(talk).toBeEnabled());
  fireEvent.click(talk);
  const audio = await screen.findByLabelText('Gemini voice reply') as HTMLAudioElement;
  expect(audio.muted).toBe(true);
  expect(audio.autoplay).toBe(false);
  fireEvent.click(screen.getByRole('button', { name: 'Replies muted' }));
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
  const props = { enabled: true, geminiReady: true, stopped: false, stopPending: false, onClose: vi.fn(), onStop: vi.fn(), onReply: reply };
  const view = render(<VoiceDialog {...props} />);
  const talk = screen.getByRole('button', { name: 'Talk for 4 seconds' });
  await waitFor(() => expect(talk).toBeEnabled());
  fireEvent.click(talk);
  fireEvent.click(screen.getByRole('button', { name: 'Mute / interrupt' }));
  await waitFor(() => expect(cancel).toHaveBeenCalledWith(expect.any(String)));
  await act(async () => finish({ text: 'stale reply', audio: 'old', mime_type: 'audio/wav' } as never));
  expect(reply).not.toHaveBeenCalled();
  expect(screen.queryByLabelText('Gemini voice reply')).not.toBeInTheDocument();
  view.rerender(<VoiceDialog {...props} enabled={false} />);
  view.rerender(<VoiceDialog {...props} />);
  expect(turn).toHaveBeenCalledTimes(1);
});

it('sends on Enter, preserves Shift+Enter and does not send during IME composition', () => {
  const submit = vi.fn();
  render(<BottomBar stopped={false} busy={false} canCancelTask={false} onSubmit={submit}
    onStop={vi.fn()} onResume={vi.fn()} onOpenVoice={vi.fn()} onCancelTask={vi.fn()} />);
  const input = screen.getByRole('textbox', { name: 'Command or goal' });
  fireEvent.change(input, { target: { value: 'Tamil\nmessage' } });
  fireEvent.keyDown(input, { key: 'Enter', shiftKey: true });
  fireEvent.keyDown(input, { key: 'Enter', isComposing: true });
  fireEvent.keyDown(input, { key: 'Enter', keyCode: 229 });
  expect(submit).not.toHaveBeenCalled();
  fireEvent.keyDown(input, { key: 'Enter' });
  expect(submit).toHaveBeenCalledExactlyOnceWith('Tamil\nmessage');
});
