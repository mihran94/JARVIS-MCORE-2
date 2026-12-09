import { useEffect, useState } from 'react';

import { api, type EditorId, type MediaEditor, type SavedProject } from '../api';
import type { ControlApp } from '../types';

const EDITORS: Record<EditorId, string> = {
  vscode: 'Visual Studio Code',
  notepad: 'Notepad',
  capcut: 'CapCut',
  aftereffects: 'Adobe After Effects',
};

function CopyText({ value, label }: { value: string; label: string }) {
  const [notice, setNotice] = useState('');
  return <>
    <button className="btn" type="button" onClick={async () => {
      try {
        await navigator.clipboard.writeText(value);
        setNotice('Copied.');
      } catch {
        setNotice('Clipboard unavailable. Select and copy the displayed text.');
      }
    }}>{label}</button>
    {notice && <span role="status">{notice}</span>}
  </>;
}

const EMPTY_PROJECT: SavedProject = { name: '', folder: '', editor: 'vscode' };

export function SavedProjects({ onReviewTask, stopped }: { onReviewTask?: (id: string) => void; stopped: boolean }) {
  const [projects, setProjects] = useState<SavedProject[] | null>(null);
  const [draft, setDraft] = useState(EMPTY_PROJECT);
  const [installed, setInstalled] = useState<ControlApp[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    let active = true;
    void api.savedProjects().then(({ projects }) => {
      if (active) setProjects(projects);
    }).catch(() => { if (active) setNotice('Could not read saved projects.'); });
    void api.controlApps().then(({ apps }) => {
      if (active) setInstalled(apps);
    }).catch(() => { if (active) setInstalled(null); });
    return () => { active = false; };
  }, []);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setNotice('');
    try {
      await action();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Project action failed.');
    } finally {
      setBusy(false);
    }
  };

  return <section className="workbench" aria-labelledby="saved-projects-title">
    <h3 id="saved-projects-title">Saved projects</h3>
    <p className="muted">Bookmarks stay on this PC. Saving a matching name updates its folder and editor.</p>
    <form onSubmit={(event) => {
      event.preventDefault();
      void run(async () => {
        const response = await api.saveProject(draft);
        setProjects(response.projects);
        setDraft(EMPTY_PROJECT);
        setNotice('Project bookmark saved.');
      });
    }}>
      <label>Project name<input value={draft.name} required maxLength={80}
        onChange={(event) => setDraft({ ...draft, name: event.target.value })} /></label>
      <label>Windows folder path<input value={draft.folder} required maxLength={1024}
        onChange={(event) => setDraft({ ...draft, folder: event.target.value })}
        placeholder="C:ProjectsMy Project" /></label>
      <label>Preferred editor<select value={draft.editor}
        onChange={(event) => setDraft({ ...draft, editor: event.target.value as EditorId })}>
        {Object.entries(EDITORS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <button className="btn primary" type="submit" disabled={busy || projects === null}>Save project</button>
    </form>
    {notice && <p role="status">{notice}</p>}
    <ul className="list">
      {(projects ?? []).map((project) => <li key={project.name}>
        <strong>{project.name}</strong>
        <div>{EDITORS[project.editor]}</div>
        <code className="workbench-path">{project.folder}</code>
        <div className="workbench-actions">
          <CopyText value={project.folder} label="Copy folder path" />
          <button className="btn" type="button" disabled={busy} onClick={() => setDraft(project)}>Edit bookmark</button>
          <button className="btn" type="button" disabled={busy} onClick={() => void run(async () => {
            const response = await api.removeProject(project.name);
            setProjects(response.projects);
            setNotice('Bookmark removed.');
          })}>Remove bookmark</button>
        </div>
      </li>)}
    </ul>
    <h3>Editor shortcuts</h3>
    <ul className="list">
      {Object.entries(EDITORS).map(([id, name]) => {
        const app = installed?.find((item) => item.app_id === id);
        return <li key={id}><strong>{name}</strong>
          <div className="muted">{app?.installed ? 'Detected on this PC' : app ? 'Installation not detected' : 'Detection unavailable'}</div>
        </li>;
      })}
    </ul>
    <p className="muted">Paste a saved folder path into the editor’s Open dialog. Notepad can also open through the task queue after exact approval. Enable Notepad and Window scope in Workspace first.</p>
    <button className="btn" type="button" disabled={busy || stopped || !onReviewTask}
      onClick={() => void run(async () => {
        const { task } = await api.requestNotepad();
        onReviewTask?.(task.task_id);
      })}>Request Notepad launch</button>
  </section>;
}

export function MediaHandoffs({ stopped, onReviewTask }: {
  stopped: boolean;
  onReviewTask?: (id: string) => void;
}) {
  const [flowUrl, setFlowUrl] = useState('https://flow.google.com/');
  const [openingFlow, setOpeningFlow] = useState(false);
  const [flowError, setFlowError] = useState('');
  const [target, setTarget] = useState<MediaEditor>('capcut');
  const [title, setTitle] = useState('');
  const [timeline, setTimeline] = useState('');
  const [path, setPath] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  return <section className="workbench" aria-labelledby="video-editors-title">
    <h3 id="video-editors-title">Video editors</h3>
    <h4>Google Flow</h4>
    <p className="muted">Enable Chrome, Window and Google Flow origin in Workspace. Review the exact destination in the task queue.</p>
    <form onSubmit={async (event) => {
      event.preventDefault();
      setOpeningFlow(true);
      setFlowError('');
      try {
        const { task } = await api.requestFlow(flowUrl.trim());
        onReviewTask?.(task.task_id);
      } catch (failure) {
        setFlowError(failure instanceof Error ? failure.message : 'Could not request Chrome launch.');
      } finally {
        setOpeningFlow(false);
      }
    }}>
      <label>Google Flow project URL<input type="url" required value={flowUrl}
        onChange={(event) => setFlowUrl(event.target.value)} /></label>
      <button className="btn" type="submit" disabled={stopped || openingFlow || !onReviewTask}>
        Request Chrome launch
      </button>
    </form>
    {flowError && <p role="alert">{flowError}</p>}
    <h4>Caption exports</h4>
    <form onSubmit={async (event) => {
      event.preventDefault();
      setBusy(true);
      setError('');
      setPath('');
      try {
        const result = await api.exportEditorHandoff({ title, target, timeline });
        setPath(result.path);
      } catch (failure) {
        setError(failure instanceof Error ? failure.message : 'Could not write editor handoff.');
      } finally {
        setBusy(false);
      }
    }}>
      <label><span id="workbench-video-editor">Video editor</span><select aria-labelledby="workbench-video-editor" value={target} disabled={busy} onChange={(event) => {
        setTarget(event.target.value as MediaEditor);
        setPath('');
        setError('');
      }}>
        <option value="capcut">CapCut · SRT captions</option>
        <option value="aftereffects">After Effects · editable caption composition</option>
      </select></label>
      <label>Timeline title<input value={title} required maxLength={80} onChange={(event) => setTitle(event.target.value)} /></label>
      <label>Caption timing<textarea value={timeline} required rows={7} maxLength={16000}
        aria-describedby="caption-format" onChange={(event) => setTimeline(event.target.value)}
        placeholder={'0 | 2.5 | Opening caption\n2.5 | 5 | Next caption'} /></label>
      <p className="muted" id="caption-format">One row per caption. Enter start seconds, end seconds and text separated by |.</p>
      <button className="btn primary" type="submit" disabled={busy || stopped}>
        {busy ? 'Writing…' : 'Export handoff'}
      </button>
    </form>
    {error && <p role="alert">{error}</p>}
    {path && <div role="status">
      <p>Handoff saved on this PC.</p>
      <code className="workbench-path">{path}</code>
      <p>{target === 'capcut'
        ? 'Import this SRT in CapCut alongside your video.'
        : 'Run this JSX from File → Scripts → Run Script File in After Effects. It creates a new 1080p caption composition.'}</p>
      <CopyText value={path} label="Copy handoff path" />
    </div>}
  </section>;
}

const BUSINESS_TEMPLATES = {
  reply: {
    title: 'Fiverr client reply',
    label: 'Confirmed request or scope',
    build: (brief: string) => `Hi, thanks for reaching out. Here’s the scope I have so far:\n\n${brief}\n\nCould you confirm the deadline and share any reference files or delivery requirements still outstanding? Once the scope is confirmed, I can provide a quote here on Fiverr.`,
  },
  gig: {
    title: 'Fiverr gig',
    label: 'Service and deliverables',
    build: (brief: string) => `Gig description\n\n${brief}\n\nBasic package: [scope and price]\nStandard package: [scope and price]\nPremium package: [scope and price]\n\nBuyer requirements: [inputs and references]\nFAQ: [delivery time, revisions and formats]`,
  },
  delivery: {
    title: 'Delivery or revision',
    label: 'Items ready for the client to review',
    build: (brief: string) => `Hi, here’s the summary for your review:\n\n${brief}\n\nPlease let me know if you have feedback.\n\nBefore sending: verify the listed files, formats, captions and requested revisions.`,
  },
  website: {
    title: 'Website content update',
    label: 'Page and proposed copy',
    build: (brief: string) => `Website update draft\n\n${brief}\n\nPage title: [confirm]\nMeta description: [confirm]\nCall to action and destination: [confirm]\n\nBefore publishing: check links, mobile layout and contact details.`,
  },
};

export function BusinessDrafts() {
  const [kind, setKind] = useState<keyof typeof BUSINESS_TEMPLATES>('reply');
  const [brief, setBrief] = useState('');
  const [draft, setDraft] = useState('');
  const template = BUSINESS_TEMPLATES[kind];
  return <section className="workbench" aria-labelledby="business-drafts-title">
    <h3 id="business-drafts-title">Business drafts</h3>
    <p className="muted">Prepare and review drafts locally before copying them.</p>
    <form onSubmit={(event) => {
      event.preventDefault();
      setDraft(template.build(brief.trim()));
    }}>
      <label>Draft template<select value={kind} onChange={(event) => {
        setKind(event.target.value as keyof typeof BUSINESS_TEMPLATES);
        setDraft('');
      }}>
        {Object.entries(BUSINESS_TEMPLATES).map(([id, item]) => <option key={id} value={id}>{item.title}</option>)}
      </select></label>
      <label>{template.label}<textarea required value={brief} rows={5} maxLength={4000}
        onChange={(event) => setBrief(event.target.value)} /></label>
      <button className="btn primary" type="submit" disabled={!brief.trim()}>Prepare draft</button>
    </form>
    {draft && <div className="workbench">
      <label>Review and edit draft<textarea value={draft} rows={9} onChange={(event) => setDraft(event.target.value)} /></label>
      <CopyText value={draft} label="Copy draft" />
    </div>}
  </section>;
}
