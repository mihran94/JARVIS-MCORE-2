import { useEffect, useState } from 'react';
import { api, type PrivateNote } from '../api';

export function MemoryNotes({ initialDraft = '', initialQuery = '' }: { initialDraft?: string; initialQuery?: string }) {
  const [draft, setDraft] = useState(initialDraft);
  const [query, setQuery] = useState(initialQuery);
  const [appliedQuery, setAppliedQuery] = useState(initialQuery);
  const [notes, setNotes] = useState<PrivateNote[] | null>(null);
  const [editing, setEditing] = useState<string>();
  const [deleting, setDeleting] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [listError, setListError] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let active = true;
    setNotes(null);
    setListError('');
    void api.privateNotes(appliedQuery).then((result) => {
      if (active) setNotes(result.items ?? []);
    }).catch(() => { if (active) setListError('Could not read the local notes.'); });
    return () => { active = false; };
  }, [appliedQuery, revision]);

  async function save() {
    if (!draft.trim() || busy) return;
    setBusy(true);
    try {
      await api.saveNote(draft, editing);
      setDraft('');
      setEditing(undefined);
      setAppliedQuery('');
      setQuery('');
      setNotice('Note saved on this PC.');
      setRevision(value => value + 1);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not save the note.');
    } finally { setBusy(false); }
  }

  async function remove(id: string) {
    setBusy(true);
    try {
      await api.deleteNote(id);
      if (editing === id) { setEditing(undefined); setDraft(''); }
      setDeleting(undefined);
      setNotice('Note deleted.');
      setRevision(value => value + 1);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not delete the note.');
    } finally { setBusy(false); }
  }

  return (
    <section className="memory-notes" aria-labelledby="memory-notes-title">
      <h3 id="memory-notes-title">Private notes</h3>
      <p className="muted">Notes are saved on this PC and stay out of AI prompts.</p>
      <form onSubmit={event => { event.preventDefault(); void save(); }}>
        <label htmlFor="private-note-draft">{editing ? 'Edit note' : 'Note to save'}</label>
        <textarea id="private-note-draft" dir="auto" rows={4} maxLength={4000} value={draft}
          onChange={event => setDraft(event.target.value)} />
        <div className="btn-row">
          <button type="submit" className="btn primary" disabled={busy || !draft.trim()}>{editing ? 'Save changes' : 'Save note'}</button>
          {editing && <button type="button" className="btn" disabled={busy} onClick={() => { setEditing(undefined); setDraft(''); }}>Cancel edit</button>}
        </div>
      </form>
      <form className="memory-search" onSubmit={event => {
        event.preventDefault(); setAppliedQuery(query.trim()); setRevision(value => value + 1);
      }}>
        <label htmlFor="private-note-search">Search notes</label>
        <div className="btn-row">
          <input id="private-note-search" type="search" dir="auto" maxLength={200} value={query}
            onChange={event => setQuery(event.target.value)} />
          <button className="btn" type="submit">Search</button>
        </div>
      </form>
      {notice && <p role="status">{notice}</p>}
      {listError ? <p role="alert">{listError}</p> : notes === null ? <p>Loading notes…</p>
        : notes.length === 0 ? <p className="muted">{appliedQuery ? 'No matching notes.' : 'No notes saved yet.'}</p>
        : <ul className="list">
          {notes.map(note => (
            <li key={note.memory_id}>
              <p className="private-note-content" dir="auto">{note.content}</p>
              <div className="btn-row">
                <button type="button" className="btn" disabled={busy} onClick={() => {
                  setEditing(note.memory_id); setDraft(note.content); setDeleting(undefined);
                  document.getElementById('private-note-draft')?.focus();
                }}>Edit</button>
                {deleting === note.memory_id ? <>
                  <button type="button" className="btn danger" disabled={busy} onClick={() => void remove(note.memory_id)}>Delete this note</button>
                  <button type="button" className="btn" disabled={busy} onClick={() => setDeleting(undefined)}>Keep note</button>
                </> : <button type="button" className="btn" disabled={busy} onClick={() => setDeleting(note.memory_id)}>Delete</button>}
              </div>
            </li>
          ))}
        </ul>}
    </section>
  );
}
