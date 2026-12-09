import type { ProviderInfo, StatusResponse, SystemStats, TaskSummary } from '../types';
import { describeChain, formatBytes, formatGpu, formatPercent, formatTime } from '../derive';

interface LeftPanelProps {
  system: SystemStats | null;
  status: StatusResponse | null;
  selectedTaskId: string | null;
  onSelectTask: (taskId: string) => void;
  onNavigate?: (label: string) => void;
}

function Metric({ label, value, level }: { label: string; value: string; level?: number }) {
  return (
    <div className={level === undefined ? undefined : 'metric-level'}>
      <dt>{label}</dt>
      <dd>{value}</dd>
      {level === undefined ? null : (
        <div className="holo-bar" aria-hidden="true">
          <span style={{ width: `${Math.round(Math.max(0, Math.min(1, level)) * 100)}%` }} />
        </div>
      )}
    </div>
  );
}

function SystemSection({ system }: { system: SystemStats | null }) {
  if (!system) {
    return (
      <>
        <h2>System</h2>
        <p className="muted">No system data yet.</p>
      </>
    );
  }
  const cpu =
    system.cpu_percent === null || system.cpu_percent === undefined
      ? `not probed (${system.logical_cpus} logical)`
      : `${formatPercent(system.cpu_percent)} of ${system.logical_cpus} logical`;
  const ram = system.ram_total_bytes
    ? `${formatPercent(system.ram_percent)} of ${formatBytes(system.ram_total_bytes)}`
    : 'not probed';

  return (
    <>
      <h2>System</h2>
      <dl className="metrics">
        <Metric
          label="CPU"
          value={cpu}
          level={system.cpu_percent === null || system.cpu_percent === undefined ? undefined : system.cpu_percent / 100}
        />
        <Metric
          label="RAM"
          value={ram}
          level={system.ram_percent === null || system.ram_percent === undefined ? undefined : system.ram_percent / 100}
        />
        <Metric
          label="Disk free"
          value={`${formatBytes(system.disk_free_bytes)} of ${formatBytes(system.disk_total_bytes)}`}
          level={
            system.disk_total_bytes > 0
              ? system.disk_free_bytes / system.disk_total_bytes
              : undefined
          }
        />
        <Metric label="GPU" value={formatGpu(system.gpu)} />
        <Metric label="Profile" value={system.profile || 'unknown'} />
        <Metric label="OS" value={`${system.os} ${system.os_release} (${system.machine})`} />
      </dl>
      <p className="muted">{system.profile_reason}</p>
    </>
  );
}

function ProviderSection({ providers }: { providers: ProviderInfo[] }) {
  return (
    <>
      <h2>Provider</h2>
      {providers.length === 0 ? (
        <ul className="list">
          <li className="muted">no provider registered</li>
        </ul>
      ) : (
        <ul className="list">
          {providers.map((provider) => (
            <li key={provider.provider_id}>
              <div className="row-head">
                <span>{provider.provider_id}</span>
                <span className="badge" data-s={provider.selected ? 'RUNNING' : 'BLOCKED'}>
                  {provider.selected ? 'selected' : 'inactive'}
                </span>
              </div>
              <div className="muted">{provider.title}</div>
              <div className="task-id">
                inference={String(provider.inference)} network={String(provider.network)} audio=
                {String(provider.live_audio)}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function TaskQueue({
  tasks,
  selectedTaskId,
  onSelectTask,
}: {
  tasks: TaskSummary[];
  selectedTaskId: string | null;
  onSelectTask: (taskId: string) => void;
}) {
  return (
    <>
      <h2>Task queue</h2>
      {tasks.length === 0 ? (
        <ul className="list tasks">
          <li className="muted">no tasks yet</li>
        </ul>
      ) : (
        <ul className="list tasks" role="listbox" aria-label="Task queue">
          {tasks.map((task) => (
            <li
              key={task.task_id}
              role="option"
              tabIndex={0}
              aria-selected={task.task_id === selectedTaskId}
              onClick={() => onSelectTask(task.task_id)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  onSelectTask(task.task_id);
                }
              }}
            >
              <div className="row-head">
                <span className="task-goal" title={task.goal}>{task.goal}</span>
                <span className="badge" data-s={task.status}>
                  {task.status}
                </span>
              </div>
              <div className="task-id">
                {task.task_id} · {task.source} · {task.locale} · {formatTime(task.created_at)}
              </div>
              {task.error_code ? <div className="task-id">error: {task.error_code}</div> : null}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function ResourceSection({ status }: { status: StatusResponse | null }) {
  const counts = status?.counts;
  return (
    <>
      <h2>Resources</h2>
      <dl className="metrics compact">
        <Metric label="Tasks" value={String(counts?.tasks ?? '--')} />
        <Metric label="Actions" value={String(counts?.actions ?? '--')} />
        <Metric label="Approvals" value={String(counts?.approvals ?? '--')} />
        <Metric label="Evidence" value={String(counts?.evidence ?? '--')} />
        <Metric label="Audit events" value={String(status?.audit?.count ?? '--')} />
        <Metric label="Audit chain" value={describeChain(status?.audit?.chain)} />
      </dl>
    </>
  );
}

export function LeftPanel({ system, status, selectedTaskId, onSelectTask, onNavigate }: LeftPanelProps) {
  return (
    <section className="panel left" aria-label="System and queue">
      {onNavigate && (
        <details className="intelligence-navigation">
          <summary>Intelligence navigation</summary>
          <nav aria-label="Intelligence navigation">
            {['Overview', 'AI Intelligence', 'Live Voice', 'Automation', 'Active Missions',
              'Personal Assistant', 'Applications', 'Coding Agent', 'Files and Workspace',
              'Communication', 'News and Research', 'System Monitoring', 'Activity History', 'Settings']
              .map((label) => <button type="button" className="btn" key={label}
                onClick={() => onNavigate(label)}>{label}</button>)}
          </nav>
        </details>
      )}
      {/* The queue comes first: the tasks are what the owner watches, and with the
          metrics above it the queue fell below the fold of a short panel, so the
          status of a task was cut in half. */}
      <TaskQueue
        tasks={status?.tasks ?? []}
        selectedTaskId={selectedTaskId}
        onSelectTask={onSelectTask}
      />
      <SystemSection system={system} />
      <ProviderSection providers={status?.providers ?? []} />
      <ResourceSection status={status} />
    </section>
  );
}
