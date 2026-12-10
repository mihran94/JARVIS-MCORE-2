import type { TaskSummary, TaskView } from '../types';

const LABELS = {
  RECEIVED: 'Understanding', PLANNED: 'Planned', WAITING_APPROVAL: 'Waiting for approval',
  QUEUED: 'Queued', RUNNING: 'Running', VERIFYING: 'Verifying', SUCCEEDED: 'Completed',
  BLOCKED: 'Blocked', FAILED: 'Failed', CANCELLED: 'Cancelled',
  NEEDS_RECONCILIATION: 'Needs review',
} satisfies Record<TaskSummary['status'], string>;

function priority(status: TaskSummary['status']): number {
  if (status === 'WAITING_APPROVAL') return 0;
  if (status === 'RUNNING' || status === 'VERIFYING') return 1;
  if (status === 'QUEUED' || status === 'PLANNED' || status === 'RECEIVED') return 2;
  return 3;
}

export function MainAgentStatus({ tasks, current, connected, stopped, onInspect }: {
  tasks: readonly TaskSummary[];
  current: TaskView | null;
  connected: boolean;
  stopped: boolean;
  onInspect: (id: string) => void;
}) {
  const task = tasks.reduce<TaskSummary | null>((best, item) => {
    if (!best || priority(item.status) < priority(best.status) ||
        (priority(item.status) === priority(best.status) && item.updated_at > best.updated_at)) return item;
    return best;
  }, null);
  const actions = current && task && current.task.task_id === task.task_id
    && current.task.status === task.status ? current.actions : null;
  const specialists = [...new Set(actions?.flatMap(action => action.specialist ? [action.specialist] : []))];
  const evidence = actions?.flatMap(action => action.evidence) ?? [];
  const checksPassed = evidence.filter(item => item.result === 'pass').length;
  return (
    <section className="main-agent-status" aria-label="Main Agent">
      <div className="row-head">
        <strong>Main Agent</strong>
        <span role="status">{!connected ? 'Offline' : stopped ? 'Execution paused' : task ? LABELS[task.status] : 'Ready'}</span>
      </div>
      {connected && !stopped && task && <>
        <p>{task.goal}</p>
        {!!specialists.length && <p className="muted">Specialists: {specialists.join(' · ')}</p>}
        {!!evidence.length && <p>{checksPassed} / {evidence.length} recorded checks passed</p>}
        {current?.task.task_id !== task.task_id && (
          <button type="button" className="btn small" onClick={() => onInspect(task.task_id)}>Inspect mission</button>
        )}
      </>}
    </section>
  );
}
