import { useEffect, useRef, useState } from 'react';
import type { ChatAttachment } from '../api';

const TEXT_EXTENSION = /\.(?:txt|md|csv|json|yaml|yml|log|html|css|js|ts|py|xml)$/i;
const PRIVATE_PATH = /^(?:\.|node_modules$|build$|dist$|venv$|secrets?(?:[._-]|$)|credentials?(?:[._-]|$)|passwords?(?:[._-]|$)|tokens?(?:[._-]|$)|api[._-]?keys?(?:[._-]|$))/i;
const MAX_FILES = 8;
const MAX_FILE_BYTES = 24 * 1024;
const MAX_TOTAL_CHARS = 8000;

export async function previewAttachmentFiles(files: ArrayLike<File>): Promise<ChatAttachment[]> {
  const staged: ChatAttachment[] = [];
  let remaining = MAX_TOTAL_CHARS;
  for (let index = 0; index < Math.min(files.length, 500); index++) {
    if (staged.length === MAX_FILES || remaining === 0) break;
    const file = files[index];
    const components = (file.webkitRelativePath || file.name).split(/[\\/]/);
    if (!TEXT_EXTENSION.test(file.name) || file.name.length > 180 || file.size > MAX_FILE_BYTES ||
        components.some(component => PRIVATE_PATH.test(component))) continue;
    try {
      const text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
      if (!text.trim() || text.includes('\u0000') || text.length > remaining) continue;
      staged.push({ name: file.name, text });
      remaining -= text.length;
    } catch { /* Invalid UTF-8 or unreadable files stay out of staging. */ }
  }
  return staged;
}

interface AttachmentPanelProps {
  attachments: ChatAttachment[];
  armed: boolean;
  onChange: (items: ChatAttachment[]) => void;
  onArmed: (enabled: boolean) => void;
}

export function AttachmentPanel({ attachments, armed, onChange, onArmed }: AttachmentPanelProps) {
  const [selected, setSelected] = useState(0);
  const [busy, setBusy] = useState(false);
  const [skipped, setSkipped] = useState(0);
  const [clipboardStatus, setClipboardStatus] = useState('');
  const clipboardRequest = useRef(0);
  useEffect(() => () => { clipboardRequest.current += 1; }, []);
  const preview = attachments[Math.min(selected, Math.max(0, attachments.length - 1))];

  async function stage(files: FileList) {
    setBusy(true);
    onArmed(false);
    const staged = await previewAttachmentFiles(files);
    onChange(staged);
    setSelected(0);
    setSkipped(files.length - staged.length);
    setBusy(false);
  }

  async function stageClipboard() {
    if (busy) return;
    const request = ++clipboardRequest.current;
    setBusy(true);
    setClipboardStatus('');
    try {
      if (!navigator.clipboard?.readText) {
        setClipboardStatus('Clipboard access is unavailable. Save as a text file and use Choose text files.');
        return;
      }
      const text = await navigator.clipboard.readText();
      if (request !== clipboardRequest.current) return;
      if (!text.trim() || text.includes('\u0000') || text.length > MAX_TOTAL_CHARS ||
          new TextEncoder().encode(text).length > MAX_FILE_BYTES) {
        setClipboardStatus('Clipboard text is empty, unsupported, or above the source size limit.');
        return;
      }
      const next = [...attachments.filter(item => item.name !== 'Clipboard text'), { name: 'Clipboard text', text }];
      if (next.length > MAX_FILES || next.reduce((sum, item) => sum + item.text.length, 0) > MAX_TOTAL_CHARS) {
        setClipboardStatus('The current sources are full. Remove one before staging clipboard text.');
        return;
      }
      onArmed(false);
      onChange(next);
      setSelected(next.length - 1);
      setClipboardStatus('Clipboard text staged locally. It was not sent.');
    } catch {
      if (request === clipboardRequest.current) setClipboardStatus('Clipboard access was denied or unavailable. Nothing was staged.');
    } finally { if (request === clipboardRequest.current) setBusy(false); }
  }

  return (
    <section className="attachment-panel" aria-labelledby="attachments-title">
      <h3 id="attachments-title">Files &amp; folders</h3>
      <p className="muted">Preview up to eight UTF-8 files, with 8,000 characters in total.</p>
      <button type="button" className="btn small" disabled={busy}
        onClick={() => void stageClipboard()}>Stage clipboard text</button>
      {clipboardStatus && <p role="status">{clipboardStatus}</p>}
      <label>Choose text files <input type="file" multiple disabled={busy} onChange={event => {
        if (event.target.files?.length) void stage(event.target.files);
      }} /></label>
      <label>Choose a folder <input type="file" multiple disabled={busy}
        ref={input => { input?.setAttribute('webkitdirectory', ''); }} onChange={event => {
          if (event.target.files?.length) void stage(event.target.files);
        }} /></label>
      {skipped > 0 && <p role="status">{skipped} file(s) skipped by the type, size, or privacy limits.</p>}
      {preview && <>
        <label>Selected file <select value={selected < attachments.length ? selected : 0} onChange={event => setSelected(Number(event.target.value))}>
          {attachments.map((item, index) => <option key={index} value={index}>{item.name}</option>)}
        </select></label>
        <pre className="attachment-preview" dir="auto">{preview.text}</pre>
        <div className="btn-row">
          <button type="button" className="btn" disabled={busy} onClick={() => {
            onArmed(false);
            onChange(attachments.filter((item) => item !== preview));
            setSelected(0);
          }}>Remove selected</button>
          <button type="button" className="btn" disabled={busy} onClick={() => { onArmed(false); onChange([]); setSkipped(0); }}>Clear selection</button>
        </div>
        <label><input type="checkbox" checked={armed} disabled={busy}
          onChange={event => onArmed(event.target.checked)} /> Send selected text with my next Gemini Chat message</label>
      </>}
    </section>
  );
}
