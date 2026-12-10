import type { PrivateNote } from '../api';

export const NIGHT_POLICY_KEY = 'jarvis.local-night.v1';
export const NIGHT_LAST_KEY = 'jarvis.local-night.shown.v1';
export type NightPolicy = { enabled: boolean; startupBrief: boolean; speak: boolean; time: string; language: 'ta' | 'en' };
export const DEFAULT_NIGHT_POLICY: NightPolicy = { enabled: false, startupBrief: false, speak: false, time: '23:30', language: 'ta' };

export const validNightTime = (time: unknown): time is string =>
  typeof time === 'string' && /^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(time);

export function readNightPolicy(): NightPolicy {
  try {
    const saved = JSON.parse(localStorage.getItem(NIGHT_POLICY_KEY) ?? 'null') as Partial<NightPolicy> | null;
    if (saved && validNightTime(saved.time)) return {
      enabled: saved.enabled === true, startupBrief: saved.startupBrief === true, speak: saved.speak === true,
      time: saved.time, language: saved.language === 'en' ? 'en' : 'ta',
    };
  } catch { /* Without storage, keep the nudge off. */ }
  return DEFAULT_NIGHT_POLICY;
}

export function nightKey(now: Date, time: string): string | null {
  if (!validNightTime(time)) return null;
  const [hours, minutes] = time.split(':').map(Number);
  const due = new Date(now);
  due.setHours(hours, minutes, 0, 0);
  if (due > now) due.setDate(due.getDate() - 1);
  const elapsed = now.getTime() - due.getTime();
  if (!(elapsed >= 0 && elapsed < 90 * 60 * 1000)) return null;
  return [due.getFullYear(), due.getMonth() + 1, due.getDate()].map(String).join('-');
}

export function claimNight(key: string): boolean {
  try {
    if (localStorage.getItem(NIGHT_LAST_KEY) === key) return false;
    localStorage.setItem(NIGHT_LAST_KEY, key);
    return true;
  } catch { return false; }
}

export function nightReminder(language: NightPolicy['language']): string {
  return language === 'ta'
    ? '\u0ba8\u0bc7\u0bb0\u0bae\u0bbe\u0b95\u0bbf\u0bb5\u0bbf\u0b9f\u0bcd\u0b9f\u0ba4\u0bc1. \u0b87\u0ba9\u0bcd\u0bb1\u0bc8\u0b95\u0bcd\u0b95\u0bc1 \u0b93\u0baf\u0bcd\u0bb5\u0bc1 \u0b8e\u0b9f\u0bc1\u0b95\u0bcd\u0b95\u0bb2\u0bbe\u0bae\u0bbe?'
    : 'It is getting late. Would you like to call it a night?';
}

export function speakLocalReminder(text: string, language: NightPolicy['language']): void {
  const speech = window.speechSynthesis;
  if (!speech || speech.speaking || speech.pending || typeof SpeechSynthesisUtterance !== 'function') return;
  const local = speech.getVoices().find(voice =>
    voice.localService && voice.lang.toLowerCase().split('-')[0] === language);
  if (!local) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = local;
  utterance.lang = local.lang;
  speech.speak(utterance);
}

export function formatLocalRecall(items: PrivateNote[], tamil: boolean): string {
  const notes = items.slice(0, 3).map(item => item.content.trim()).filter(Boolean);
  if (notes.length === 0) return tamil ? '\u0baa\u0bca\u0bb0\u0bc1\u0ba8\u0bcd\u0ba4\u0bc1\u0bae\u0bcd \u0b9a\u0bc7\u0bae\u0bbf\u0ba4\u0bcd\u0ba4 \u0b95\u0bc1\u0bb1\u0bbf\u0baa\u0bcd\u0baa\u0bc1 \u0b87\u0bb2\u0bcd\u0bb2\u0bc8.' : 'No matching saved note.';
  return (tamil ? '\u0b87\u0ba8\u0bcd\u0ba4 PC-\u0bb2\u0bcd \u0b9a\u0bc7\u0bae\u0bbf\u0ba4\u0bcd\u0ba4 \u0b95\u0bc1\u0bb1\u0bbf\u0baa\u0bcd\u0baa\u0bc1\u0b95\u0bb3\u0bcd:' : 'Notes saved on this PC:')
    + '\n' + notes.map((note, i) => (i + 1) + '. ' + note.slice(0, 400) + (note.length > 400 ? '…' : '')).join('\n');
}

export function startupBriefText(headlines: string[], language: NightPolicy['language']): string {
  const clean = headlines.map(value => value.trim()).filter(Boolean).slice(0, 3).map(value => value.slice(0, 180));
  if (!clean.length) return language === 'ta' ? 'வணக்கம். சேமித்த செய்திகள் இன்னும் இல்லை.' : 'Hello. There are no cached headlines yet.';
  const intro = language === 'ta' ? 'வணக்கம். கடைசியாகச் சேமித்த செய்திகள்:' : 'Hello. Here are the latest cached headlines:';
  return [intro, ...clean].join('\n');
}
