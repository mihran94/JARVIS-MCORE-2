import { useEffect, useState } from 'react';
import { api, type NewsSnapshot } from '../api';

const BBC_ARTICLE = /^https:\/\/(?:www\.)?bbc\.(?:com|co\.uk)\//i;

export function NewsPanel({ enabled, onClose }: { enabled: boolean; onClose?: () => void }) {
  const [snapshot, setSnapshot] = useState<NewsSnapshot | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    void api.news().then((result) => {
      if (active) setSnapshot((previous) => previous ?? result);
    }).catch(() => undefined);
    return () => { active = false; };
  }, [enabled]);

  return (
    <section className="panel mark-news" aria-labelledby="mark-news">
      <header className="mark-news-header">
        <h2 id="mark-news">World News</h2>
        <div className="btn-row">
        <button type="button" className="btn small" disabled={!enabled || busy} onClick={async () => {
          setBusy(true);
          setError('');
          try { setSnapshot(await api.refreshNews()); }
          catch (cause) { setError(cause instanceof Error ? cause.message : 'News could not be refreshed.'); }
          finally { setBusy(false); }
        }}>{busy ? 'Refreshing…' : 'Refresh news'}</button>
        {onClose && <button type="button" className="btn small" onClick={onClose}>Close news</button>}
        </div>
      </header>
      {error && <p className="notice" data-kind="error" role="status">{error}</p>}
      {snapshot?.updated_at && <p className="muted">
        BBC News · Updated {new Date(snapshot.updated_at * 1000).toLocaleString()}
      </p>}
      {!snapshot?.items?.length && !error && <p className="muted">Refresh to load BBC world headlines.</p>}
      {!!snapshot?.items?.length && <ul className="mark-news-list">
        {snapshot.items.map(({ headline, url, published_at }, index) => (
          <li key={url || `${headline}-${index}`}>
            {url && BBC_ARTICLE.test(url)
              ? <a href={url} target="_blank" rel="noopener noreferrer">{headline}</a>
              : <span>{headline}</span>}
            {published_at && <time dateTime={new Date(published_at * 1000).toISOString()}>
              {new Date(published_at * 1000).toLocaleDateString()}
            </time>}
          </li>
        ))}
      </ul>}
    </section>
  );
}
