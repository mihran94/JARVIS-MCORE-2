import type { ActionView, AuditEvent, TaskView } from '../types';
import { formatTime } from '../derive';

interface TaskDetailProps {
  task: TaskView | null;
  busy: boolean;
  onApprove: (actionId: string, actionHash: string) => void;
  onDeny: (actionId: string) => void;
  onRun: (taskId: string) => void;
  onCancel: (taskId: string) => void;
  onPreparePublicSearchRead?: (taskId: string) => void;
}

function KeyValue({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function ActionCard({
  action,
  taskStatus,
  busy,
  onApprove,
  onDeny,
}: {
  action: ActionView;
  taskStatus: string;
  busy: boolean;
  onApprove: (actionId: string, actionHash: string) => void;
  onDeny: (actionId: string) => void;
}) {
  const canDecide = action.status === 'proposed' && taskStatus === 'WAITING_APPROVAL';
  // An approval request that has expired must not be offered: the backend would
  // refuse it, and an owner who clicks a dead button learns nothing.
  const expired = action.expires_at * 1000 <= Date.now();
  return (
    <div className="action-card" data-expired={String(expired)}>
      <h3>
        {action.seq}. {action.tool_id} v{action.tool_version}
      </h3>
      <div className="kv">
        {action.specialist ? <KeyValue label="Specialist" value={action.specialist} /> : null}
        <KeyValue label="Risk" value={action.risk} />
        <KeyValue label="Status" value={action.status} />
        <KeyValue label="Effects" value={action.effects.join(', ')} />
        <KeyValue label="Target" value={action.target ?? 'none'} />
        <KeyValue label="Arguments" value={JSON.stringify(action.typed_args)} />
        <KeyValue label="Expires" value={formatTime(action.expires_at)} />
        <KeyValue label="Action hash" value={action.action_hash} />
      </div>

      {action.result ? (
        <div className="kv">
          <KeyValue label="Result" value={action.result.status} />
          <KeyValue label="Output" value={JSON.stringify(action.result.output)} />
          {action.result.error_code ? (
            <KeyValue label="Error code" value={action.result.error_code} />
          ) : null}
        </div>
      ) : null}

      {expired ? (
        <p className="not-configured">
          This approval request expired at {formatTime(action.expires_at)}. Plan the task again to get a fresh one.
        </p>
      ) : null}

      {action.evidence.length > 0 ? (
        <ul className="evidence">
          {action.evidence.map((item) => (
            <li key={item.evidence_id} data-r={item.result}>
              {item.kind} {item.result}: {item.detail ?? ''}
              {item.checksum ? ` (sha256 ${item.checksum.slice(0, 16)}…)` : ''}
            </li>
          ))}
        </ul>
      ) : null}

      {action.approvals.length > 0 ? (
        <div className="hashline">
          {action.approvals
            .map(
              (approval) =>
                `approval ${approval.decision} expires ${formatTime(approval.expires_at)}${
                  approval.consumed_at ? ' CONSUMED' : ' unused'
                }`,
            )
            .join(' | ')}
        </div>
      ) : null}

      {canDecide ? (
        <div className="btn-row">
          <button
            type="button"
            className="btn small primary"
            disabled={busy}
            onClick={() => onApprove(action.action_id, action.action_hash)}
          >
            Approve this exact action
          </button>
          <button
            type="button"
            className="btn small danger"
            disabled={busy}
            onClick={() => onDeny(action.action_id)}
          >
            Deny
          </button>
        </div>
      ) : null}
    </div>
  );
}

function AuditTrail({ events }: { events: AuditEvent[] }) {
  return (
    <>
      <h3>Audit trail for this task</h3>
      <ul className="list audit">
        {events
          .slice(-12)
          .reverse()
          .map((event) => (
            <li key={event.event_id}>
              <div>
                #{event.seq} {event.event}
              </div>
              <div className="task-id">
                {event.decision ?? '-'} · {event.actor}
                {event.reason ? ` · ${event.reason}` : ''}
              </div>
            </li>
          ))}
      </ul>
    </>
  );
}

export function TaskDetail({ task, busy, onApprove, onDeny, onRun, onCancel, onPreparePublicSearchRead }: TaskDetailProps) {
  if (!task) {
    return (
      <section className="detail" aria-label="Selected task">
        <h2>Task detail</h2>
        <p className="muted">
          Select a task in the queue to inspect its plan, approvals, evidence and audit trail.
        </p>
      </section>
    );
  }

  const record = task.task;
  const pending = task.actions.filter((action) => action.status === 'proposed');
  const canDecide = record.status === 'WAITING_APPROVAL' && pending.length > 0;
  const canRun = record.status === 'QUEUED';
  const canCancel = ['WAITING_APPROVAL', 'PLANNED', 'RECEIVED', 'QUEUED'].includes(record.status);
  const navigation = task.actions.length === 1 ? task.actions[0] : null;
  const navigationUrl = navigation?.typed_args.url;
  const mayReadPublicSearch = record.status === 'SUCCEEDED' && navigation?.tool_id === 'control.browser_navigate'
    && typeof navigationUrl === 'string' && navigationUrl.startsWith('https://duckduckgo.com/?q=')
    && navigation.evidence.some(item => item.result === 'pass' && item.kind === 'control_observation');

  return (
    <section className="detail" aria-label="Selected task">
      <h2>Task detail</h2>

      {/* The primary actions must never be clipped by the scrolling panel, so they stick. */}
      {canDecide || canRun || canCancel ? (
        <div className="detail-actions">
          {canDecide
            ? pending.map((action) => (
                <span key={action.action_id} className="detail-action-group">
                  <button
                    type="button"
                    className="btn small primary"
                    disabled={busy || action.expires_at * 1000 <= Date.now()}
                    title={
                      action.expires_at * 1000 <= Date.now()
                        ? 'This approval request has expired'
                        : 'Approve this exact action'
                    }
                    onClick={() => onApprove(action.action_id, action.action_hash)}
                  >
                    Approve {action.tool_id}
                  </button>
                  <button
                    type="button"
                    className="btn small danger"
                    disabled={busy}
                    onClick={() => onDeny(action.action_id)}
                  >
                    Deny
                  </button>
                </span>
              ))
            : null}
          {canRun ? (
            <button type="button" className="btn small primary" disabled={busy} onClick={() => onRun(record.task_id)}>
              Run this task
            </button>
          ) : null}
          {canCancel ? (
            <button type="button" className="btn small" disabled={busy} onClick={() => onCancel(record.task_id)}>
              Cancel task
            </button>
          ) : null}
        </div>
      ) : null}

      {mayReadPublicSearch && onPreparePublicSearchRead && <div className="btn-row">
        <button type="button" className="btn small" disabled={busy}
          onClick={() => onPreparePublicSearchRead(record.task_id)}>Prepare read of search page</button>
        <span className="muted">This prepares a separate task, not a new navigation or a summary.</span>
      </div>}

      <div className="kv">
        <KeyValue label="Task" value={record.task_id} />
        <KeyValue label="Status" value={record.status} />
        <KeyValue label="Goal" value={record.goal} />
        <KeyValue label="Provider" value={record.provider_id ?? '-'} />
        <KeyValue label="Plan hash" value={record.plan_hash ?? '-'} />
        <KeyValue label="Created" value={formatTime(record.created_at)} />
        {record.error_code ? (
          <KeyValue label="Error" value={`${record.error_code}: ${record.error_detail ?? ''}`} />
        ) : null}
      </div>

      {new Set(task.actions.map((action) => action.specialist).filter(Boolean)).size > 1 ? (
        <p aria-live="polite">
          Agent workflow: {task.actions.filter((action) =>
            action.status === 'succeeded' && action.evidence.length > 0 &&
            action.evidence.every((item) => item.result === 'pass')).length} of {task.actions.length} steps verified
        </p>
      ) : null}
      {task.actions.map((action) => (
        <ActionCard
          key={action.action_id}
          action={action}
          taskStatus={record.status}
          busy={busy}
          onApprove={onApprove}
          onDeny={onDeny}
        />
      ))}

      <AuditTrail events={task.audit} />
    </section>
  );
}
