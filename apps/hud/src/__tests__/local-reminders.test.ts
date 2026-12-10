import { afterEach, expect, it, vi } from 'vitest';
import { claimNight, formatLocalRecall, nightKey, nightReminder, NIGHT_POLICY_KEY, readNightPolicy, speakLocalReminder, startupBriefText } from '../design/local-reminders';
afterEach(() => vi.unstubAllGlobals());

it('shows an evening reminder once per local night, including after midnight', () => {
  const values = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
  });
  expect(readNightPolicy().enabled).toBe(false);
  values.set(NIGHT_POLICY_KEY, JSON.stringify({ enabled: true, time: '23:30', language: 'en', speak: false }));
  expect(readNightPolicy()).toEqual({ enabled: true, startupBrief: false, time: '23:30', language: 'en', speak: false });
  expect(nightKey(new Date(2026, 11, 10, 23, 29), '23:30')).toBeNull();
  const key = nightKey(new Date(2026, 11, 10, 23, 30), '23:30');
  expect(key).toBe('2026-12-10');
  expect(claimNight(key!)).toBe(true);
  expect(claimNight(nightKey(new Date(2026, 11, 11, 0, 3), '23:30')!)).toBe(false);
  expect(nightKey(new Date(2026, 11, 11, 1, 0), '23:30')).toBeNull();
});

it('does not use a remote voice when the matching local voice is missing', () => {
  const speak = vi.fn();
  vi.stubGlobal('speechSynthesis', { getVoices: () => [{ localService: false, lang: 'ta-IN' }], speak });
  expect(nightReminder('ta')).toMatch(/[\u0b80-\u0bff]/u);
  speakLocalReminder(nightReminder('ta'), 'ta');
  expect(speak).not.toHaveBeenCalled();
});

it('quotes a bounded number of saved notes, with no results invented', () => {
  expect(formatLocalRecall([], false)).toBe('No matching saved note.');
  const notes = Array.from({ length: 4 }, (_, n) => ({ memory_id: String(n), content: 'Note ' + n, updated_at: 0 }));
  expect(formatLocalRecall(notes, false)).toBe('Notes saved on this PC:\n1. Note 0\n2. Note 1\n3. Note 2');
});

it('labels cached headlines and never invents them when the cache is empty', () => {
  expect(startupBriefText([], 'en')).toBe('Hello. There are no cached headlines yet.');
  const result = startupBriefText(['One', 'Two', 'Three', 'Four'], 'en');
  expect(result).toContain('cached headlines');
  expect(result).toContain('Three');
  expect(result).not.toContain('Four');
});
