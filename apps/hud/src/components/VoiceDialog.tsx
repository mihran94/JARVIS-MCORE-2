import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { api, type VoiceTurnStatus } from '../api';
import type { CoreState } from '../types';
import { preferredMicrophone } from './VoiceSettings';
import { VoicePlayback } from './VoicePlayback';

interface VoiceDialogProps {
  enabled: boolean;
  geminiReady?: boolean;
  lastVoiceTurn?: VoiceTurnStatus | null;
  stopped: boolean;
  stopPending: boolean;
  dock?: HTMLElement | null;
  settingsDock?: HTMLElement | null;
  interruptRequest?: number;
  /**
   * The owner's mute. While it is on, the assistant says nothing and any live
   * capture is closed, so the microphone hears nothing.
   */
  muted?: boolean;
  onSessionChange?: (active: boolean) => void;
  pushToTalk?: boolean;
  onRepliesMutedChange?: (muted: boolean) => void;
  onSettings?: () => void;
  onPhase?: (phase: CoreState | null) => void;
  onCommand?: (transcript: string, allowSpokenReply: boolean) => boolean;
  onReply?: (prompt: string, reply: string, replyDelayMs?: number) => void;
}

export function VoiceDialog({ enabled, geminiReady = false, lastVoiceTurn, stopped, stopPending, dock, settingsDock,
  interruptRequest, muted = false, pushToTalk = false, onSessionChange, onSettings, onReply, onPhase, onCommand, onRepliesMutedChange }: VoiceDialogProps) {
  const player = useRef<HTMLAudioElement>(null);
  const audioContext = useRef<AudioContext | null>(null);
  const playbackRef = useRef<VoicePlayback | null>(null);
  const sequence = useRef(0);
  const active = useRef(false);
  const liveSession = useRef(false);
  const turnId = useRef('');
  const poll = useRef<number | undefined>(undefined);
  const cancelling = useRef(false);
  const mounted = useRef(true);
  const [devices, setDevices] = useState<{device_id: string; name: string}[]>([]);
  const [device, setDevice] = useState('');
  const [checkingInput, setCheckingInput] = useState(true);
  const inputPending = useRef(true);
  const actualInput = useRef('');
  actualInput.current = device;
  const [busy, setBusy] = useState(false);
  const [sessionOpen, setSessionOpen] = useState(false);
  const [message, setMessage] = useState('Select Mic to start. Speak in Tamil, Tanglish or English.');
  const [audio, setAudio] = useState('');
  const [closureUnknown, setClosureUnknown] = useState(false);
  const [repliesMuted, setRepliesMuted] = useState(false);
  const [commandsOnly, setCommandsOnly] = useState(false);
  const [holdEnabled, setHoldEnabled] = useState(false);
  const [holdReplyPending, setHoldReplyPending] = useState(false);
  const holdGesture = useRef<{ id: string; pointer: number | null; released: boolean; timer: number } | null>(null);
  const repliesMutedRef = useRef(false);
  const ownerMute = useRef(muted);
  ownerMute.current = muted;
  const [autoPlayReply, setAutoPlayReply] = useState(false);
  const [phase, setPhase] = useState('Microphone closed');

  const stopSession = (captureClosed = true) => {
    liveSession.current = false;
    setSessionOpen(false);
    if (captureClosed) onSessionChange?.(false);
  };

  const closeSpeaker = () => {
    playbackRef.current?.stop();
    playbackRef.current = null;
    const context = audioContext.current;
    audioContext.current = null;
    if (context && context.state !== 'closed') void context.close().catch(() => undefined);
  };

  function clearHold() {
    const gesture = holdGesture.current;
    holdGesture.current = null;
    if (gesture) window.clearTimeout(gesture.timer);
  }

  const mute = () => {
    clearHold();
    stopSession(!active.current);
    sequence.current++;
    window.clearInterval(poll.current);
    closeSpeaker();
    window.speechSynthesis?.cancel();
    if (player.current) {
      player.current.pause();
      player.current.removeAttribute('src');
      player.current.load();
    }
    setAudio('');
    setHoldReplyPending(false);
    onPhase?.(null);
    if (cancelling.current) return;
    if (active.current) {
      cancelling.current = true;
      setBusy(true);
      setPhase('Closing microphone');
      setMessage('Stopping microphone and discarding output...');
      void api.cancelGemini(turnId.current).then(() => {
        active.current = false;
        if (mounted.current) {
          onSessionChange?.(false);
          setClosureUnknown(false);
          setPhase(ownerMute.current ? 'Muted' : 'Microphone closed');
          setMessage('Capture closed and output discarded. Select Mic to start a fresh turn.');
        }
      }).catch(() => {
        if (mounted.current) { setClosureUnknown(true); setPhase('Closure unconfirmed'); setMessage('Mic closure unconfirmed. Retry Interrupt or use Emergency stop.'); }
      }).finally(() => { cancelling.current = false; if (mounted.current) setBusy(false); });
    } else {
      setBusy(false);
      setPhase(ownerMute.current ? 'Muted' : 'Microphone closed');
      setMessage(ownerMute.current ? 'Muted. Select F4 to unmute.' : 'Select Mic to start again.');
    }
  };

  useEffect(() => {
    if ((!enabled || !geminiReady || stopped || stopPending) &&
        (liveSession.current || active.current || player.current || window.speechSynthesis?.speaking)) mute();
  }, [enabled, geminiReady, stopped, stopPending]);

  useEffect(() => {
    if (interruptRequest) mute();
  }, [interruptRequest]);

  // The owner's mute closes the capture, so the microphone hears nothing while
  // it is on. The same key that muted it unmutes it again.
  useEffect(() => {
    if (muted) {
      mute();
      return;
    }
    if (mounted.current && phase === 'Muted') {
      setPhase('Microphone closed');
      setMessage('Select Mic to start again.');
    }
  }, [muted]);

  useEffect(() => {
    if (!holdEnabled) return;
    const abort = () => { if (holdGesture.current && active.current) mute(); };
    const visibility = () => { if (document.hidden) abort(); };
    window.addEventListener('blur', abort);
    document.addEventListener('visibilitychange', visibility);
    return () => {
      window.removeEventListener('blur', abort);
      document.removeEventListener('visibilitychange', visibility);
    };
  }, [holdEnabled]);

  useEffect(() => { mounted.current = true; return () => {
    mounted.current = false;
    clearHold();
    liveSession.current = false;
    sequence.current++;
    window.clearInterval(poll.current);
    closeSpeaker();
    window.speechSynthesis?.cancel();
    player.current?.pause();
    if (active.current && !cancelling.current) {
      void api.cancelGemini(turnId.current).catch(() => undefined);
    }
  }; }, []);

  useEffect(() => {
    if (!geminiReady || !enabled) {
      setDevice('');
      setDevices([]);
      inputPending.current = true;
      setCheckingInput(true);
      return;
    }
    let live = true;
    let version = 0;
    const refresh = () => {
      const expected = ++version;
      inputPending.current = true;
      setCheckingInput(true);
      void api.audioDevices().then((report) => {
        if (!live || expected !== version) return;
        const next = preferredMicrophone(report)?.device_id ?? '';
        if (next !== actualInput.current && (liveSession.current || active.current)) mute();
        setDevices(report.devices);
        setDevice(next);
        inputPending.current = false;
        setCheckingInput(false);
      }).catch(() => {
        if (!live || expected !== version) return;
        if (liveSession.current || active.current) mute();
        setDevices([]);
        setDevice('');
        inputPending.current = false;
        setCheckingInput(false);
        setMessage('Microphone enumeration unavailable.');
      });
    };
    refresh();
    const media = navigator.mediaDevices;
    media?.addEventListener?.('devicechange', refresh);
    return () => { live = false; media?.removeEventListener?.('devicechange', refresh); };
  }, [geminiReady, enabled]);

  const talk = async (heldId?: string) => {
    if (!mounted.current || !liveSession.current || !enabled || !geminiReady || stopped || stopPending || ownerMute.current ||
        active.current || cancelling.current || closureUnknown || inputPending.current || !device) return;
    const id = ++sequence.current;
    active.current = true;
    const requestId = heldId ?? crypto.randomUUID();
    turnId.current = requestId;
    const context = audioContext.current;
    const playback = !heldId && context && !commandsOnly && !repliesMutedRef.current ? new VoicePlayback(context) : null;
    playbackRef.current = playback;
    let offset = 0;
    let pending: Promise<boolean> | null = null;
    let playNext = false;
    let replyDelayMs: number | undefined;
    setBusy(true);
    setPhase('Requesting microphone');
    setAudio('');
    setMessage('Voice turn requested. Waiting for microphone capture.');
    const readProgress = async () => {
      const readAudio = playback && !playback.stopped && !repliesMutedRef.current;
      const report = await api.geminiStatus(readAudio ? requestId : undefined, offset);
      if (!active.current || sequence.current !== id || ownerMute.current) return false;
      const part = report.reply_audio;
      if (part?.interrupted) playback?.stop();
      if (part?.pcm && playback && !playback.stopped && !repliesMutedRef.current && context?.state === 'running') {
        const firstChunk = !playback.started;
        const speakerDelay = playback.enqueue(part.pcm);
        if (firstChunk && speakerDelay !== undefined && part.speech_ended_at_ms != null) {
          replyDelayMs = Math.max(0, Math.round(Date.now() - part.speech_ended_at_ms + speakerDelay));
        }
        offset = part.next_offset;
        if (playback.started) {
          setPhase('Speaking'); setMessage('JARVIS is speaking.'); onPhase?.('speaking');
          return part.more;
        }
      }
      if (!playback?.started && report.turn_id === requestId) {
        onPhase?.(report.phase === 'idle' ? null : report.phase ?? null);
        if (report.phase === 'listening') { setPhase('Listening'); setMessage('Go ahead, I’m listening.'); }
        else if (report.phase === 'thinking') { setPhase('Thinking'); setMessage('Mic closed. JARVIS is preparing your reply.'); }
      }
      return false;
    };
    if (!heldId) poll.current = window.setInterval(() => {
      if (pending) return;
      pending = readProgress().catch(() => false).finally(() => { pending = null; });
    }, playback ? 100 : 250);
    try {
      const answer = await (heldId ? api.geminiHoldTurn(device, requestId) : api.geminiTurn('', device, requestId, true));
      window.clearInterval(poll.current);
      if (sequence.current !== id || ownerMute.current) return;
      if (heldId) {
        clearHold();
        stopSession(); // The held turn is one-shot even after WAV playback.
      }
      const heard = answer.input_text?.trim();
      const handled = heard ? onCommand?.(heard, !repliesMutedRef.current && !ownerMute.current) : false;
      if (handled || commandsOnly) {
        closeSpeaker();
        stopSession();
        setPhase('Microphone closed');
        if (handled) {
          setMessage('Local command handled.');
        } else {
          const message = 'கட்டளை தெளிவாகப் புரியவில்லை. மீண்டும் சொல்லுங்கள்.';
          setMessage(message);
          if (heard) onReply?.(heard, message);
        }
        return;
      }
      const reply = answer.text?.trim();
      if (!answer.audio) {
        closeSpeaker();
        stopSession();
        setPhase('Attention required');
        setMessage('Gemini did not return playable audio.');
        if (heard || reply) onReply?.(heard || 'Voice message', reply || 'No voice reply received.');
        return;
      }
      if (playback && !playback.stopped) {
        await pending;
        while (sequence.current === id && await readProgress().catch(() => false)) { /* drain remaining buffered PCM */ }
        if (sequence.current !== id) return;
      }
      onReply?.(heard || 'Voice message', reply || 'Audio reply received without a caption.', replyDelayMs);
      if (playback?.started) {
        await playback.drained();
        if (sequence.current === id) {
          playNext = !playback.stopped && !repliesMutedRef.current;
          if (!playNext) stopSession();
        }
        return;
      }
      if (repliesMutedRef.current) stopSession();
      setPhase('Reply ready');
      // A Web Audio context can exist even when no stream samples were playable.
      // In that case the completed WAV is the only playback path.
      setAutoPlayReply(!repliesMutedRef.current);
      if (heldId) setHoldReplyPending(true);
      setMessage('Voice reply ready. Use the player if it does not play automatically.');
      setAudio(`data:${answer.mime_type};base64,${answer.audio}`);
    } catch (error) {
      if (sequence.current === id) {
        if (heldId) clearHold();
        closeSpeaker();
        stopSession();
        setPhase('Attention required');
        setMessage(error instanceof Error ? error.message : 'Voice turn failed.');
      }
    } finally {
      if (sequence.current === id) {
        window.clearInterval(poll.current); onPhase?.(null); setBusy(false); active.current = false;
        playbackRef.current = null;
        if (playNext) void talk();
      }
    }
  };

  function beginHold(pointer: number | null) {
    if (!(holdEnabled || (pushToTalk && pointer === null)) || holdReplyPending || active.current || liveSession.current || holdGesture.current || ownerMute.current ||
        !enabled || !geminiReady || stopped || stopPending || cancelling.current || closureUnknown ||
        inputPending.current || !device || document.hidden) return;
    const id = crypto.randomUUID();
    window.speechSynthesis?.cancel();
    // The backend has its own six-second limit and never sends without a release.
    const timer = window.setTimeout(() => {
      if (holdGesture.current?.id === id && !holdGesture.current.released) mute();
    }, 6_000);
    holdGesture.current = { id, pointer, released: false, timer };
    liveSession.current = true;
    setSessionOpen(true);
    onSessionChange?.(true);
    void talk(id);
  }

  function releaseHold(pointer: number | null) {
    const gesture = holdGesture.current;
    if (!gesture || gesture.pointer !== pointer || gesture.released) return;
    gesture.released = true;
    window.clearTimeout(gesture.timer);
    setPhase('Finishing capture');
    setMessage('Released. Waiting for the microphone to close and one reply.');
    void api.finishGeminiHold(gesture.id).then(result => {
      if (holdGesture.current?.id === gesture.id && !result.accepted) mute();
    }).catch(() => {
      if (holdGesture.current?.id === gesture.id) mute();
    });
  }

  useEffect(() => {
    if (!pushToTalk) return;
    const start = (event: KeyboardEvent) => {
      if (event.code !== 'F8' || event.repeat || event.isComposing || event.altKey || event.ctrlKey || event.metaKey ||
        event.defaultPrevented) return;
      const target = event.target as HTMLElement | null;
      if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
      event.preventDefault();
      beginHold(null);
    };
    const finish = (event: KeyboardEvent) => {
      if (event.code === 'F8' && holdGesture.current?.pointer === null) releaseHold(null);
    };
    const cancel = () => {
      if (holdGesture.current && !holdGesture.current.released) mute();
    };
    window.addEventListener('keydown', start);
    window.addEventListener('keyup', finish);
    window.addEventListener('blur', cancel);
    return () => {
      window.removeEventListener('keydown', start);
      window.removeEventListener('keyup', finish);
      window.removeEventListener('blur', cancel);
    };
  });

  const holdToggle = <div>
    <button type="button" className="btn small" aria-pressed={holdEnabled}
      disabled={busy || sessionOpen} onClick={() => setHoldEnabled(value => !value)}>
      Hold to talk in this window
    </button>
    <p className="muted">Off by default. Hold the button or Space while it has focus; release to send one Gemini turn. Leaving the window discards the turn.</p>
  </div>;

  const studioToggle = onCommand && <button type="button" className="btn" aria-pressed={commandsOnly} disabled={busy || sessionOpen}
            onClick={() => setCommandsOnly((active) => !active)}>Studio commands</button>;
  const replyToggle = (compact: boolean) => <button type="button" className="btn dock-speaker" aria-label={repliesMuted ? 'Unmute replies' : 'Mute replies'} title={repliesMuted ? 'Unmute replies' : 'Mute replies'} aria-pressed={repliesMuted} onClick={() => {
            repliesMutedRef.current = !repliesMuted;
            if (!repliesMuted) { closeSpeaker(); window.speechSynthesis?.cancel(); }
            if (!repliesMuted && !active.current) stopSession();
            setRepliesMuted(!repliesMuted); onRepliesMutedChange?.(!repliesMuted); setAutoPlayReply(false); player.current?.pause(); onPhase?.(null);
            setPhase(current => current === 'Speaking' ? 'Reply ready' : current);
          }}>{compact ? <span aria-hidden="true">{repliesMuted ? '\uD83D\uDD07' : '\uD83D\uDD0A'}</span> : repliesMuted ? 'Unmute replies' : 'Mute replies'}</button>;
  const captureActive = phase === 'Listening';
  const dockButtons = (
    <>
      <button type="button" className="btn dock-mic" aria-label="Mic" aria-pressed={sessionOpen}
        data-listening={captureActive} disabled={!sessionOpen && (!enabled || !geminiReady || stopped || stopPending || muted || busy || closureUnknown || checkingInput || holdReplyPending || !device)}
        onClick={() => {
          if (liveSession.current) { mute(); return; }
          if (ownerMute.current) return;
          window.speechSynthesis?.cancel();
          if (!commandsOnly && !repliesMutedRef.current && typeof AudioContext === 'function') {
            try {
              const context = new AudioContext();
              audioContext.current = context;
              void context.resume().catch(() => undefined);
            } catch { /* The completed WAV remains available if Web Audio is unavailable. */ }
          }
          liveSession.current = true;
          setSessionOpen(true);
          onSessionChange?.(true);
          void talk();
        }}>
        Mic <span>{phase === 'Closure unconfirmed' || phase === 'Closing microphone' ? 'Check status' : muted ? 'Muted' : captureActive ? 'Live' : sessionOpen ? 'On' : 'Off'}</span>
      </button>
      {holdEnabled && <button type="button" className="btn small" aria-label="Hold to talk"
        aria-pressed={sessionOpen && !!holdGesture.current && !holdGesture.current.released}
        disabled={!holdGesture.current && (!enabled || !geminiReady || stopped || stopPending || muted ||
          busy || closureUnknown || checkingInput || holdReplyPending || !device || sessionOpen)}
        onPointerDown={(event) => {
          if (!event.isPrimary || event.button !== 0) return;
          event.preventDefault();
          try { event.currentTarget.setPointerCapture(event.pointerId); } catch { return; }
          beginHold(event.pointerId);
        }}
        onPointerUp={event => releaseHold(event.pointerId)}
        onPointerCancel={event => { if (holdGesture.current?.pointer === event.pointerId) mute(); }}
        onLostPointerCapture={event => {
          if (holdGesture.current?.pointer === event.pointerId && !holdGesture.current.released) mute();
        }}
        onKeyDown={event => {
          if (event.code !== 'Space' || event.repeat || event.nativeEvent.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
          event.preventDefault();
          beginHold(null);
        }}
        onKeyUp={event => {
          if (event.code !== 'Space') return;
          event.preventDefault();
          releaseHold(null);
        }}
        onBlur={() => { if (holdGesture.current && !holdGesture.current.released) mute(); }}>
        {holdGesture.current && !holdGesture.current.released ? 'Release to send' : 'Hold to talk'}
      </button>}
      {settingsDock !== undefined && geminiReady && replyToggle(true)}
      <button type="button" className="btn dock-interrupt" onClick={mute}>
        {closureUnknown ? 'Retry interrupt' : 'Interrupt'}
      </button>
    </>
  );

  const audioPlayer = audio ? <audio ref={player} src={audio} autoPlay={autoPlayReply} muted={repliesMuted || muted} controls
          onPlaying={() => { if (!repliesMuted && !ownerMute.current) { setPhase('Speaking'); setMessage('JARVIS is speaking.'); onPhase?.('speaking'); } }}
          onPause={() => { onPhase?.(null); setPhase(current => current === 'Speaking' ? 'Reply ready' : current); }}
          onEnded={() => {
            setPhase('Microphone closed'); onPhase?.(null);
            if (holdReplyPending) {
              setHoldReplyPending(false);
              return;
            }
            if (!repliesMutedRef.current) void talk();
          }}
          onError={() => { setHoldReplyPending(false); stopSession(); setPhase('Playback unavailable'); onPhase?.(null); }} aria-label="Gemini voice reply" /> : null;
  const advancedControls = (
    <section className="voice-controls" aria-labelledby="voice-title" data-voice-phase={phase}>
      <header className="voice-header">
        <div><h2 id="voice-title">Voice controls</h2><p>{geminiReady ? 'Gemini Live · Free tier' : 'Confirm a Free tier project in Settings'}</p></div>
        <div className="voice-header-actions">
          {onSettings && <button type="button" className="btn" onClick={() => { mute(); onSettings(); }}>Voice settings</button>}
        </div>
      </header>
      <div className="voice-overview">
        <div className="voice-signal" aria-hidden="true"><i /><i /><i /><i /><i /></div>
        <div>
          <strong>{phase}</strong>
          <p className="voice-device">{devices.find(item => item.device_id === device)?.name ?? (geminiReady ? 'Microphone unavailable' : 'Microphone inactive')}</p>
        </div>
      </div>
      {geminiReady && <section aria-label="Gemini Live conversation">
        <div className="voice-actions">
          {studioToggle}
          {holdToggle}
          {replyToggle(false)}
        </div>
        <p className="voice-status" role="status">{message}</p>
        {!busy && lastVoiceTurn?.state === 'finished' && <p className="voice-device">
          Latest voice turn · {lastVoiceTurn.transcribed ? 'Transcript received' : 'No transcript'} · {lastVoiceTurn.audio_ready ? 'Audio received' : 'No audio reply'}
        </p>}
        {!busy && lastVoiceTurn?.state === 'failed' && <p className="voice-device">Latest voice turn failed.</p>}
        {settingsDock === undefined && audioPlayer}
      </section>}
    </section>
  );
  const urgent = ['Attention required', 'Closure unconfirmed', 'Closing microphone', 'Playback unavailable'].includes(phase);
  return (
    <>
      {settingsDock === undefined ? advancedControls : settingsDock && createPortal(<>{studioToggle}{holdToggle}</>, settingsDock)}
      {settingsDock !== undefined && (urgent || audio) && <div className="voice-compact-feedback">
        {urgent && <p role="status">{message}</p>}
        {audioPlayer}
      </div>}
      {dock ? createPortal(dockButtons, dock) : dock === undefined ? dockButtons : null}
    </>
  );
}
