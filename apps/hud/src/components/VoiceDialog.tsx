import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import type { CoreState } from '../types';
import { preferredMicrophone } from './VoiceSettings';

interface VoiceDialogProps {
  enabled: boolean;
  geminiReady?: boolean;
  stopped: boolean;
  stopPending: boolean;
  onClose: () => void;
  onStop: () => void;
  onSettings?: () => void;
  onPhase?: (phase: CoreState | null) => void;
  onReply?: (prompt: string, reply: string) => void;
}

export function VoiceDialog({ enabled, geminiReady = false, stopped, stopPending, onClose, onStop, onSettings, onReply, onPhase }: VoiceDialogProps) {
  const player = useRef<HTMLAudioElement>(null);
  const sequence = useRef(0);
  const active = useRef(false);
  const turnId = useRef('');
  const poll = useRef<number | undefined>(undefined);
  const cancelling = useRef(false);
  const mounted = useRef(true);
  const [devices, setDevices] = useState<{device_id: string; name: string}[]>([]);
  const [device, setDevice] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('Microphone closed. Start a four-second voice turn when ready.');
  const [audio, setAudio] = useState('');
  const [closureUnknown, setClosureUnknown] = useState(false);
  const [repliesMuted, setRepliesMuted] = useState(false);
  const repliesMutedRef = useRef(false);
  const [autoPlayReply, setAutoPlayReply] = useState(false);
  const [phase, setPhase] = useState('Microphone closed');

  const mute = () => {
    sequence.current++;
    window.clearInterval(poll.current);
    if (player.current) {
      player.current.pause();
      player.current.removeAttribute('src');
      player.current.load();
    }
    setAudio('');
    onPhase?.(null);
    if (cancelling.current) return;
    if (active.current) {
      cancelling.current = true;
      setBusy(true);
      setPhase('Closing microphone');
      setMessage('Stopping microphone and discarding output...');
      void api.cancelGemini(turnId.current).then(() => {
        active.current = false;
        if (mounted.current) { setClosureUnknown(false); setPhase('Muted'); setMessage('Muted. Capture closed and output discarded.'); }
      }).catch(() => {
        if (mounted.current) { setClosureUnknown(true); setPhase('Closure unconfirmed'); setMessage('Stop could not be confirmed. Retry mute or use Emergency stop; check the backend connection.'); }
      }).finally(() => { cancelling.current = false; if (mounted.current) setBusy(false); });
    } else {
      setBusy(false); setPhase('Muted'); setMessage('Microphone closed. Start a new turn when ready.');
    }
  };

  useEffect(() => {
    if (!enabled) mute();
  }, [enabled]);

  useEffect(() => { mounted.current = true; return () => {
    mounted.current = false;
    sequence.current++;
    window.clearInterval(poll.current);
    player.current?.pause();
    if (active.current && !cancelling.current) {
      void api.cancelGemini(turnId.current).catch(() => undefined);
    }
  }; }, []);

  useEffect(() => {
    if (!geminiReady || !enabled) return;
    let live = true;
    void api.audioDevices().then((report) => {
      if (!live) return;
      setDevices(report.devices);
      setDevice(preferredMicrophone(report)?.device_id ?? '');
    }).catch(() => { if (live) setMessage('Microphone enumeration unavailable.'); });
    return () => { live = false; };
  }, [geminiReady, enabled]);

  const talk = async () => {
    if (!enabled || !geminiReady || busy || active.current || cancelling.current || closureUnknown || !device) return;
    const id = ++sequence.current;
    active.current = true;
    turnId.current = crypto.randomUUID();
    setBusy(true);
    setPhase('Requesting microphone');
    setAudio('');
    setMessage('Voice turn requested. Waiting for microphone capture.');
    poll.current = window.setInterval(() => {
      void api.geminiStatus().then((report) => {
        if (sequence.current !== id || report.turn_id !== turnId.current) return;
        onPhase?.(report.phase === 'idle' ? null : report.phase ?? null);
        if (report.phase === 'listening') { setPhase('Listening'); setMessage('Listening for four seconds.'); }
        else if (report.phase === 'thinking') { setPhase('Thinking'); setMessage('Microphone closed. Waiting for Gemini.'); }
      }).catch(() => undefined);
    }, 250);
    try {
      const answer = await api.geminiTurn('', device, turnId.current);
      if (sequence.current !== id) return;
      setPhase('Reply ready');
      setAutoPlayReply(!repliesMutedRef.current);
      setMessage(answer.text);
      setAudio(`data:${answer.mime_type};base64,${answer.audio}`);
      onReply?.(answer.input_text || 'Voice message', answer.text);
    } catch (error) {
      if (sequence.current === id) { setPhase('Attention required'); setMessage(error instanceof Error ? error.message : 'Voice turn failed.'); }
    } finally {
      if (sequence.current === id) {
        window.clearInterval(poll.current); onPhase?.(null); setBusy(false); active.current = false;
      }
    }
  };

  return (
    <section className="voice-controls" aria-labelledby="voice-title" data-voice-phase={phase}>
      <header className="voice-header">
        <div><span className="voice-eyebrow">JARVIS / NATURAL CONVERSATION</span><h2 id="voice-title">Voice controls</h2></div>
        <button type="button" className="btn" onClick={() => { mute(); onClose(); }}>Close</button>
      </header>
      <div className="voice-overview">
        <div className="voice-signal" aria-hidden="true"><i /><i /><i /><i /><i /></div>
        <div><strong>{phase}</strong><p className="muted">Tamil · Tanglish · English · Replies match your language</p></div>
      </div>
      {geminiReady && <section aria-label="Gemini Live conversation">
        <h3>Gemini Live · Free tier</h3>
        <p className="voice-device">{devices.find(item => item.device_id === device)?.name ?? 'Microphone unavailable'}</p>
        <div className="btn-row">
          <button type="button" className="btn primary" disabled={!enabled || busy || closureUnknown || !device} onClick={() => void talk()}>Talk for 4 seconds</button>
          <button type="button" className="btn" onClick={() => { mute(); }}>Mute / interrupt</button>
          <button type="button" className="btn" aria-pressed={repliesMuted} onClick={() => {
            repliesMutedRef.current = !repliesMuted;
            setRepliesMuted(!repliesMuted); setAutoPlayReply(false); player.current?.pause(); onPhase?.(null);
            setPhase(current => current === 'Speaking' ? 'Reply ready' : current);
          }}>{repliesMuted ? 'Replies muted' : 'Replies on'}</button>
        </div>
        <p role="status">{message}</p>
        {audio && <audio ref={player} src={audio} autoPlay={autoPlayReply} muted={repliesMuted} controls
          onPlaying={() => { if (!repliesMuted) { setPhase('Speaking'); onPhase?.('speaking'); } }}
          onPause={() => { onPhase?.(null); setPhase(current => current === 'Speaking' ? 'Reply ready' : current); }}
          onEnded={() => { setPhase('Microphone closed'); onPhase?.(null); }}
          onError={() => { setPhase('Playback unavailable'); onPhase?.(null); }} aria-label="Gemini voice reply" />}
      </section>}
      <div className="voice-footer"><small>Mic opens only on Talk. No automatic wake-word listening or restart.</small>
        {onSettings && <button type="button" className="btn" onClick={() => { mute(); onSettings(); }}>Voice settings</button>}
      </div>
      <div className="btn-row">
        {stopped ? <span className="pill" data-state="danger">Execution stopped</span> : (
          <button type="button" className="btn danger" onClick={() => { mute(); onStop(); }} disabled={stopPending}>
            {stopPending ? 'Stopping...' : 'Emergency stop'}
          </button>
        )}
      </div>
    </section>
  );
}
