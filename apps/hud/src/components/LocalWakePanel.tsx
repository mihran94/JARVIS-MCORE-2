import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api';

type Attempt = { token?: string; cancelled: boolean; statusPending: boolean };

export function LocalWakePanel({ enabled, deviceId, deviceName, onBusyChange }: {
  enabled: boolean;
  deviceId: string | null;
  deviceName: string | null;
  onBusyChange: (busy: boolean) => void;
}) {
  const running = useRef<Attempt | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  const cancel = useCallback((showNotice: boolean) => {
    const attempt = running.current;
    if (!attempt) return;
    attempt.cancelled = true;
    running.current = null;
    setBusy(false);
    onBusyChange(false);
    if (showNotice) setNotice('Local wake cancelled. An expired attempt cannot reopen the mic.');
    if (attempt.token) void api.cancelLocalWake(attempt.token).catch(() => undefined);
  }, [onBusyChange]);

  useEffect(() => {
    if (!enabled) cancel(false);
    const hide = () => { if (document.hidden) cancel(false); };
    const close = () => cancel(false);
    document.addEventListener('visibilitychange', hide);
    window.addEventListener('blur', close);
    window.addEventListener('pagehide', close);
    return () => {
      document.removeEventListener('visibilitychange', hide);
      window.removeEventListener('blur', close);
      window.removeEventListener('pagehide', close);
      cancel(false);
    };
  }, [enabled, deviceId, cancel]);

  async function arm() {
    if (!enabled || !deviceId || running.current || document.hidden) return;
    const attempt: Attempt = { cancelled: false, statusPending: false };
    running.current = attempt;
    setBusy(true);
    onBusyChange(true);
    setNotice('Opening the selected mic for one local attempt…');
    let timer: number | undefined;
    try {
      const { token } = await api.armLocalWake(deviceId);
      attempt.token = token;
      if (attempt.cancelled || running.current !== attempt || document.hidden) return;
      timer = window.setInterval(() => {
        if (attempt.statusPending || running.current !== attempt) return;
        attempt.statusPending = true;
        void api.localWakePhase(token).then(({ phase }) => {
          if (running.current !== attempt) return;
          if (phase === 'listening') setNotice('Listening locally. Say “Hey Jarvis” or “Hi Jarvis” now.');
          if (phase === 'processing') setNotice('Microphone closed. Recognizing locally…');
        }).catch(() => { if (running.current === attempt) cancel(false); }).finally(() => { attempt.statusPending = false; });
      }, 150);
      const response = await api.listenLocalWake(token);
      if (running.current !== attempt) return;
      setNotice(response.microphone_closed && response.status === 'ready'
        ? `${response.phrase ?? 'Wake phrase'} detected locally. Mic closed; no task or provider session started.`
        : 'No wake phrase detected. Microphone closed.');
    } catch (error) {
      if (running.current === attempt)
        setNotice(error instanceof Error ? error.message : 'Local wake could not be completed.');
    } finally {
      if (timer !== undefined) window.clearInterval(timer);
      if (attempt.token) void api.cancelLocalWake(attempt.token).catch(() => undefined);
      if (running.current === attempt) {
        running.current = null;
        setBusy(false);
        onBusyChange(false);
      }
    }
  }

  return <section className="provider-row audio-test-row" aria-label="Local wake cue">
    <strong>Local wake cue</strong>
    <p className="muted">Listens once for up to three seconds using the installed local speech model. No upload or background listener.</p>
    <p className="muted">{deviceName ?? 'Choose an available 16 kHz mono microphone above.'}</p>
    <button className="btn small" type="button" disabled={!enabled || !deviceId || busy}
      onClick={() => void arm()}>Arm local wake once</button>
    {busy && <button className="btn small" type="button" onClick={() => cancel(true)}>Cancel wake</button>}
    {enabled && notice && <p role="status">{notice}</p>}
  </section>;
}
