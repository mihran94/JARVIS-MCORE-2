import { NIGHT_POLICY_KEY, validNightTime, type NightPolicy } from '../design/local-reminders';

export function LocalNightSettings({ value, onChange, onError }: {
  value: NightPolicy;
  onChange: (value: NightPolicy) => void;
  onError: () => void;
}) {
  const save = (next: NightPolicy) => {
    try {
      localStorage.setItem(NIGHT_POLICY_KEY, JSON.stringify(next));
      onChange(next);
    } catch { onError(); }
  };
  return <section className="provider-row" aria-labelledby="night-reminder-title">
    <h3 id="night-reminder-title">Evening reminder</h3>
    <p className="muted">Once per night, while JARVIS is open and idle, using this PC's clock. No provider or microphone is used.</p>
    <label><input type="checkbox" checked={value.enabled}
      onChange={event => save({ ...value, enabled: event.target.checked })} /> Enable evening reminder</label>
    <div className="btn-row">
      <label>Local time <input type="time" value={value.time} onChange={event => {
        if (validNightTime(event.target.value)) save({ ...value, time: event.target.value });
      }} /></label>
      <label>Reminder language <select value={value.language} onChange={event =>
        save({ ...value, language: event.target.value === 'en' ? 'en' : 'ta' })}>
        <option value="ta">Tamil</option>
        <option value="en">English</option>
      </select></label>
    </div>
    <label><input type="checkbox" checked={value.startupBrief}
      onChange={event => save({ ...value, startupBrief: event.target.checked })} /> Show cached news when JARVIS starts</label>
    <label><input type="checkbox" checked={value.speak} disabled={!value.enabled && !value.startupBrief}
      onChange={event => save({ ...value, speak: event.target.checked })} /> Speak with an installed local voice</label>
    <p className="muted">When no matching local voice is available, the reminder is text only.</p>
  </section>;
}
