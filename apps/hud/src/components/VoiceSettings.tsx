import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { LocalSpeechPanel } from './LocalSpeechPanel';
import { LocalWakePanel } from './LocalWakePanel';

// Keep the local Gemini check and the actual voice turn on the same input selection rule.
const DEVICE_KEY = 'jarvis.voice.input-device';
type DeviceReport = Awaited<ReturnType<typeof api.audioDevices>>;
export function savedMicrophoneId(): string {
  try { return localStorage.getItem(DEVICE_KEY) ?? ''; } catch { return ''; }
}

export function preferredMicrophone(report: DeviceReport, saved = savedMicrophoneId()) {
  // A missing explicitly chosen headset is not permission to use another mic.
  if (saved) return report.devices.find(item => item.device_id === saved) ?? null;
  return report.devices.find(item => item.device_id === report.preferred_input) ?? report.devices[0] ?? null;
}

type TestKind = 'mic' | 'speaker' | 'gemini';
type GeminiInput =
  | { kind: 'loading' | 'unavailable' | 'missing' }
  | { kind: 'ready'; device: NonNullable<ReturnType<typeof preferredMicrophone>> };
type AudioTest = { close: () => void };
export function VoiceSettings({ enabled, onStageLocalTranscript }: {
  enabled: boolean;
  onStageLocalTranscript?: (text: string) => string | null;
}) {
  const [names, setNames] = useState({mic: '', speaker: ''});
  const [active, setActive] = useState<TestKind | null>(null);
  const [status, setStatus] = useState('');
  const [level, setLevel] = useState(0);
  const [gemini, setGemini] = useState<GeminiInput>({kind: 'loading'});
  const [deviceReport, setDeviceReport] = useState<DeviceReport | null>(null);
  const [chosenInput, setChosenInput] = useState(savedMicrophoneId);
  const [localAudio, setLocalAudio] = useState<Awaited<ReturnType<typeof api.localAudioPreference>> | null>(null);
  const [savingAudio, setSavingAudio] = useState(false);
  const [wakeBusy, setWakeBusy] = useState(false);

  useEffect(() => {
    if (!enabled) return;
    let live = true;
    void api.localAudioPreference().then(value => {
      if (live) setLocalAudio(value);
    }).catch(() => { if (live) setLocalAudio(null); });
    return () => { live = false; };
  }, [enabled]);

  const saveAudioPreference = async (enable: boolean) => {
    if (!enabled || savingAudio || !localAudio || current.current) return;
    setSavingAudio(true);
    try {
      const result = await api.setLocalAudioPreference(enable);
      setLocalAudio(result);
      setStatus(result.restart_required ? 'Saved for the next launch. No microphone was opened.' : 'Saved. No microphone was opened.');
    } catch (reason) {
      setStatus(reason instanceof Error ? reason.message : 'Local audio choice could not be saved.');
    } finally { setSavingAudio(false); }
  };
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

  useEffect(() => {
    if (!enabled) { setDeviceReport(null); setGemini({kind: 'loading'}); return; }
    let live = true;
    let version = 0;
    const refresh = () => {
      const expected = ++version;
      setGemini({kind: 'loading'});
      void api.audioDevices().then(report => {
        if (!live || expected !== version) return;
        setDeviceReport(report);
        const device = preferredMicrophone(report);
        setGemini(device ? {kind: 'ready', device} : {kind: 'missing'});
      }).catch(() => {
        if (live && expected === version) { setDeviceReport(null); setGemini({kind: 'unavailable'}); }
      });
    };
    refresh();
    const media = navigator.mediaDevices;
    media?.addEventListener?.('devicechange', refresh);
    return () => { live = false; media?.removeEventListener?.('devicechange', refresh); };
  }, [enabled]);

  const selectInput = (id: string) => {
    if (!enabled || current.current || !deviceReport ||
        (id && !deviceReport.devices.some(device => device.device_id === id))) return;
    try {
      if (id) localStorage.setItem(DEVICE_KEY, id);
      else localStorage.removeItem(DEVICE_KEY);
    } catch {
      setStatus('Microphone choice was not saved. Current input is unchanged.');
      return;
    }
    setChosenInput(id);
    const device = preferredMicrophone(deviceReport, id);
    setGemini(device ? {kind: 'ready', device} : {kind: 'missing'});
    setStatus('Input choice saved. Capture starts only when you click Mic or Test.');
  };

  const checkGeminiInput = async () => {
    if (!enabled || gemini.kind !== 'ready' || current.current) return;
    const device = gemini.device;
    // The local check closes capture on the backend, including on failure.
    const test = { close: () => undefined };
    current.current = test;
    setActive('gemini');
    setStatus(`Testing ${device.name} on this PC only…`);
    try {
      const result = await api.checkMicrophone(device.device_id);
      if (current.current !== test) return;
      setStatus(result.device_id === device.device_id && result.passed && result.ended_closed && result.provider_calls === 0
        ? `${device.name}: local capture and mute passed. Microphone closed. Live Gemini was not tested.`
        : 'Gemini input check did not verify capture and closure. Live Gemini was not tested.');
    } catch (reason) {
      if (current.current === test) setStatus(reason instanceof Error ? reason.message : 'Gemini input check failed.');
    } finally {
      if (current.current === test) {
        stop();
        setActive(null);
      }
    }
  };

  const start = async (kind: Exclude<TestKind, 'gemini'>) => {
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
        timeout = window.setTimeout(() => finish(peak >= .006 ? 'Windows default mic signal detected. Microphone closed.' : 'No clear mic signal. Microphone closed.'), 3000);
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
    {localAudio && <div className="provider-row audio-test-row">
      <div>
        <strong>JARVIS microphone setup</strong>
        <div className="muted">{localAudio.restart_required
          ? 'Restart JARVIS to apply the saved choice.'
          : localAudio.active_this_launch ? 'Available after you click Mic or Test.' : 'Off. No microphone will open automatically.'}</div>
        {localAudio.restart_required && localAudio.active_this_launch &&
          <div className="muted">To stop audio in this launch, use F4 or close JARVIS.</div>}
      </div>
      <button className="btn small" type="button" disabled={!enabled || wakeBusy || savingAudio || active !== null}
        onClick={() => void saveAudioPreference(!localAudio.enabled)}>
        {localAudio.enabled ? 'Disable on next launch' : 'Enable on next launch'}
      </button>
    </div>}
    <div className="provider-row audio-test-row">
      <div><strong>Windows default microphone</strong><div className="muted">{names.mic || 'Windows default input'}</div></div>
      <button className="btn small" type="button" aria-label="Test Windows default microphone" disabled={!enabled || wakeBusy || active !== null} onClick={() => void start('mic')}>Test</button>
    </div>
    {active === 'mic' && <><meter aria-label="Microphone level" min={0} max={100} value={level} /><button className="btn small" type="button" onClick={() => { stop(); setActive(null); setLevel(0); setStatus('Microphone test stopped.'); }}>Stop test</button></>}
    <div className="provider-row audio-test-row">
      <div><strong>Speaker (Output)</strong><div className="muted">{names.speaker || 'Windows default output'}</div></div>
      <button className="btn small" type="button" aria-label="Test speaker" disabled={!enabled || wakeBusy || active !== null} onClick={() => void start('speaker')}>Test</button>
    </div>
    <div className="provider-row audio-test-row">
      <div>
        <strong>Gemini input (local check)</strong>
        <div className="muted">{!enabled ? 'Unavailable while voice controls are paused.' :
          gemini.kind === 'ready' ? gemini.device.name :
          gemini.kind === 'missing' ? (chosenInput ? 'Selected microphone unavailable. Reconnect it or choose another.'
            : 'No JARVIS microphone available. The Windows test does not check this input.') :
          gemini.kind === 'unavailable' ? 'Could not list JARVIS microphones.' : 'Finding JARVIS microphones…'}</div>
      </div>
      {enabled && deviceReport && (deviceReport.devices.length > 0 || chosenInput) && (
        <label>Gemini microphone
          <select aria-label="Gemini microphone" value={chosenInput}
            disabled={wakeBusy || active !== null || gemini.kind === 'loading'}
            onChange={(event) => selectInput(event.target.value)}>
            <option value="">Automatic input</option>
            {chosenInput && !deviceReport.devices.some(item => item.device_id === chosenInput) &&
              <option value={chosenInput} disabled>Selected microphone unavailable</option>}
            {deviceReport.devices.map(item => <option key={item.device_id} value={item.device_id}>{item.name}</option>)}
          </select>
        </label>
      )}
      <button className="btn small" type="button" aria-label="Test Gemini input locally"
        disabled={!enabled || wakeBusy || gemini.kind !== 'ready' || active !== null}
        onClick={() => void checkGeminiInput()}>Test</button>
    </div>
    <p role="status">{status || 'Tests run on this PC. No audio is recorded or sent.'}</p>
    <LocalWakePanel enabled={enabled && localAudio?.active_this_launch === true && active === null}
      deviceId={gemini.kind === 'ready' ? gemini.device.device_id : null}
      deviceName={gemini.kind === 'ready' ? gemini.device.name : null}
      onBusyChange={setWakeBusy} />
    <LocalSpeechPanel enabled={enabled && active === null && !wakeBusy} onStage={onStageLocalTranscript} />
  </section>;
}
