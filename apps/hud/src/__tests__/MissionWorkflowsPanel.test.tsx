import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { api } from '../api';
import { MissionWorkflowsPanel } from '../components/MissionWorkflowsPanel';
import type { Mission, Workflow } from '../types';

const mission: Mission = {
  mission_id: 'm1', goal: 'சிஸ்டம் அறிக்கை', status: 'active', plan_version: 1,
  ready_to_complete: false, progress: { total: 1, verified: 0, settled: 0, percent: 0 },
  checkpoints: [{ checkpoint_id: 'c1', title: 'Verify report', status: 'pending', detail: null, evidence_count: 0 }],
};
const workflow: Workflow = {
  workflow_id: 'w1', name: 'Weekly report', steps: ['Collect', 'Review'], status: 'candidate',
  version: 3, content_version: 2, version_count: 2, disabled: false, is_reusable: false,
  awaiting_decision: true, changes: { added: ['Review'], removed: [] },
};

function stub() {
  vi.spyOn(api, 'missions').mockResolvedValue({ missions: [mission] });
  vi.spyOn(api, 'workflows').mockResolvedValue({ workflows: [workflow] });
}

afterEach(() => vi.restoreAllMocks());

describe('mission and workflow review', () => {
  it('uses backend checkpoint progress and prevents premature completion', async () => {
    stub();
    render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
    expect(await screen.findByText('சிஸ்டம் அறிக்கை')).toBeInTheDocument();
    expect(screen.getByText('0 verified / 1 checkpoints · Plan 1')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Complete mission' })).toBeDisabled();
  });

  it('creates a mission with ordered checkpoints', async () => {
    stub();
    const create = vi.spyOn(api, 'createMission').mockResolvedValue(mission);
    render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
    await screen.findByText('சிஸ்டம் அறிக்கை');
    fireEvent.change(screen.getByLabelText('Mission goal'), { target: { value: 'New goal' } });
    fireEvent.change(screen.getByLabelText('Checkpoints, one per line'), { target: { value: 'Observe\n\nVerify' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create mission' }));
    await waitFor(() => expect(create).toHaveBeenCalledWith('New goal', ['Observe', 'Verify']));
  });

  it('passes the reviewed revision and owner to approval', async () => {
    stub();
    const approve = vi.spyOn(api, 'approveWorkflow').mockResolvedValue(workflow);
    render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
    await screen.findByText('சிஸ்டம் அறிக்கை');
    fireEvent.click(screen.getByRole('button', { name: 'Workflow review' }));
    expect(screen.getByText('Added · Review')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Approve reviewed version' }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith(workflow, 'local-owner'));
  });

  it('clears stale controls after refusal and requires refresh', async () => {
    stub();
    vi.spyOn(api, 'approveWorkflow').mockRejectedValue(new Error('Workflow changed'));
    render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
    await screen.findByText('சிஸ்டம் அறிக்கை');
    fireEvent.click(screen.getByRole('button', { name: 'Workflow review' }));
    fireEvent.click(screen.getByRole('button', { name: 'Approve reviewed version' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Workflow changed');
    expect(screen.queryByRole('button', { name: 'Approve reviewed version' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(await screen.findByRole('button', { name: 'Approve reviewed version' })).toBeEnabled();
  });

  it('removes review controls when the backend disconnects', async () => {
    stub();
    const { rerender } = render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
    await screen.findByText('சிஸ்டம் அறிக்கை');
    rerender(<MissionWorkflowsPanel connected={false} ownerId="local-owner" />);
    expect(screen.getByRole('button', { name: 'Refresh' })).toBeDisabled();
    expect(screen.queryByText('சிஸ்டம் அறிக்கை')).not.toBeInTheDocument();
  });

  it('publishes edited steps as a version bound to the reviewed revision', async () => {
    stub();
    const publish = vi.spyOn(api, 'publishWorkflowVersion').mockResolvedValue(workflow);
    render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
    await screen.findByText('சிஸ்டம் அறிக்கை');
    fireEvent.click(screen.getByRole('button', { name: 'Workflow review' }));
    fireEvent.click(screen.getByRole('button', { name: 'Edit proposal' }));
    expect(screen.getByLabelText('Workflow name')).toHaveValue('Weekly report');
    fireEvent.change(screen.getByLabelText('Steps, one per line'), { target: { value: 'Collect\nVerify' } });
    fireEvent.click(screen.getByRole('button', { name: 'Publish revised proposal' }));
    await waitFor(() => expect(publish).toHaveBeenCalledWith('w1', 3, 'Weekly report', ['Collect', 'Verify']));
  });

  it('requires a separate delete confirmation and allows keeping the workflow', async () => {
    stub();
    const remove = vi.spyOn(api, 'deleteWorkflow').mockResolvedValue({ deleted: 'w1' });
    render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
    await screen.findByText('சிஸ்டம் அறிக்கை');
    fireEvent.click(screen.getByRole('button', { name: 'Workflow review' }));
    fireEvent.click(screen.getByRole('button', { name: 'Delete workflow' }));
    expect(remove).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Keep workflow' }));
    expect(screen.queryByRole('button', { name: 'Confirm delete' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Delete workflow' }));
    fireEvent.click(screen.getByRole('button', { name: 'Confirm delete' }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith(workflow, 'local-owner'));
  });
});

it('starts exactly the displayed plan and first unfinished checkpoint', async () => {
  stub();
  const advance = vi.spyOn(api, 'advanceMission').mockResolvedValue({ outcome: 'awaiting_approval' });
  render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
  fireEvent.click(await screen.findByRole('button', { name: 'Start mission execution' }));
  await waitFor(() => expect(advance).toHaveBeenCalledWith(mission, 'c1'));
});

it('shows linked tasks and prevents overlapping execution while a mission runs', async () => {
  stub();
  vi.mocked(api.missions).mockResolvedValue({ missions: [{ ...mission,
    execution: { provider_id: 'mock', model_id: null, spent_seconds: 1, max_seconds: 120, running: true, interrupted: false },
    checkpoints: [{ ...mission.checkpoints[0], task_id: 'task-linked' }],
  }] });
  render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
  expect(await screen.findByText('Linked task: task-linked')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Advance mission' })).toBeDisabled();
  expect(screen.getByText(/Execution · mock/)).toHaveTextContent('Running');
});

it('offers recovery without execution and gates resume until recovery', async () => {
  stub();
  vi.mocked(api.missions).mockResolvedValue({ missions: [{ ...mission, status: 'blocked',
    execution: { provider_id: 'mock', model_id: null, spent_seconds: 1, max_seconds: 120, running: false, interrupted: true },
  }] });
  const recover = vi.spyOn(api, 'recoverMission').mockResolvedValue({ outcome: 'recovered_without_execution' });
  render(<MissionWorkflowsPanel connected ownerId="local-owner" />);
  expect(await screen.findByRole('button', { name: 'Resume mission' })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: 'Recover without execution' }));
  await waitFor(() => expect(recover).toHaveBeenCalledWith('m1'));
});
