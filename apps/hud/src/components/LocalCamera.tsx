import { useCallback, useLayoutEffect, useRef, useState } from 'react';

const tabHidden = () => document.visibilityState === 'hidden';

type CameraState = 'off' | 'requesting' | 'starting' | 'live' | 'unavailable';

/** Preview-only: live video goes to this element, never to the API or an AI provider. */
export function LocalCamera({ enabled }: { enabled: boolean }) {
  const [state, setState] = useState<CameraState>('off');
  const [reason, setReason] = useState('');
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const revokeListeners = useRef<(() => void) | null>(null);
  const request = useRef(0);
  const pending = useRef(false);
  const playbackTimer = useRef<number | undefined>(undefined);

  const clearPlaybackTimer = useCallback(() => {
    window.clearTimeout(playbackTimer.current);
    playbackTimer.current = undefined;
  }, []);

  const release = useCallback(() => {
    clearPlaybackTimer();
    request.current++;
    pending.current = false;
    revokeListeners.current?.();
    revokeListeners.current = null;
    const previous = stream.current;
    stream.current = null;
    previous?.getTracks().forEach((track) => track.stop());
    if (video.current) video.current.srcObject = null;
  }, [clearPlaybackTimer]);

  const stop = useCallback(() => {
    release();
    setState('off');
    setReason('');
  }, [release]);

  useLayoutEffect(() => {
    if (!enabled) stop();
  }, [enabled, stop]);

  useLayoutEffect(() => {
    const onVisibility = () => {
      if (tabHidden()) stop();
    };
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('pagehide', stop);
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('pagehide', stop);
      release();
    };
  }, [release, stop]);

  useLayoutEffect(() => {
    if (state !== 'starting' || !video.current || !stream.current) return;
    const current = stream.current;
    video.current.scrollIntoView?.({ block: 'nearest' });
    void video.current.play()?.catch(() => {
      if (stream.current !== current) return;
      release();
      setState('unavailable');
      setReason('The browser could not display the camera.');
    });
  }, [state, release]);

  const start = async () => {
    if (!enabled || tabHidden() || pending.current || stream.current) return;
    if (!['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname) || !navigator.mediaDevices?.getUserMedia) {
      setState('unavailable');
      setReason('Camera preview requires a supported local browser.');
      return;
    }

    const id = ++request.current;
    pending.current = true;
    setReason('');
    setState('requesting');
    try {
      const next = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { width: { ideal: 640 }, height: { ideal: 360 }, frameRate: { ideal: 15, max: 30 } },
      });
      if (request.current !== id || !video.current || tabHidden()) {
        next.getTracks().forEach((track) => track.stop());
        return;
      }
      const tracks = next.getVideoTracks();
      if (tracks.length !== 1 || tracks[0].readyState !== 'live' || next.getAudioTracks().length) {
        next.getTracks().forEach((track) => track.stop());
        setState('unavailable');
        setReason('No usable video-only camera stream.');
        return;
      }
      const lost = () => {
        if (stream.current !== next) return;
        release();
        setState('unavailable');
        setReason('Camera stopped or was disconnected.');
      };
      tracks[0].addEventListener('ended', lost);
      revokeListeners.current = () => tracks[0].removeEventListener('ended', lost);
      stream.current = next;
      playbackTimer.current = window.setTimeout(() => {
        if (stream.current !== next) return;
        release();
        setState('unavailable');
        setReason('Camera playback did not start.');
      }, 5000);
      video.current.srcObject = next;
      setState('starting');
    } catch (error) {
      if (request.current !== id) return;
      release();
      setState('unavailable');
      setReason(
        error instanceof DOMException && error.name === 'NotAllowedError'
          ? 'Camera permission was not granted.'
          : 'Camera unavailable or already in use.',
      );
    } finally {
      if (request.current === id) pending.current = false;
    }
  };

  const active = state === 'starting' || state === 'live';
  return (
    <section className="local-camera" aria-label="Local camera preview">
      <div className="camera-head">
        <div>
          <strong>Camera preview</strong>
          <p role="status">{state === 'live' ? 'Camera on' : state === 'starting' ? 'Starting camera…'
            : state === 'requesting' ? 'Waiting for browser permission…' : reason || 'Camera off'}</p>
        </div>
        <button type="button" className="btn"
          disabled={!enabled && !(active || state === 'requesting')}
          onClick={active || state === 'requesting' ? stop : () => void start()}>
          {active ? 'Stop camera' : state === 'requesting' ? 'Cancel camera' : 'Start camera'}
        </button>
      </div>
      <video ref={video} muted autoPlay playsInline hidden={!active} aria-label="Local camera video"
        onPlaying={() => {
          if (!stream.current) return;
          clearPlaybackTimer();
          setState('live');
        }}
        onError={() => {
          if (!stream.current) return;
          release();
          setState('unavailable');
          setReason('The browser could not display the camera.');
        }} />
      <p className="camera-privacy">On this PC only. No mic, recording, or AI sharing.</p>
    </section>
  );
}
