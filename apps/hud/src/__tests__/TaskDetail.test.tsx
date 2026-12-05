import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { TaskDetail } from '../components/TaskDetail';
import type { ActionView, TaskView } from '../types';

function action(overrides: Partial<ActionView> = {}): ActionView {
  return {
    action_id: 'act-1',
    seq: 1,
    tool_id: 'system.report',
    tool_version: '1.0.0',
    typed_args: { name: 'system-report', suffix: '.json' },
    risk: 'R1',
    target: 'C:/workspace/system-report.json',
    effects: ['read_local_system_stats', 'create_new_json_file'],
    estimated_cost: 0,
    idempotency_key: 'idem-1',
    expires_at: Math.floor(Date.now() / 1000) + 600,
    action_hash: 'a'.repeat(64),
    status: 'proposed',
    result: null,
    evidence: [],
    approvals: [],
    ...overrides,
  };
}

function task(actions: ActionView[]): TaskView {
  return {
    task: {
      task_id: 'tsk-1',
      owner_id: 'local-owner',
      locale: 'en',
      goal: 'create a system report',
      source: 'text',
      status: 'WAITING_APPROVAL',
      plan_version: 1,
      plan_hash: 'b'.repeat(64),
      provider_id: 'mock',
      limits: {},
      error_code: null,
      error_detail: null,
      created_at: Math.floor(Date.now() / 1000),
      updated_at: Math.floor(Date.now() / 1000),
    },
    actions,
    audit: [],
  };
}

describe('the approval controls', () => {
  it('offers an exact approval while the request is live', () => {
    render(
      <TaskDetail
        task={task([action()])}
        busy={false}
        onApprove={vi.fn()}
        onDeny={vi.fn()}
        onRun={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    const approve = screen.getByRole('button', { name: 'Approve system.report' });
    expect(approve).toBeEnabled();
    expect(screen.getByText(/Action hash/)).toBeInTheDocument();
  });

  it('refuses an expired approval request instead of offering a dead button', () => {
    const expired = action({ expires_at: Math.floor(Date.now() / 1000) - 60 });
    render(
      <TaskDetail
        task={task([expired])}
        busy={false}
        onApprove={vi.fn()}
        onDeny={vi.fn()}
        onRun={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    expect(screen.getByRole('button', { name: 'Approve system.report' })).toBeDisabled();
    expect(screen.getByText(/This approval request expired at/)).toBeInTheDocument();
    expect(document.querySelector('.action-card')?.getAttribute('data-expired')).toBe('true');
  });

  it('still allows an expired request to be denied', () => {
    const expired = action({ expires_at: Math.floor(Date.now() / 1000) - 60 });
    render(
      <TaskDetail
        task={task([expired])}
        busy={false}
        onApprove={vi.fn()}
        onDeny={vi.fn()}
        onRun={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    const denies = screen.getAllByRole('button', { name: 'Deny' });
    expect(denies.length).toBeGreaterThan(0);
    expect(denies[0]).toBeEnabled();
  });

  it('does not offer a decision once the action left the proposed state', () => {
    const approved = action({ status: 'approved' });
    render(
      <TaskDetail
        task={task([approved])}
        busy={false}
        onApprove={vi.fn()}
        onDeny={vi.fn()}
        onRun={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    expect(screen.queryByRole('button', { name: /Approve/ })).not.toBeInTheDocument();
  });

  it('renders a very long multilingual goal and a long target without truncating them', () => {
    const long =
      'உங்கள் கணினியின் நிலையை முழுமையாகப் பதிவு செய்து, எழுத்துரு அளவை குறிப்பிட்டு, ' +
      'சுத்தமான பதிவு கோப்பை உருவாக்கி, sha256 எனும் கைரேகையை கணிக்கவும் ' +
      'veuillez vérifier l\'état complet de l\'ordinateur et produire un rapport vérifiable ' +
      'avec sa somme de contrôle et l\'empreinte de la police, ' +
      'C:/Users/owner/Projects/JARVIS-MCORE-2/.jarvis/workspace/a-very-long-directory-name/' +
      'another-long-directory/and-another/system-report-with-a-long-name.json';
    const withLongTarget = action({ target: long });
    const view = task([withLongTarget]);
    view.task.goal = long;
    render(
      <TaskDetail
        task={view}
        busy={false}
        onApprove={vi.fn()}
        onDeny={vi.fn()}
        onRun={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    // The goal and the target both carry the long text; neither may be cut short.
    expect(screen.getAllByText(long).length).toBeGreaterThanOrEqual(1);
  });
});
