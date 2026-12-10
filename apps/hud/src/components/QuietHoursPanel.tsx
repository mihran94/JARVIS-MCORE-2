import { useEffect, useRef, useState } from 'react';
import { api, type LocalQuietHours } from '../api';


export function QuietHoursPanel({ enabled }: { enabled: boolean }) {
  const operation = useRef(0);
  const inFlight = useRef(false);
  const [prefs, setPrefs] = useState<LocalQuietHours | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    const current = ++operation.current;
    inFlight.current = false;
    setPrefs(null);
    setBusy(false);
    setMessage('');
    if (enabled) {
      void api.localQuietHours().then(saved => {
        if (operation.current === current && !inFlight.current) setPrefs(saved);
      }).catch(() => {
        if (operation.current === current) setMessage('Could not read the quiet-hours settings.');
      });
    }
    return () => { operation.current += 1; };
  }, [enabled]);

  async function save() {
    if (!enabled || inFlight.current || !prefs) return;
    if (prefs.start === prefs.end) {
      setMessage('Choose different start and end times.');
      return;
    }
    const current = ++operation.current;
    inFlight.current = true;
    setBusy(true);
    setMessage('');
    try {
      const updated = await api.setLocalQuietHours(prefs.enabled, prefs.start, prefs.end);
      if (operation.current !== current) return;
      setPrefs(updated);
      setMessage(updated.enabled ? 'Quiet hours saved.' : 'Quiet hours turned off.');
    } catch (error) {
      if (operation.current === current) {
        setMessage(error instanceof Error ? error.message : 'Quiet hours could not be saved.');
      }
    } finally {
      if (operation.current === current) {
        inFlight.current = false;
        setBusy(false);
      }
    }
  }

  return <section aria-label="Quiet hours">
    <h3>Quiet hours</h3>
    <p className="muted">Skip proactive notifications that are set to respect quiet hours. Your exact-time reminders stay visible.</p>
    {enabled && prefs && <form onSubmit={event => {
      event.preventDefault();
      void save();
    }}>
      <label>
        <input type="checkbox" checked={prefs.enabled} disabled={busy}
          onChange={event => setPrefs({ ...prefs, enabled: event.target.checked })} />
        Enable quiet hours
      </label>
      <label>From <input type="time" value={prefs.start} required disabled={busy}
        onChange={event => setPrefs({ ...prefs, start: event.target.value })} /></label>
      <label>Until <input type="time" value={prefs.end} required disabled={busy}
        onChange={event => setPrefs({ ...prefs, end: event.target.value })} /></label>
      <button className="btn small" type="submit" disabled={busy}>Save quiet hours</button>
    </form>}
    {enabled && message && <p role="status">{message}</p>}
  </section>;
}
