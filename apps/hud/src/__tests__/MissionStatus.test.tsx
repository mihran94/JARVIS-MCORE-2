import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { MissionStatus } from '../components/MissionStatus';
import type { TaskSummary } from '../types';

const task = (task_id: string, status: TaskSummary['status'], updated_at: number): TaskSummary => ({
  task_id, status, goal: task_id, updated_at, created_at: 1, source: 'text', locale: 'en', error_code: null,
});

it('prioritizes approval, shows real counts and inspects without approving', () => {
  const inspect = vi.fn();
  render(<MissionStatus tasks={[task('Read files', 'VERIFYING', 3), task('Save draft', 'WAITING_APPROVAL', 2)]}
    connected stopped={false} detail={null} onInspect={inspect} />);
  expect(screen.getByRole('status')).toHaveTextContent('Approval needed');
  expect(screen.getByText('Save draft')).toBeVisible();
  expect(screen.getByText(/1 active.*1 awaiting approval/)).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Inspect task' }));
  expect(inspect).toHaveBeenCalledWith('Save draft');
});

it('does not present live work while paused or offline', () => {
  const tasks = [task('Pending', 'RUNNING', 3)];
  const { rerender } = render(<MissionStatus tasks={tasks} stopped connected detail={null} onInspect={vi.fn()} />);
  expect(screen.getByRole('status')).toHaveTextContent('Execution paused');
  expect(screen.queryByText('Pending')).not.toBeInTheDocument();
  rerender(<MissionStatus tasks={tasks} stopped={false} connected={false} detail={null} onInspect={vi.fn()} />);
  expect(screen.getByRole('status')).toHaveTextContent('Backend offline');
});

it('distinguishes a completed task from verification evidence not yet loaded', () => {
  render(<MissionStatus tasks={[task('Done', 'SUCCEEDED', 3)]} stopped={false} connected detail={null} onInspect={vi.fn()} />);
  expect(screen.getByRole('status')).toHaveTextContent('Completed');
  expect(screen.queryByText(/checks passed/)).not.toBeInTheDocument();
});
