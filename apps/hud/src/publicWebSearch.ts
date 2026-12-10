/** Local preview only. Nothing here opens a browser, calls a provider, or fetches a page. */
export interface PublicWebSearch {
  query: string;
  url: string;
}

type SearchCommand =
  | { kind: 'preview'; preview: PublicWebSearch }
  | { kind: 'invalid'; message: string };

export function parsePublicWebSearch(text: string): SearchCommand | null {
  const match = /^\/search(?:\s+([\s\S]*))?$/i.exec(text.trim());
  if (!match) return null;
  const query = (match[1] ?? '').trim();
  if (!query) return { kind: 'invalid', message: 'Enter /search followed by a public web query.' };
  // Do not display controls that can obscure the exact query or its visible order.
  if (query.length > 300 || /[\p{Cc}\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/u.test(query)) {
    return { kind: 'invalid', message: 'Use a single-line web query of at most 300 characters without control characters.' };
  }
  const url = new URL('https://duckduckgo.com/');
  url.searchParams.set('q', query);
  return { kind: 'preview', preview: { query, url: url.href } };
}
