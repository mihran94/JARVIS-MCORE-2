import { fireEvent, render, screen, within } from '@testing-library/react';
import { expect, it } from 'vitest';

import { ChatTranscript, type ChatTurn } from '../components/ChatTranscript';

const turns: ChatTurn[] = Array.from({ length: 30 }, (_, index) => ({
  id: index,
  prompt: `Question ${index + 1}`,
  reply: index === 0 ? 'கணினி நிலை' : `Réponse ${index + 1}`,
}));

it('holds the reader’s scroll position when turn 31 arrives until New message is clicked', () => {
  const view = render(<ChatTranscript turns={turns} />);
  const log = screen.getByRole('log', { name: 'Conversation' });
  Object.defineProperties(log, { scrollHeight: { value: 1600 }, clientHeight: { value: 200 } });
  log.scrollTop = 90;
  fireEvent.scroll(log);
  view.rerender(<ChatTranscript turns={[...turns, { id: 31, prompt: 'New turn', reply: null }]} />);
  expect(screen.getByText('கணினி நிலை')).toBeVisible();
  expect(log.scrollTop).toBe(90);
  fireEvent.click(screen.getByRole('button', { name: 'New message' }));
  expect(log.scrollTop).toBe(1600);
  expect(screen.queryByRole('button', { name: 'New message' })).not.toBeInTheDocument();
});

it('searches prompts and replies locally and restores the reading position on close', () => {
  render(<ChatTranscript turns={turns} />);
  const log = screen.getByRole('log');
  Object.defineProperties(log, { scrollHeight: { value: 1600 }, clientHeight: { value: 200 } });
  log.scrollTop = 80;
  fireEvent.scroll(log);
  fireEvent.click(screen.getByRole('button', { name: 'Find in chat' }));
  const search = screen.getByRole('searchbox');
  expect(search).toHaveFocus();
  fireEvent.change(search, { target: { value: ' கணினி ' } });
  expect(within(log).getByText('Question 1')).toBeVisible();
  expect(within(log).queryByText('Question 2')).not.toBeInTheDocument();
  fireEvent.change(search, { target: { value: 'RÉPONSE 30' } });
  expect(within(log).getByText('Question 30')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Close search' }));
  expect(log.scrollTop).toBe(80);
  expect(within(log).getByText('Question 2')).toBeVisible();
});
