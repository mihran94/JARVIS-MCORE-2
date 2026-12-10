import type { TaskStatus, TaskSummary, TaskView } from '../types';

const stateLabels: Record<TaskStatus, string> = {
  RECEIVED: 'Received', PLANNED: 'Planned', WAITING_APPROVAL: 'Approval needed',
  QUEUED: 'Queued', RUNNING: 'Running', VERIFYING: 'Verifying', SUCCEEDED: 'Completed',
  BLOCKED: 'Blocked', FAILED: 'Failed', CANCELLED: 'Cancelled',
  NEEDS_RECONCILIATION: 'Needs review',
};

const pending = (task: TaskSummary) => task.status === 'WAITING_APPROVAL';
const active = (task: TaskSummary) => ['RUNNING', 'VERIFYING'].includes(task.status);
const queued = (task: TaskSummary) => ['RECEIVED', 'PLANNED', 'QUEUED'].includes(task.status);

export function MissionStatus({ tasks, detail, connected, stopped, onInspect }: {
  tasks: TaskSummary[];
  detail: TaskView | null;
  connected: boolean;
  stopped: boolean;
  onInspect: (id: string) => void;
}) {
  const recent = [...tasks].sort((a, b) => b.updated_at - a.updated_at);
  const approvals = recent.filter(pending);
  const running = recent.filter(active);
  const queue = recent.filter(queued);
  const focus = approvals.at(0) ?? running.at(0) ?? queue.at(0) ?? recent.at(0);
  const state = stopped ? 'STOPPED' : !connected ? 'OFFLINE' : focus?.status ?? 'READY';
  const label = state === 'STOPPED' ? 'Execution paused' : state === 'OFFLINE' ? 'Backend offline'
    : state === 'READY' ? 'Ready' : stateLabels[state];
  const evidence = focus && detail?.task.task_id === focus.task_id && detail.task.status === focus.status
    ? detail.actions.flatMap(action => action.evidence) : [];
  const passed = evidence.filter(item => item.result === 'pass').length;
  return (
    <section className="hud-mission-signal" data-mission-state={state} aria-labelledby="hud-main-agent">
      <div className="hud-mission-head">
        <h2 id="hud-main-agent">Main Agent</h2>
        <span className="hud-mission-state" role="status">{label}</span>
      </div>
      {connected && !stopped && focus ? (
        <>
          <p className="hud-mission-goal">{focus.goal}</p>
          <div className="hud-mission-details">
            <span>{running.length} active · {approvals.length} awaiting approval · {queue.length} queued</span>
            {evidence.length ? <span>{passed}/{evidence.length} checks passed</span> : null}
            <button type="button" className="btn small" onClick={() => onInspect(focus.task_id)}>Inspect task</button>
          </div>
        </>
      ) : <p className="muted">{stopped ? 'New actions are paused.' : !connected
        ? 'Task status is unavailable.' : 'No missions yet.'}</p>}
    </section>
  );
}
