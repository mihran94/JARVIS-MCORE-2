import { useEffect, useRef, useState } from 'react';
import { api } from '../api';

// Conversation routing is unchanged; the Settings tests use Windows defaults only.
const DEVICE_KEY = 'jarvis.voice.input-device';
type DeviceReport = Awaited<ReturnType<typeof api.audioDevices>>;
export function preferredMicrophone(report: DeviceReport) {
  let saved: string | null = null;
  try { saved = localStorage.getItem(DEVICE_KEY); } catch { /* Storage is optional. */ }
  return report.devices.find(item => item.device_id === saved)
    ?? report.devices.find(item => item.device_id === report.preferred_input) ?? report.devices[0] ?? null;
}

type TestKind = 'mic' | 'speaker';
type AudioTest = { close: () => void };
export function VoiceSettings({ enabled }: { enabled: boolean }) {
  const [names, setNames] = useState({mic: '', speaker: ''});
  const [active, setActive] = useState<TestKind | null>(null);
  const [status, setStatus] = useState('');
  const [level, setLevel] = useState(0);
  const current = useRef<AudioTest | null>(null);
  const stop = () => { const test = current.current; current.current = null; test?.close(); };
  useEffect(() => {
    if (!enabled) { stop(); setActive(null); setLevel(0); return; }
    const media = navigator.mediaDevices;
    let live = true;
    const refresh = () => {
      void media?.enumerateDevices?.().then(devices => {
        if (!live) return;
        const name = (kind: MediaDeviceKind) => devices.find(d => d.deviceId === 'default' && d.kind === kind)?.label ?? '';
        setNames({mic: name('audioinput'), speaker: name('audiooutput')});
      }).catch(() => undefined);
    };
    refresh();
    media?.addEventListener?.('devicechange', refresh);
    return () => { live = false; media?.removeEventListener?.('devicechange', refresh); stop(); };
  }, [enabled]);

  const start = async (kind: TestKind) => {
    if (!enabled || current.current) return;
    let stream: MediaStream | undefined;
    let context: AudioContext | undefined;
    let tick: number | undefined;
    let timeout: number | undefined;
    const test = { close: () => {
      window.clearInterval(tick); window.clearTimeout(timeout);
      stream?.getTracks().forEach(track => track.stop());
      if (context && context.state !== 'closed') void context.close().catch(() => undefined);
    }};
    current.current = test;
    const finish = (message: string) => {
      if (current.current !== test) return;
      stop(); setActive(null); setLevel(0); setStatus(message);
    };
    setActive(kind);
    setStatus(kind === 'mic' ? 'Waiting for the default microphone…' : 'Playing a short tone…');
    try {
      if (kind === 'mic' && !navigator.mediaDevices?.getUserMedia) throw new Error('Microphone access unavailable.');
      if (typeof AudioContext !== 'function') throw new Error('Local audio unavailable.');
      context = new AudioContext();
      const ready = context.resume().then(() => true, () => false);
      timeout = window.setTimeout(() => finish('Test timed out. No audio is being kept.'), 8000);
      if (kind === 'mic') {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
        if (current.current !== test) { test.close(); return; }
        if (!await ready || current.current !== test) { finish('Microphone test unavailable.'); return; }
        const name = stream.getAudioTracks()[0]?.label;
        if (name) setNames(previous => ({...previous, mic: name}));
        const analyser = context.createAnalyser();
        context.createMediaStreamSource(stream).connect(analyser);
        const waveform = new Float32Array(analyser.fftSize);
        let peak = 0;
        setStatus('Speak now. Only the sound level is shown.');
        tick = window.setInterval(() => {
          analyser.getFloatTimeDomainData(waveform);
          const rms = Math.sqrt(waveform.reduce((sum, sample) => sum + sample * sample, 0) / waveform.length);
          peak = Math.max(peak, rms);
          setLevel(Math.min(100, Math.round(rms * 300)));
        }, 75);
        window.clearTimeout(timeout);
        timeout = window.setTimeout(() => finish(peak >= .006 ? 'Mic signal detected. Microphone closed.' : 'No clear mic signal. Microphone closed.'), 3000);
      } else {
        if (!await ready || current.current !== test) { finish('Speaker test unavailable.'); return; }
        const tone = context.createOscillator(), gain = context.createGain();
        tone.frequency.value = 440; gain.gain.value = 0.075;
        tone.connect(gain); gain.connect(context.destination);
        tone.onended = () => finish('Test tone played. Did you hear it?');
        tone.start(); tone.stop(context.currentTime + 0.45);
      }
    } catch {
      finish(kind === 'mic' ? 'Microphone test unavailable. Check Windows microphone access.' : 'Speaker test unavailable. Check Windows sound output.');
    }
  };

  return <section aria-labelledby="voice-settings-title" className="voice-settings">
    <h3 id="voice-settings-title">Voice &amp; devices</h3>
    <div className="provider-row audio-test-row">
      <div><strong>Microphone (Input)</strong><div className="muted">{names.mic || 'Windows default input'}</div></div>
      <button className="btn small" type="button" aria-label="Test microphone" disabled={!enabled || active !== null} onClick={() => void start('mic')}>Test</button>
    </div>
    {active === 'mic' && <><meter aria-label="Microphone level" min={0} max={100} value={level} /><button className="btn small" type="button" onClick={() => { stop(); setActive(null); setLevel(0); setStatus('Microphone test stopped.'); }}>Stop test</button></>}
    <div className="provider-row audio-test-row">
      <div><strong>Speaker (Output)</strong><div className="muted">{names.speaker || 'Windows default output'}</div></div>
      <button className="btn small" type="button" aria-label="Test speaker" disabled={!enabled || active !== null} onClick={() => void start('speaker')}>Test</button>
    </div>
    <p role="status">{status || 'Tests run on this PC. No audio is recorded or sent.'}</p>
  </section>;
}
