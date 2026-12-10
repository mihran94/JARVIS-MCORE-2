import { useEffect, useRef, useState } from 'react';
import { api, type LocalRoutineSummary } from '../api';

const REMINDER_REFRESH_MS = 30_000;
const occurrenceKey = (item: LocalRoutineSummary) => `${item.schedule_id}:${item.due_at}`;

export function DueReminderStrip({ enabled }: { enabled: boolean }) {
  const [items, setItems] = useState<LocalRoutineSummary[]>([]);
  const [dismissId, setDismissId] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const token = useRef(0);
  const refreshing = useRef<symbol | null>(null);
  const mutation = useRef<symbol | null>(null);

  useEffect(() => {
    const generation = ++token.current;
    setItems([]);
    setDismissId(null);
    setPendingId(null);
    setNotice('');
    refreshing.current = null;
    mutation.current = null;
    if (!enabled) return;
    async function refresh() {
      if (document.hidden || refreshing.current || mutation.current) return;
      const request = Symbol();
      refreshing.current = request;
      try {
        const { items: due } = await api.dueLocalReminders();
        if (token.current === generation && refreshing.current === request) setItems(due);
      } catch {
        if (token.current === generation && refreshing.current === request) setItems([]);
      } finally {
        if (refreshing.current === request) refreshing.current = null;
      }
    }
    void refresh();
    const timer = window.setInterval(() => void refresh(), REMINDER_REFRESH_MS);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      token.current += 1;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [enabled]);

  async function dismiss(item: LocalRoutineSummary) {
    const id = item.schedule_id;
    const key = occurrenceKey(item);
    if (!enabled || document.hidden || dismissId !== key || mutation.current ||
      !items.some(current => occurrenceKey(current) === key)) return;
    const generation = token.current;
    const request = Symbol();
    mutation.current = request;
    // Invalidate a read begun before the change, so it cannot re-add a row.
    refreshing.current = null;
    setPendingId(id);
    setNotice('');
    try {
      if (item.can_mark_seen) await api.markLocalReminderSeen(id, item.due_at);
      else await api.cancelLocalReminder(id);
      if (token.current !== generation || mutation.current !== request) return;
      setItems(current => current.filter(item => item.schedule_id !== id));
      setDismissId(null);
    } catch {
      if (token.current === generation && mutation.current === request) {
        setNotice('Dismissal could not be confirmed. Read the schedule before trying again.');
      }
    } finally {
      if (mutation.current === request) {
        mutation.current = null;
        if (token.current === generation) setPendingId(null);
      }
    }
  }

  if (!enabled || !items.length) return null;
  return <section className="notice" aria-label="Due local reminders">
    <strong>Due reminders</strong>
    <ul className="list">
      {items.map(item => <li key={item.schedule_id}>
        <span dir="auto">{item.title}</span>
        {dismissId === occurrenceKey(item) ? <div className="btn-row">
          <button type="button" className="btn small" disabled={pendingId !== null}
            onClick={() => void dismiss(item)}>{item.can_mark_seen ? 'Confirm seen' : 'Confirm dismiss'}</button>
          <button type="button" className="btn small" disabled={pendingId !== null}
            onClick={() => setDismissId(null)}>Keep reminder</button>
        </div> : <button type="button" className="btn small" disabled={pendingId !== null}
          onClick={() => setDismissId(occurrenceKey(item))}>{item.can_mark_seen ? 'Mark this occurrence seen…' : 'Dismiss…'}</button>}
      </li>)}
    </ul>
    {notice && <p role="status">{notice}</p>}
  </section>;
}
