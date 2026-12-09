import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { api } from '../api';
import { DotHandoffPanel } from '../components/DotHandoffPanel';

afterEach(() => vi.restoreAllMocks());

it('shows only the reviewed draft and reviews the pasted reply without dispatching', async () => {
  const link = 'https://chatgpt.com/c/fixture-conversation';
  const prepare = vi.spyOn(api, 'previewDotHandoff').mockResolvedValue({
    handoff_id: 'fixture-handoff', destination: { url: link },
    text: 'Sanitized demo request', redactions: ['absolute_path'], sent: false, dispatched: false,
  });
  const reply = vi.spyOn(api, 'previewDotReply').mockResolvedValue({
    handoff_id: 'fixture-handoff', kind: 'advice', text: 'Review the synthetic proposal.',
    rejected: [], auto_run: false, activated: false,
  });
  const fallback = vi.spyOn(api, 'createTask');
  render(<DotHandoffPanel stopped={false} />);
  fireEvent.change(screen.getByLabelText('Private ChatGPT conversation link'), { target: { value: link } });
  fireEvent.change(screen.getByLabelText('What should Dot review?'), { target: { value: 'Demo' } });
  expect(prepare).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Preview draft' }));
  expect(await screen.findByLabelText('Prepared draft')).toHaveValue('Sanitized demo request');
  expect(screen.getByText('Removed: absolute_path')).toBeVisible();
  expect(prepare).toHaveBeenCalledWith(link, 'Demo');
  fireEvent.change(screen.getByLabelText('Paste Dot’s reply for local review'), { target: { value: 'A synthetic reply.' } });
  fireEvent.click(screen.getByRole('button', { name: 'Review reply' }));
  expect(await screen.findByText('Review the synthetic proposal.')).toBeVisible();
  expect(screen.getByText('Nothing was run, approved or applied.')).toBeVisible();
  expect(reply).toHaveBeenCalledWith('fixture-handoff', 'A synthetic reply.');
  expect(fallback).not.toHaveBeenCalled();
});

it('does not prepare a draft when execution is stopped', () => {
  const prepare = vi.spyOn(api, 'previewDotHandoff');
  render(<DotHandoffPanel stopped />);
  fireEvent.change(screen.getByLabelText('Private ChatGPT conversation link'), {
    target: { value: 'https://chatgpt.com/c/fixture-conversation' },
  });
  fireEvent.change(screen.getByLabelText('What should Dot review?'), { target: { value: 'Demo' } });
  expect(screen.getByRole('button', { name: 'Preview draft' })).toBeDisabled();
  expect(prepare).not.toHaveBeenCalled();
});

it('copies the reviewed draft verbatim, not the separately displayed private chat address', async () => {
  const link = 'https://chatgpt.com/c/fixture-conversation';
  const text = 'Review the plan [private chat link removed].';
  const writeText = vi.fn().mockResolvedValue(undefined);
  const old = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
  try {
    vi.spyOn(api, 'previewDotHandoff').mockResolvedValue({
      handoff_id: 'fixture-handoff', destination: { url: link },
      text, redactions: ['private_chat_link'], sent: false, dispatched: false,
    });
    render(<DotHandoffPanel stopped={false} />);
    fireEvent.change(screen.getByLabelText('Private ChatGPT conversation link'), { target: { value: link } });
    fireEvent.change(screen.getByLabelText('What should Dot review?'), { target: { value: 'Demo' } });
    fireEvent.click(screen.getByRole('button', { name: 'Preview draft' }));
    expect(await screen.findByText(link)).toBeVisible();
    expect(screen.getByLabelText('Prepared draft')).toHaveValue(text);
    expect(writeText).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Copy draft' }));
    await waitFor(() => expect(writeText).toHaveBeenCalledExactlyOnceWith(text));
    expect(await screen.findByRole('status')).toHaveTextContent('Copied.');
  } finally {
    if (old) Object.defineProperty(navigator, 'clipboard', old);
    else Reflect.deleteProperty(navigator, 'clipboard');
  }
});
