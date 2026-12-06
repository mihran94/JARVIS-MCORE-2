import { useCallback, useEffect, useRef, useState } from 'react';

import { api } from '../api';
import type { Mission, Workflow } from '../types';

type History = Array<{ content_version: number; name: string; steps: string[] }>;

export function MissionWorkflowsPanel({ ownerId, connected }: { ownerId: string | null; connected: boolean }) {
  const [view, setView] = useState<'missions' | 'workflows'>('missions');
  const [data, setData] = useState<{ missions: Mission[]; workflows: Workflow[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [name, setName] = useState('');
  const [steps, setSteps] = useState('');
  const [history, setHistory] = useState<{ id: string; versions: History } | null>(null);
  const [editing, setEditing] = useState<{ id: string; version: number } | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const generation = useRef(0);

  const refresh = useCallback(async () => {
    const request = ++generation.current;
    try {
      const [missions, workflows] = await Promise.all([api.missions(), api.workflows()]);
      if (request !== generation.current) return;
      setData({ missions: missions.missions ?? [], workflows: workflows.workflows ?? [] });
      setError('');
      setHistory(null);
      setEditing(null);
      setDeleting(null);
    } catch (failure) {
      if (request !== generation.current) return;
      setData(null);
      setError(failure instanceof Error ? failure.message : 'Could not load missions and workflows.');
    }
  }, []);

  useEffect(() => {
    setData(null);
    setHistory(null);
    if (connected && ownerId) void refresh();
    return () => { generation.current += 1; };
  }, [connected, ownerId, refresh]);

  async function change(action: () => Promise<unknown>) {
    setBusy(true);
    setError('');
    generation.current += 1;
    try {
      await action();
      setName('');
      setSteps('');
      await refresh();
    } catch (failure) {
      setData(null);
      setHistory(null);
      const detail = failure instanceof Error ? failure.message : 'Request failed.';
      setError(`${detail} Refresh to inspect the current state before retrying.`);
    } finally {
      setBusy(false);
    }
  }

  async function showHistory(id: string) {
    setBusy(true);
    try {
      const result = await api.workflowVersions(id);
      setHistory({ id, versions: result.versions });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not load version history.');
    } finally {
      setBusy(false);
    }
  }

  const available = connected && !!ownerId;
  const canWrite = available && !!data && !busy;
  const entries = steps.split('\n').map((step) => step.trim()).filter(Boolean);

  return (
    <section className="panel block mission-workflows" aria-label="Missions and workflows">
      <div className="row-head">
        <h2>Missions and workflows</h2>
        <button type="button" className="btn" disabled={!available || busy} onClick={() => void refresh()}>Refresh</button>
      </div>
      <div className="chip-row" aria-label="Mission workspace views">
        {(['missions', 'workflows'] as const).map((item) => (
          <button key={item} type="button" className={`chip${view === item ? ' chip-on' : ''}`}
            aria-pressed={view === item} disabled={busy}
            onClick={() => { setView(item); setName(''); setSteps(''); setHistory(null); setEditing(null); setDeleting(null); }}>
            {item === 'missions' ? 'Missions' : 'Workflow review'}
          </button>
        ))}
      </div>
      {!available && <p role="status">Connect an owner session to review missions and workflows.</p>}
      {error && <p role="alert">{error}</p>}
      {available && !data && !error && <p role="status">Loading missions and workflows…</p>}
      {available && data && <>
        {view === 'missions' ? <>
          {data.missions.length === 0 && <p className="muted">No missions yet.</p>}
          <ul className="list">
            {data.missions.map((mission) => (
              <li key={mission.mission_id}>
                <div className="row-head"><strong>{mission.goal}</strong><span>{mission.status}</span></div>
                {mission.notes && <p className="muted">{mission.notes}</p>}
                {mission.execution && <p>Execution · {mission.execution.provider_id} · {mission.execution.spent_seconds.toFixed(1)} / {mission.execution.max_seconds} active seconds{mission.execution.running ? ' · Running' : ''}</p>}
                <p>{mission.progress.verified} verified / {mission.progress.total} checkpoints · Plan {mission.plan_version}</p>
                <progress value={mission.progress.settled} max={Math.max(1, mission.progress.total)} aria-label={`Progress for ${mission.goal}`} />
                <ol>{mission.checkpoints.map((checkpoint) => <li key={checkpoint.checkpoint_id}>
                  {checkpoint.title} — {checkpoint.status} · {checkpoint.evidence_count} evidence
                  {checkpoint.task_id && <p className="muted">Linked task: {checkpoint.task_id}</p>}
                  {checkpoint.detail && <p className="muted">{checkpoint.detail}</p>}
                </li>)}</ol>
                <div className="mission-actions">
                {mission.status === 'active' && (!mission.execution || mission.ready_to_complete) && <button type="button" className="btn"
                  disabled={!canWrite || !mission.ready_to_complete || !!mission.execution?.interrupted || !!mission.execution?.running}
                  onClick={() => void change(() => api.completeMission(mission.mission_id))}>
                  Complete mission
                </button>}
                {mission.status === 'active' && mission.checkpoints.some((c) => !['verified', 'skipped'].includes(c.status)) && <button type="button" className="btn primary"
                  disabled={!canWrite || mission.checkpoints.length > 8 || !!mission.execution?.running || !!mission.execution?.interrupted}
                  onClick={() => {
                    const checkpoint = mission.checkpoints.find((c) => !['verified', 'skipped'].includes(c.status));
                    if (checkpoint) void change(() => api.advanceMission(mission, checkpoint.checkpoint_id));
                  }}>
                  {mission.execution ? 'Advance mission' : 'Start mission execution'}
                </button>}
                {mission.execution?.interrupted && <button type="button" className="btn" disabled={!canWrite}
                  onClick={() => void change(() => api.recoverMission(mission.mission_id))}>Recover without execution</button>}
                {mission.status === 'blocked' && <button type="button" className="btn primary" disabled={!canWrite || !!mission.execution?.interrupted}
                  onClick={() => void change(() => api.resumeMission(mission.mission_id))}>Resume mission</button>}
                {['active', 'blocked'].includes(mission.status) && <button type="button" className="btn danger" disabled={!canWrite}
                  onClick={() => void change(() => api.cancelMission(mission.mission_id))}>Cancel mission</button>}
                </div>
              </li>
            ))}
          </ul>
        </> : <>
          {data.workflows.length === 0 && <p className="muted">No workflows proposed yet.</p>}
          <ul className="list">
            {data.workflows.map((workflow) => <li key={workflow.workflow_id}>
              <div className="row-head"><strong>{workflow.name}</strong><span>{workflow.status}</span></div>
              <p>Content version {workflow.content_version} · {workflow.is_reusable ? 'Reusable' : 'Unavailable for reuse'}{workflow.disabled ? ' · Disabled' : ''}</p>
              <ol>{workflow.steps.map((step, index) => <li key={index}>{step}</li>)}</ol>
              {!!workflow.changes?.added.length && <p>Added · {workflow.changes.added.join(' · ')}</p>}
              {!!workflow.changes?.removed.length && <p>Removed · {workflow.changes.removed.join(' · ')}</p>}
              <div className="chip-row">
                {workflow.awaiting_decision && <button type="button" className="btn" disabled={!canWrite}
                  onClick={() => void change(() => api.approveWorkflow(workflow, ownerId!))}>
                  Approve reviewed version
                </button>}
                {workflow.awaiting_decision && <button type="button" className="btn" disabled={!canWrite}
                  onClick={() => void change(() => api.rejectWorkflow(workflow, ownerId!))}>Reject proposal</button>}
                <button type="button" className="btn" disabled={!canWrite} onClick={() => {
                  setEditing({ id: workflow.workflow_id, version: workflow.version });
                  setName(workflow.name); setSteps(workflow.steps.join('\n'));
                }}>Edit proposal</button>
                <button type="button" className="btn" disabled={!canWrite}
                  onClick={() => void change(() => api.setWorkflowEnabled(workflow.workflow_id, workflow.disabled))}>
                  {workflow.disabled ? 'Enable' : 'Disable'}
                </button>
                <button type="button" className="btn" disabled={!canWrite} onClick={() => void showHistory(workflow.workflow_id)}>Version history</button>
                <button type="button" className="btn" disabled={!canWrite} onClick={() => setDeleting(workflow.workflow_id)}>Delete workflow</button>
              </div>
              {deleting === workflow.workflow_id && <div role="group" aria-label={`Delete ${workflow.name}`}>
                <p>Delete {workflow.name} and its version history?</p>
                <button type="button" className="btn" disabled={!canWrite}
                  onClick={() => void change(() => api.deleteWorkflow(workflow, ownerId!))}>Confirm delete</button>
                <button type="button" className="btn" disabled={busy} onClick={() => setDeleting(null)}>Keep workflow</button>
              </div>}
              {history?.id === workflow.workflow_id && <details open><summary>Published versions</summary>
                {history.versions.map((version) => <div key={version.content_version}>
                  <strong>Version {version.content_version} · {version.name}</strong>
                  <ol>{version.steps.map((step, index) => <li key={index}>{step}</li>)}</ol>
                </div>)}
              </details>}
            </li>)}
          </ul>
        </>}
        <form onSubmit={(event) => {
          event.preventDefault();
          if (!canWrite || !name.trim() || !entries.length) return;
          void change(() => view === 'missions'
            ? api.createMission(name.trim(), entries)
            : editing
              ? api.publishWorkflowVersion(editing.id, editing.version, name.trim(), entries)
              : api.proposeWorkflow(name.trim(), entries));
        }}>
          <label htmlFor="mission-workflow-name">{view === 'missions' ? 'Mission goal' : 'Workflow name'}</label>
          <input id="mission-workflow-name" value={name} onChange={(event) => setName(event.target.value)}
            maxLength={view === 'missions' ? 2000 : 200} disabled={!canWrite} required />
          <label htmlFor="mission-workflow-steps">{view === 'missions' ? 'Checkpoints, one per line' : 'Steps, one per line'}</label>
          <textarea id="mission-workflow-steps" value={steps} onChange={(event) => setSteps(event.target.value)}
            rows={3} disabled={!canWrite} required />
          <button type="submit" className="btn primary" disabled={!canWrite || !name.trim() || !entries.length || entries.length > (view === 'missions' ? 64 : 100)}>
            {view === 'missions' ? 'Create mission' : editing ? 'Publish revised proposal' : 'Propose workflow'}
          </button>
          {editing && <button type="button" className="btn" disabled={busy} onClick={() => {
            setEditing(null); setName(''); setSteps('');
          }}>Cancel edit</button>}
        </form>
      </>}
    </section>
  );
}
