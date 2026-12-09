import { fireEvent, render, screen } from '@testing-library/react';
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
