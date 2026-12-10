import { useEffect, useRef, useState } from 'react';
import { api } from '../api';

const MAX_WAV_BYTES = 16_000 * 2 * 15 + 4096;
const LANGUAGES = [
  ['auto', 'Detect automatically'], ['ta', 'Tamil'], ['en', 'English'], ['fr', 'French'],
] as const;
type Language = typeof LANGUAGES[number][0];

function encodeBytes(bytes: Uint8Array) {
  let binary = '';
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  return window.btoa(binary);
}

export function LocalSpeechPanel({ enabled, onStage }: {
  enabled: boolean;
  onStage?: (text: string) => string | null;
}) {
  const operation = useRef(0);
  const pendingRequest = useRef(false);
  const [capability, setCapability] = useState<Awaited<ReturnType<typeof api.localSpeechStatus>> | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState<Language>('auto');
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState('');
  const [result, setResult] = useState<{ text: string; language: string } | null>(null);

  useEffect(() => {
    operation.current += 1;
    pendingRequest.current = false;
    setCapability(null);
    setFile(null);
    setResult(null);
    setNotice('');
    setPending(false);
    return () => { operation.current += 1; };
  }, [enabled]);

  async function check() {
    if (!enabled || pendingRequest.current) return;
    const generation = ++operation.current;
    pendingRequest.current = true;
    setPending(true);
    setNotice('');
    try {
      const current = await api.localSpeechStatus();
      if (operation.current === generation) setCapability(current);
    } catch {
      if (operation.current === generation) {
        setCapability(null);
        setNotice('Could not inspect local transcription configuration.');
      }
    } finally {
      if (operation.current === generation) {
        pendingRequest.current = false;
        setPending(false);
      }
    }
  }

  async function transcribe() {
    if (!enabled || pendingRequest.current || !capability?.configured || !file) return;
    if (!file.name.toLowerCase().endsWith('.wav') || file.size > MAX_WAV_BYTES) {
      setNotice('Choose a short PCM WAV within the size limit.');
      return;
    }
    const generation = ++operation.current;
    pendingRequest.current = true;
    setPending(true);
    setResult(null);
    setNotice('');
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (operation.current !== generation) return;
      const transcript = await api.transcribeLocalWav(encodeBytes(bytes), language);
      if (operation.current === generation) setResult(transcript);
    } catch (error) {
      if (operation.current === generation) setNotice(error instanceof Error ? error.message : 'Local transcription failed.');
    } finally {
      if (operation.current === generation) {
        pendingRequest.current = false;
        setPending(false);
      }
    }
  }

  return <section className="provider-row audio-test-row" aria-label="Local WAV transcription">
    <strong>Local WAV transcription</strong>
    <p className="muted">Uses an already installed local model. Select a 16 kHz, mono, 16-bit PCM WAV, up to 15 seconds. No microphone or cloud provider is used.</p>
    <button className="btn small" type="button" disabled={!enabled || pending} onClick={() => void check()}>Check local speech setup</button>
    {enabled && capability && <p role="status">{capability.reason}</p>}
    {enabled && capability?.configured && <>
      <label>WAV source <input type="file" accept=".wav,audio/wav" disabled={pending}
        onChange={event => {
          setResult(null);
          setNotice('');
          setFile(event.target.files?.[0] ?? null);
        }} /></label>
      <label>Speech language <select value={language} disabled={pending} onChange={event => {
        const selected = LANGUAGES.find(option => option[0] === event.target.value)?.[0];
        if (selected) setLanguage(selected);
      }}>
        {LANGUAGES.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </select></label>
      <button className="btn small" type="button" disabled={pending || !file}
        onClick={() => void transcribe()}>{pending ? 'Working…' : 'Transcribe WAV on this PC'}</button>
    </>}
    {enabled && notice && <p role="status">{notice}</p>}
    {enabled && result && <div>
      <p>Local transcript · {result.language}</p>
      <textarea aria-label="Local transcript" dir="auto" readOnly value={result.text} />
      {onStage && <button className="btn small" type="button" disabled={pending}
        onClick={() => setNotice(onStage(result.text) ?? '')}>Review in main chat</button>}
      {onStage && <small>Inserts a draft only. Review the text and destination before sending.</small>}
    </div>}
  </section>;
}
