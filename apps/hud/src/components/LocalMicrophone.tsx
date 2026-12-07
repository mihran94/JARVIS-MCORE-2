import { useEffect, useState } from 'react';

import { api } from '../api';

/** An explicit capture/mute hardware check. Never a provider session or recording. */
export function LocalMicrophone({ enabled }: { enabled: boolean }) {
  const [devices, setDevices] = useState<{device_id: string; name: string}[]>([]);
  const [selected, setSelected] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('Microphone closed. Live conversation is off.');

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    void api.audioDevices().then(report => {
      if (!active) return;
      setDevices(report.devices);
      setSelected(report.preferred_input ?? report.devices[0]?.device_id ?? '');
    }).catch(() => { if (active) setMessage('Local microphone check unavailable.'); });
    return () => { active = false; };
  }, [enabled]);

  const check = async () => {
    if (!enabled || busy || !selected) return;
    setBusy(true);
    setMessage('Brief local capture and mute check in progress…');
    try {
      const report = await api.checkMicrophone(selected);
      setMessage(report.passed && report.ended_closed
        ? 'PASS: mute closed capture; unmute opened a fresh stream. Microphone now closed.'
        : 'Microphone check could not verify closure.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Microphone check failed.');
    } finally { setBusy(false); }
  };

  return (
    <section className="local-microphone" aria-label="Local microphone check">
      <label className="mic-input">
        <strong>Microphone</strong>
        <select aria-label="Microphone device" disabled={!enabled || busy} value={selected}
          onChange={event => setSelected(event.target.value)}>
          {!devices.length && <option value="">No microphone configured</option>}
          {devices.map(device => <option key={device.device_id} value={device.device_id}>{device.name}</option>)}
        </select>
      </label>
      <button className="btn" type="button" disabled={!enabled || busy || !selected} onClick={() => void check()}>
        {busy ? 'Checking microphone…' : 'Test mic and mute locally'}
      </button>
      <p role="status">{message}</p>
      <small>Two brief audio frames, discarded on this PC. No saving, upload or paid call.</small>
    </section>
  );
}
