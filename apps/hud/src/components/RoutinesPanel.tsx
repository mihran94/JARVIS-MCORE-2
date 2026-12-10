import { useEffect, useRef, useState } from 'react';
import { api, type LocalRoutineSummary } from '../api';
import { QuietHoursPanel } from './QuietHoursPanel';

export function RoutinesPanel({ enabled }: { enabled: boolean }) {
  const operation = useRef(0);
  const inFlight = useRef(false);
  const [pending, setPending] = useState(false);
  const [items, setItems] = useState<LocalRoutineSummary[] | null>(null);
  const [notice, setNotice] = useState('');
  const [title, setTitle] = useState('');
  const [when, setWhen] = useState('');
  const [repeat, setRepeat] = useState<'none' | 'daily' | 'weekly'>('none');
  const [review, setReview] = useState<{
    title: string; dueAt: number; recurrence: 'daily' | 'weekly'; timezone: string;
  } | null>(null);
  const [cancelId, setCancelId] = useState<string | null>(null);

  useEffect(() => {
    operation.current += 1;
    inFlight.current = false;
    setItems(null);
    setPending(false);
    setNotice('');
    setReview(null);
    setCancelId(null);
    return () => { operation.current += 1; };
  }, [enabled]);

  async function request(change?: () => Promise<unknown>, message = '') {
    if (!enabled || inFlight.current) return;
    const ticket = ++operation.current;
    inFlight.current = true;
    setPending(true);
    setNotice('');
    try {
      if (change) await change();
      if (ticket !== operation.current) return;
      const result = await api.localRoutines();
      if (ticket === operation.current) {
        setItems(result.items);
        setNotice(message);
        setCancelId(null);
        if (change) { setTitle(''); setWhen(''); setRepeat('none'); setReview(null); }
      }
    } catch (error) {
      if (ticket === operation.current) {
        setItems(null);
        setNotice(error instanceof Error ? error.message + ' Read the local schedule before retrying.'
          : 'Could not read the schedule. Recheck it before retrying.');
      }
    } finally {
      if (ticket === operation.current) {
        inFlight.current = false;
        setPending(false);
      }
    }
  }

  return <section aria-label="Local routines" className="panel block">
    <div className="row-head">
      <h2>Routines</h2>
      <button type="button" className="btn small" disabled={!enabled || pending}
        onClick={() => void request()}>{pending ? 'Working…' : 'Read local schedule'}</button>
    </div>
    <p className="muted">Saved reminders, alarms, and other scheduled items on this PC. This panel saves and reads the schedule; it does not verify delivery.</p>
    <form onSubmit={event => {
      event.preventDefault();
      const dueAt = new Date(when).getTime() / 1000;
      if (!enabled || pending || !title.trim() || !Number.isFinite(dueAt)) return;
      if (repeat === 'none') {
        void request(() => api.scheduleLocalReminder(title.trim(), dueAt), 'Reminder saved to the local schedule.');
        return;
      }
      const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (!timezone) {
        setNotice('This PC did not report a timezone. Save a one-time reminder instead.');
        return;
      }
      setReview({ title: title.trim(), dueAt, recurrence: repeat, timezone });
    }}>
      <label>Reminder title <input value={title} onChange={event => { setTitle(event.target.value); setReview(null); }}
        maxLength={160} required disabled={!enabled || pending} /></label>
      <label>Time on this PC <input type="datetime-local" value={when} required disabled={!enabled || pending}
        onChange={event => { setWhen(event.target.value); setReview(null); }} /></label>
      <label>Repeat <select value={repeat} disabled={!enabled || pending}
        onChange={event => {
          const value = event.target.value;
          if (value === 'none' || value === 'daily' || value === 'weekly') setRepeat(value);
          setReview(null);
        }}>
        <option value="none">Once</option>
        <option value="daily">Daily</option>
        <option value="weekly">Weekly</option>
      </select></label>
      <button className="btn small" type="submit" disabled={!enabled || pending}>
        {repeat === 'none' ? 'Save one-time reminder' : 'Review repeating reminder'}
      </button>
    </form>
    {enabled && review && <div role="group" aria-label="Review repeating reminder">
      <strong dir="auto">{review.title}</strong>
      <p>{review.recurrence} starting {new Date(review.dueAt * 1000).toLocaleString(undefined, {
        timeZone: review.timezone,
      })} ({review.timezone}). Visible in the open JARVIS window; no OS notification.</p>
      <button type="button" className="btn small" disabled={pending}
        onClick={() => {
          setReview(null);
          void request(() => api.scheduleLocalReminder(review.title, review.dueAt, review.recurrence, review.timezone),
            'Repeating reminder saved.');
        }}>Confirm repeating reminder</button>
      <button type="button" className="btn small" disabled={pending} onClick={() => setReview(null)}>Go back</button>
    </div>}
    <QuietHoursPanel enabled={enabled} />
    {enabled && notice && <p role="status">{notice}</p>}
    {enabled && items?.length === 0 && <p role="status">No upcoming items are stored.</p>}
    {enabled && !!items?.length && <ul className="list">
      {items.map(item => <li key={item.schedule_id}>
        <strong dir="auto">{item.title}</strong>
        <p>{item.kind} · {item.recurrence === 'none' ? 'Once' : item.recurrence}</p>
        <time dateTime={new Date(item.due_at * 1000).toISOString()}>
          {new Date(item.due_at * 1000).toLocaleString()}
        </time>
        <span className="muted"> · scheduled</span>
        {item.can_cancel && cancelId !== item.schedule_id && <button className="btn small" type="button"
          disabled={pending} onClick={() => setCancelId(item.schedule_id)}>{item.can_mark_seen ? 'Cancel series…' : 'Cancel reminder…'}</button>}
        {item.can_cancel && cancelId === item.schedule_id && <div role="group" aria-label="Confirm cancelling the selected reminder">
          <button className="btn small" type="button" disabled={pending}
            onClick={() => void request(() => api.cancelLocalReminder(item.schedule_id), 'Reminder cancelled.')}>
            Confirm cancel
          </button>
          <button className="btn small" type="button" disabled={pending} onClick={() => setCancelId(null)}>Keep reminder</button>
        </div>}
      </li>)}
    </ul>}
  </section>;
}
