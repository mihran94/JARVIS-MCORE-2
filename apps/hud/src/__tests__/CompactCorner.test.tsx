import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { CompactCorner } from '../components/CompactCorner';
import type { TaskSummary } from '../types';

const TASK: TaskSummary = {
  task_id: 'task-1',
  status: 'RUNNING',
  goal: 'check my pc status',
  locale: 'en',
  source: 'text',
  created_at: 1,
  updated_at: 2,
  error_code: null,
};

function renderCorner(overrides: Record<string, unknown> = {}) {
  const props = {
    corner: 'bottom-right' as const,
    onCornerChange: vi.fn(),
    onExpand: vi.fn(),
    onOpenSettings: vi.fn(),
    onOpenVoice: vi.fn(),
    turns: [],
    state: 'working' as const,
    detail: 'Executing an approved task through the tool broker.',
    stopped: false,
    busy: false,
    task: TASK as TaskSummary | null,
    notice: null,
    onSubmit: vi.fn(),
    onEmergencyStop: vi.fn(),
    ...overrides,
  };
  render(<CompactCorner {...props} />);
  return props;
}

describe('the compact corner assistant', () => {
  it('shows the name, the state and the current task', () => {
    renderCorner();
    expect(screen.getByTestId('compact-corner')).toBeInTheDocument();
    expect(screen.getByText('JARVIS M-CORE')).toBeInTheDocument();
    expect(screen.getByTestId('compact-task')).toHaveTextContent('check my pc status');
    expect(screen.getByTestId('compact-task')).toHaveTextContent('RUNNING');
  });

  it('says that no audio is captured instead of implying it is listening', () => {
    renderCorner();
    expect(screen.getByText(/No audio captured/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Local devices' }));
    fireEvent.click(screen.getByText('Unavailable controls'));
    expect(screen.getByRole('button', { name: 'Live voice: off' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Stop speaking: not configured' })).toBeDisabled();
  });

  it('keeps the emergency stop reachable', () => {
    const props = renderCorner();
    fireEvent.click(screen.getByTestId('compact-emergency-stop'));
    expect(props.onEmergencyStop).toHaveBeenCalled();
  });

  it('keeps Stop usable while a different action is busy and pins it alongside the command', () => {
    const props = renderCorner({ busy: true });
    const button = screen.getByRole('button', { name: 'Emergency stop' });
    expect(screen.getByTestId('compact-dock')).toContainElement(button);
    expect(screen.getByTestId('compact-dock')).toContainElement(screen.getByRole('textbox'));
    expect(button).toBeEnabled();
    fireEvent.click(button);
    expect(props.onEmergencyStop).toHaveBeenCalledTimes(1);
  });

  it('opens the mission workspace', () => {
    const props = renderCorner();
    fireEvent.click(screen.getByTestId('compact-expand'));
    expect(props.onExpand).toHaveBeenCalled();
  });

  it('lets the owner pick the corner', () => {
    const props = renderCorner();
    fireEvent.click(screen.getByRole('button', { name: 'Top left' }));
    expect(props.onCornerChange).toHaveBeenCalledWith('top-left');
  });

  it('says when there is no task', () => {
    renderCorner({ task: null });
    expect(screen.getByTestId('compact-task')).toHaveTextContent('No active task');
  });

  it('reports a stopped execution instead of offering a stop', () => {
    renderCorner({ stopped: true });
    expect(screen.queryByTestId('compact-emergency-stop')).not.toBeInTheDocument();
    expect(screen.getByText('Execution stopped')).toBeInTheDocument();
  });
});
