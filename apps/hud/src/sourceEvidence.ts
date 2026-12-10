import type { ChatAttachment } from './api';

const CONTROLS = /[\p{Cc}\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/u;
const UNSAFE_NAME = /[\p{Cc}\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/gu;

type QuoteCheck =
  | { kind: 'invalid'; message: string }
  | { kind: 'match'; sources: { name: string; line: number }[] }
  | { kind: 'not-found'; reviewed: number };

/** Check a literal against owner-staged text. Nothing is sent to a provider. */
export function checkStagedQuote(text: string, attachments: readonly ChatAttachment[]): QuoteCheck | null {
  const match = /^\/quote-check(?:\s+([\s\S]*))?$/iu.exec(text.trim());
  if (!match) return null;
  const literal = (match[1] ?? '').trim().normalize('NFC');
  if (!literal || literal.length > 400 || CONTROLS.test(literal)) {
    return { kind: 'invalid', message: 'Enter /quote-check followed by a single-line quote up to 400 characters.' };
  }
  if (!attachments.length) {
    return { kind: 'invalid', message: 'Use Attach to stage a source text file first. You do not need to enable sending.' };
  }
  const sources: { name: string; line: number }[] = [];
  const reviewed = attachments.slice(0, 8);
  for (const attachment of reviewed) {
    const source = attachment.text.replace(/\r\n?/g, '\n').normalize('NFC');
    const index = source.indexOf(literal);
    if (index < 0) continue;
    const name = attachment.name.replace(UNSAFE_NAME, '').slice(0, 180) || 'Staged source';
    const line = 1 + (source.slice(0, index).match(/\n/g)?.length ?? 0);
    sources.push({ name, line });
  }
  return sources.length ? { kind: 'match', sources } : { kind: 'not-found', reviewed: reviewed.length };
}

export type SourceSearch =
  | { kind: 'invalid'; message: string }
  | { kind: 'results'; sources: { name: string; line: number; excerpt: string }[] };

function words(value: string): Set<string> {
  const clean = value.normalize('NFC').toLocaleLowerCase();
  return new Set(clean.match(/[\p{L}\p{M}\p{N}]+/gu) ?? []);
}

/** Bounded, local source lookup. Return actual excerpts, never generated quotes. */
export function searchStagedSources(text: string, attachments: readonly ChatAttachment[]): SourceSearch | null {
  const match = /^\/source-search(?:\s+([\s\S]+))?$/iu.exec(text.trim());
  if (!match) return null;
  const topic = match[1]?.trim() ?? '';
  const terms = words(topic);
  if (!topic || topic.length > 200 || terms.size === 0 || CONTROLS.test(topic)) {
    return { kind: 'invalid', message: 'Enter /source-search followed by a short topic.' };
  }
  if (!attachments.length) {
    return { kind: 'invalid', message: 'Stage text source files with Attach first. Sending them is not required.' };
  }
  const matches: { name: string; line: number; excerpt: string; score: number; order: number }[] = [];
  for (const [order, attachment] of attachments.slice(0, 8).entries()) {
    const name = attachment.name.replace(UNSAFE_NAME, '').slice(0, 180) || 'Staged source';
    const lines = attachment.text.slice(0, 8000).replace(/\r\n?/g, '\n').split('\n');
    for (const [line, raw] of lines.entries()) {
      const excerpt = raw.trim();
      if (!excerpt) continue;
      const seen = words(excerpt);
      const matching = [...terms].filter(term => seen.has(term)).length;
      if (!matching) continue;
      matches.push({ name, line: line + 1, excerpt: excerpt.slice(0, 280), score: matching, order });
    }
  }
  matches.sort((a, b) => b.score - a.score || a.order - b.order || a.line - b.line);
  return { kind: 'results', sources: matches.slice(0, 5).map(({ name, line, excerpt }) => ({ name, line, excerpt })) };
}
