import { useState } from 'react';

import { api } from '../api';
import type { DotHandoffPreview, DotReplyPreview } from '../types';

export function DotHandoffPanel({ stopped }: { stopped: boolean }) {
  const [link, setLink] = useState('');
  const [goal, setGoal] = useState('');
  const [pastedReply, setPastedReply] = useState('');
  const [draft, setDraft] = useState<DotHandoffPreview | null>(null);
  const [review, setReview] = useState<DotReplyPreview | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  function reset() {
    setDraft(null);
    setReview(null);
    setPastedReply('');
    setMessage('');
  }

  async function prepare() {
    if (busy || stopped || !link.trim() || !goal.trim()) return;
    reset();
    setBusy(true);
    try {
      const result = await api.previewDotHandoff(link.trim(), goal.trim());
      if (!result.destination?.url || !result.handoff_id || result.sent !== false || result.dispatched !== false) {
        setMessage('The preview could not be verified. No draft is available.');
        return;
      }
      setDraft(result);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : 'The local preview failed.');
    } finally { setBusy(false); }
  }

  async function inspectReply() {
    if (busy || stopped || !draft || !pastedReply.trim()) return;
    setReview(null);
    setMessage('');
    setBusy(true);
    try {
      const result = await api.previewDotReply(draft.handoff_id, pastedReply);
      if (result.handoff_id !== draft.handoff_id || result.auto_run !== false || result.activated !== false) {
        setMessage('The local reply preview could not be verified.');
        return;
      }
      setReview(result);
      setPastedReply('');
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : 'The local reply preview failed.');
    } finally { setBusy(false); }
  }

  return (
    <section className="provider-row dot-handoff-panel" aria-label="Dot handoff">
      <h3>Dot handoff</h3>
      <p className="muted">Prepare a draft for one chat you choose. JARVIS does not open, read or send messages to ChatGPT from this panel.</p>
      {stopped && <p role="status">Resume execution before preparing a handoff.</p>}
      <form className="dot-handoff-fields" onSubmit={(event) => { event.preventDefault(); void prepare(); }}>
        <label htmlFor="dot-chat-link">Private ChatGPT conversation link</label>
        <input id="dot-chat-link" className="cap-input" type="url" maxLength={2048} value={link}
          spellCheck={false} autoComplete="off" disabled={busy}
          onChange={(event) => { setLink(event.target.value); reset(); }} />
        <label htmlFor="dot-goal">What should Dot review?</label>
        <textarea id="dot-goal" className="cap-input" rows={3} maxLength={4000} value={goal}
          disabled={busy} onChange={(event) => { setGoal(event.target.value); reset(); }} />
        <button type="submit" className="btn" disabled={busy || stopped || !link.trim() || !goal.trim()}>
          Preview draft
        </button>
      </form>
      {draft && <>
        <h4>Review before copying</h4>
        <p>Destination: <span className="dot-handoff-text">{draft.destination.url}</span></p>
        <textarea aria-label="Prepared draft" className="cap-input" readOnly rows={7} value={draft.text} />
        {draft.redactions.length > 0 && <p className="muted">Removed: {draft.redactions.join(', ')}</p>}
        <button type="button" className="btn" disabled={stopped} onClick={async () => {
          try {
            await navigator.clipboard.writeText(draft.text);
            setMessage('Copied. Paste it into the chat you reviewed and send it yourself.');
          } catch { setMessage('Clipboard unavailable. Select and copy the draft manually.'); }
        }}>Copy draft</button>
        <form className="dot-handoff-fields" onSubmit={(event) => { event.preventDefault(); void inspectReply(); }}>
          <label htmlFor="dot-reply">Paste Dot’s reply for local review</label>
          <textarea id="dot-reply" className="cap-input" rows={4} maxLength={16000}
            value={pastedReply} disabled={busy}
            onChange={(event) => { setPastedReply(event.target.value); setReview(null); }} />
          <button type="submit" className="btn" disabled={busy || stopped || !pastedReply.trim()}>Review reply</button>
        </form>
      </>}
      {review && <section aria-label="Untrusted reply preview">
        <h4>Reply preview · untrusted</h4>
        <p className="muted">Nothing was run, approved or applied.</p>
        {review.text && <pre className="dot-handoff-text">{review.text}</pre>}
        {review.rejected.length > 0 && <ul>{review.rejected.map((reason) => <li key={reason}>{reason}</li>)}</ul>}
      </section>}
      {message && <p role="status">{message}</p>}
    </section>
  );
}
