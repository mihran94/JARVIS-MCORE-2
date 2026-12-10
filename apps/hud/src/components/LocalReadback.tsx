import { useEffect, useRef, useState } from 'react';

const LANGUAGES = [
  ['ta', 'Tamil'],
  ['en', 'English'],
  ['fr', 'French'],
] as const;
type Language = typeof LANGUAGES[number][0];
const MAX_SPOKEN_CHARS = 600;

type Playback = {
  speech: SpeechSynthesis;
  utterance: SpeechSynthesisUtterance;
  started: boolean;
};

function matchesLanguage(voice: SpeechSynthesisVoice, language: Language) {
  return voice.localService && voice.lang.toLowerCase().split(/[-_]/u, 1)[0] === language;
}

export function LocalReadback({ text, allowed, onClose }: {
  text: string;
  allowed: boolean;
  onClose: () => void;
}) {
  const [language, setLanguage] = useState<Language | ''>('');
  const [active, setActive] = useState(false);
  const [notice, setNotice] = useState('');
  const current = useRef<Playback | null>(null);

  function cancel(announce = false) {
    const playback = current.current;
    current.current = null;
    if (playback) {
      playback.utterance.onstart = null;
      playback.utterance.onend = null;
      playback.utterance.onerror = null;
      playback.speech.cancel();
    }
    if (announce) {
      setActive(false);
      setNotice('Local readback stopped.');
    }
  }

  useEffect(() => {
    setActive(false);
    if (!allowed && active) setNotice('Local readback stopped.');
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape' && current.current) {
        event.preventDefault();
        cancel(true);
      }
    }
    function onVisibilityChange() {
      if (document.hidden && current.current) cancel(true);
    }
    window.addEventListener('keydown', onKey);
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.removeEventListener('visibilitychange', onVisibilityChange);
      cancel();
    };
  }, [allowed, text]);

  function speak() {
    if (!allowed || !language || current.current || !text.trim() || document.hidden) return;
    const speech = window.speechSynthesis;
    if (!speech || typeof window.SpeechSynthesisUtterance !== 'function') {
      setNotice('The local speech engine is unavailable. The reply remains in chat.');
      return;
    }
    if (speech.speaking || speech.pending) {
      setNotice('Another local reply is playing. Stop it before reading this one.');
      return;
    }
    const voice = speech.getVoices().find(item => matchesLanguage(item, language));
    if (!voice) {
      setNotice('No installed local voice matches the selected language. No other voice was used.');
      return;
    }
    const utterance = new SpeechSynthesisUtterance(Array.from(text.trim()).slice(0, MAX_SPOKEN_CHARS).join(''));
    utterance.lang = voice.lang;
    utterance.voice = voice;
    const playback: Playback = { speech, utterance, started: false };
    current.current = playback;
    setActive(true);
    setNotice('Waiting for the local voice to start.');
    utterance.onstart = () => {
      if (current.current !== playback) return;
      playback.started = true;
      setNotice('The local speech engine started playback.');
    };
    utterance.onend = () => {
      if (current.current !== playback) return;
      current.current = null;
      setActive(false);
      setNotice(playback.started ? 'Local readback finished.' : 'The speech engine did not confirm playback.');
    };
    utterance.onerror = () => {
      if (current.current !== playback) return;
      current.current = null;
      setActive(false);
      setNotice('Local speech could not finish. The reply remains in chat.');
    };
    try {
      speech.speak(utterance);
    } catch {
      cancel();
      setActive(false);
      setNotice('The local speech engine could not start.');
    }
  }

  return <div className="notice" role="group" aria-label="Local read-aloud">
    <p>Uses only an already installed voice. For mixed Tamil and English, choose the voice you want.</p>
    {Array.from(text.trim()).length > MAX_SPOKEN_CHARS && <p>Reads the first 600 characters.</p>}
    <label>Read-aloud language <select value={language} disabled={!allowed || active}
      onChange={event => {
        const value = event.target.value;
        setLanguage(LANGUAGES.find(option => option[0] === value)?.[0] ?? '');
        setNotice('');
      }}>
      <option value="">Choose language</option>
      {LANGUAGES.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
    </select></label>
    <div className="btn-row">
      <button type="button" className="btn small" disabled={!allowed || !language || active} onClick={speak}>Play local voice</button>
      {active && <button type="button" className="btn small" onClick={() => cancel(true)}>Stop local voice</button>}
      <button type="button" className="btn small" onClick={onClose}>Close read-aloud</button>
    </div>
    {!allowed && <p>Local read-aloud is paused while voice is muted, disconnected, or in use.</p>}
    {notice && <p role="status">{notice}</p>}
  </div>;
}
