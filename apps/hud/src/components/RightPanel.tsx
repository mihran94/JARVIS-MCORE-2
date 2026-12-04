import type { AuditEvent, TaskView } from '../types';
import { formatTime } from '../derive';

interface RightPanelProps {
  audit: AuditEvent[];
  task: TaskView | null;
  busy: boolean;
  onApprove: (actionId: string, actionHash: string) => void;
  onDeny: (actionId: string) => void;
}

export function RightPanel({ audit, task, busy, onApprove, onDeny }: RightPanelProps) {
  const pending = task ? task.actions.filter((action) => action.status === 'proposed') : [];

  return (
    <section className="panel right" aria-label="Activity and security">
      <h2>Security and approvals</h2>
      {!task ? (
        <>
          <p className="muted">Select a task to review its approvals.</p>
          <ul className="list">
            <li className="muted">nothing selected</li>
          </ul>
        </>
      ) : (
        <>
          <p className="muted">
            {pending.length
              ? `${pending.length} action(s) awaiting your exact approval.`
              : 'No approval pending for the selected task.'}
          </p>
          {pending.length === 0 ? (
            <ul className="list">
              <li className="muted">nothing pending</li>
            </ul>
          ) : (
            <ul className="list">
              {pending.map((action) => (
                <li key={action.action_id}>
                  <div className="row-head">
                    <span>
                      {action.tool_id} ({action.risk})
                    </span>
                    <span className="badge" data-s="WAITING_APPROVAL">
                      needs approval
                    </span>
                  </div>
                  <div className="task-id">{action.target ?? 'no target'}</div>
                  <div className="hashline">action_hash {action.action_hash}</div>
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
                </li>
              ))}
            </ul>
          )}
        </>
      )}

      <h2>Agent activity</h2>
      {audit.length === 0 ? (
        <ul className="list audit">
          <li className="muted">no events</li>
        </ul>
      ) : (
        <ul className="list audit">
          {audit
            .slice(-25)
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
                <div className="task-id">{formatTime(event.ts)}</div>
              </li>
            ))}
        </ul>
      )}

      <h2>News and weather</h2>
      <p className="not-configured">
        Not configured. No external data source is connected in Phase 1.
      </p>

      <h2>Communication</h2>
      <p className="not-configured">
        Not configured. No mail, calendar or messaging integration is enabled.
      </p>
    </section>
  );
}
