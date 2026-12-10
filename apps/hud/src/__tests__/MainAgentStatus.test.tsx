import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import { MainAgentStatus } from '../components/MainAgentStatus';
import type { TaskSummary, TaskView } from '../types';

function task(status: TaskSummary['status'], updated_at: number): TaskSummary {
  return { task_id: status, status, goal: `Goal ${status}`, locale: 'en', source: 'hud',
    created_at: 1, updated_at, error_code: null };
}

it('prioritizes owner review and only opens the existing task details', () => {
  const onInspect = vi.fn();
  render(<MainAgentStatus tasks={[task('RUNNING', 3), task('WAITING_APPROVAL', 2)]}
    current={null} connected stopped={false} onInspect={onInspect} />);
  expect(screen.getByRole('status')).toHaveTextContent('Waiting for approval');
  expect(screen.queryByText(/recorded checks/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Inspect mission' }));
  expect(onInspect).toHaveBeenCalledWith('WAITING_APPROVAL');
});

it('withdraws stale work when paused or disconnected', () => {
  const shared = { tasks: [task('SUCCEEDED', 1)], current: null, onInspect: vi.fn() };
  const display = render(<MainAgentStatus {...shared} connected stopped />);
  expect(screen.getByRole('status')).toHaveTextContent('Execution paused');
  expect(screen.queryByText('Goal SUCCEEDED')).not.toBeInTheDocument();
  display.rerender(<MainAgentStatus {...shared} connected={false} stopped={false} />);
  expect(screen.getByRole('status')).toHaveTextContent('Offline');
  expect(screen.queryByRole('button')).not.toBeInTheDocument();
});

it('shows only evidence from matching task details', () => {
  const succeeded = task('SUCCEEDED', 2);
  const details = {
    task: succeeded,
    actions: [{ specialist: 'local reviewer', evidence: [{ result: 'pass' }, { result: 'fail' }] }],
  } as TaskView;
  const props = { current: details, connected: true, stopped: false, onInspect: vi.fn() };
  const display = render(<MainAgentStatus {...props} tasks={[succeeded]} />);
  expect(screen.getByText('1 / 2 recorded checks passed')).toBeInTheDocument();
  expect(screen.getByText('Specialists: local reviewer')).toBeInTheDocument();
  display.rerender(<MainAgentStatus {...props} tasks={[succeeded, task('RUNNING', 3)]} />);
  expect(screen.queryByText(/recorded checks/)).not.toBeInTheDocument();
});
