import { describe, expect, it } from 'vitest';
import { parsePublicWebSearch } from '../publicWebSearch';

describe('public web search previews', () => {
  it('only handles the explicit command and rejects ambiguous or overlong previews', () => {
    expect(parsePublicWebSearch('please search the web')).toBeNull();
    expect(parsePublicWebSearch('/search-backup cats')).toBeNull();
    for (const text of ['/search', '/search x\ny', '/search right\u202eto-left', `/search ${'x'.repeat(301)}`]) {
      expect(parsePublicWebSearch(text)?.kind).toBe('invalid');
    }
  });
  it('keeps pasted URLs and ampersands inside the fixed public query', () => {
    const query = 'https://example.com?next=abc&redirect=other';
    const command = parsePublicWebSearch(`/search ${query}`);
    expect(command?.kind).toBe('preview');
    if (command?.kind !== 'preview') return;
    const url = new URL(command.preview.url);
    expect(url.origin).toBe('https://duckduckgo.com');
    expect(url.searchParams.get('q')).toBe(query);
    expect([...url.searchParams.keys()]).toEqual(['q']);
  });
});
