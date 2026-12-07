import { useEffect, useState } from 'react';
import { api } from '../api';
import { LocalMicrophone } from './LocalMicrophone';

const DEVICE_KEY = 'jarvis.voice.input-device';
type DeviceReport = Awaited<ReturnType<typeof api.audioDevices>>;
export function preferredMicrophone(report: DeviceReport) {
  let saved: string | null = null;
  try { saved = localStorage.getItem(DEVICE_KEY); } catch { /* Storage is optional. */ }
  return report.devices.find(item => item.device_id === saved)
    ?? report.devices.find(item => item.device_id === report.preferred_input) ?? report.devices[0] ?? null;
}

export function VoiceSettings({ enabled }: { enabled: boolean }) {
  const [devices, setDevices] = useState<DeviceReport['devices']>([]);
  const [selected, setSelected] = useState('');
  const [message, setMessage] = useState('Device selection does not open the microphone.');
  useEffect(() => {
    if (!enabled) return;
    let live = true;
    void api.audioDevices().then(report => {
      if (live) { setDevices(report.devices); setSelected(preferredMicrophone(report)?.device_id ?? ''); }
    }).catch(() => { if (live) setMessage('Microphone enumeration unavailable.'); });
    return () => { live = false; };
  }, [enabled]);
  return <section aria-labelledby="voice-settings-title" className="voice-settings">
    <h3 id="voice-settings-title">Voice &amp; devices</h3>
    <p>Gemini Live conversation · Automatic Tamil, Tanglish and English replies.</p>
    <label className="mic-input">Conversation microphone<select aria-label="Conversation microphone" disabled={!enabled}
      value={selected} onChange={event => {
        const value = event.target.value; setSelected(value);
        try { localStorage.setItem(DEVICE_KEY, value); setMessage('Microphone preference saved on this PC.'); }
        catch { setMessage('Preference could not be saved. System default will be used.'); }
      }}>
      {!devices.length && <option value="">No microphone available</option>}
      {devices.map(device => <option key={device.device_id} value={device.device_id}>{device.name}</option>)}
    </select></label>
    <p role="status">{message}</p>
    <dl className="metrics compact"><div><dt>Capture</dt><dd>Explicit four-second turns</dd></div>
      <div><dt>Wake word / continuous duplex</dt><dd>Not connected to this HUD</dd></div>
      <div><dt>Mute</dt><dd>Closes capture and discards pending output</dd></div></dl>
    <h3>Local hardware diagnostic</h3><LocalMicrophone enabled={enabled} />
  </section>;
}
