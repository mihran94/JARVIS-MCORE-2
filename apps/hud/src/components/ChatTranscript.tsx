import { useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { PublicWebSearch } from '../publicWebSearch';
import { LocalReadback } from './LocalReadback';

export interface ChatTurn {
  id: number;
  prompt: string;
  reply: string | null;
  source?: 'microphone' | 'reminder';
  replyDelayMs?: number;
  specialist?: string;
  searchPreview?: PublicWebSearch;
}

export function ChatTranscript({ turns, onDraftNote, onOpenSearch, onPrepareSearch, searchOpenAllowed = false, localReadbackAllowed }: {
  turns: ChatTurn[];
  onDraftNote?: (text: string) => void;
  onOpenSearch?: (preview: PublicWebSearch) => void;
  onPrepareSearch?: (preview: PublicWebSearch) => void;
  searchOpenAllowed?: boolean;
  localReadbackAllowed?: boolean;
}) {
  const log = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const [unread, setUnread] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [readingId, setReadingId] = useState<number | null>(null);
  const searchField = useRef<HTMLInputElement>(null);
  const previousScroll = useRef(0);
  const previousTurns = useRef<ChatTurn[] | null>(null);
  const term = query.trim().normalize('NFC').toLowerCase();
  const matches = useMemo(() => term ? turns.filter(({ prompt, reply }) =>
    [prompt, reply].some((text) => text?.normalize('NFC').toLowerCase().includes(term)),
  ) : turns, [turns, term]);

  useLayoutEffect(() => {
    if (searchOpen) searchField.current?.focus();
    else if (log.current && !atBottom.current) log.current.scrollTop = previousScroll.current;
  }, [searchOpen]);

  useLayoutEffect(() => {
    if (term && log.current) log.current.scrollTop = 0;
  }, [term]);

  useLayoutEffect(() => {
    const element = log.current;
    if (!element || previousTurns.current === turns) return;
    previousTurns.current = turns;
    if (atBottom.current && !searchOpen) element.scrollTop = element.scrollHeight;
    else setUnread(true);
  }, [searchOpen, turns]);

  return (
    <section className="chat-surface" aria-labelledby="chat-title">
      <div className="chat-heading">
        <h2 id="chat-title">Communications</h2>
        <div className="chat-history-controls">
          {turns.length > 0 && <button type="button" className="btn small" aria-expanded={searchOpen}
            aria-controls="chat-history-search" onClick={() => {
              if (searchOpen) setQuery('');
              else previousScroll.current = log.current?.scrollTop ?? 0;
              setSearchOpen(!searchOpen);
            }}>{searchOpen ? 'Close search' : 'Find in chat'}</button>}
          {unread && !searchOpen && <button type="button" className="btn small" onClick={() => {
            if (log.current) log.current.scrollTop = log.current.scrollHeight;
            atBottom.current = true;
            setUnread(false);
          }}>New message</button>}
        </div>
      </div>
      {searchOpen && <div className="chat-history-search" id="chat-history-search">
        <input ref={searchField} type="search" aria-label="Search this session’s chat" placeholder="Search this session"
          value={query} onChange={(event) => setQuery(event.target.value)} />
        <span className="muted" role="status">{term ? `${matches.length} matching turn(s)` : 'Current session only'}</span>
      </div>}
      <div className="chat-transcript" role="log" aria-label="Conversation" ref={log} tabIndex={0} onScroll={(event) => {
        if (searchOpen) return;
        const node = event.currentTarget;
        atBottom.current = node.scrollHeight - node.clientHeight - node.scrollTop < 24;
        if (atBottom.current) setUnread(false);
      }}>
        {turns.length === 0 && <p className="muted">Send a message or start speaking with Mic.</p>}
        {term && matches.length === 0 && <p className="muted">No matching messages.</p>}
        {matches.map(({ id, prompt, reply, source, replyDelayMs, searchPreview, specialist }) => (
          <div className="chat-turn" key={id}>
            {source !== 'reminder' && <div className="chat-message owner">
              <strong>{source === 'microphone' ? 'Microphone' : 'You'}</strong><span dir="auto">{prompt}</span>
              {source === 'microphone' && prompt !== 'Voice message' && onDraftNote && (
                <button type="button" className="btn small draft-transcript-note" onClick={() => onDraftNote(prompt)}>Save as note</button>
              )}
            </div>}
            <p className="chat-message"><strong>JARVIS{specialist && <span className="muted"> · {specialist} Agent</span>}{replyDelayMs != null && (
              <span className="muted" title="Estimated from the last detected speech to speaker output">
                {' · '}{(replyDelayMs / 1000).toFixed(1)} s to reply
              </span>
            )}</strong><span dir="auto">{reply ?? 'Submitting…'}</span></p>
            {reply && localReadbackAllowed !== undefined && readingId !== id &&
              <button type="button" className="btn small" disabled={!localReadbackAllowed}
                onClick={() => setReadingId(id)}>Read reply locally</button>}
            {reply && readingId === id && <LocalReadback text={reply} allowed={localReadbackAllowed === true}
              onClose={() => setReadingId(null)} />}
            {searchPreview && <div className="notice" role="group" aria-label="Public web search preview">
              <strong>Destination: DuckDuckGo (duckduckgo.com)</strong>
              <p>Query: <bdi>{searchPreview.query}</bdi></p>
              <p>Opening this sends the query to DuckDuckGo. Keep confidential information out of public searches.</p>
              <button type="button" className="btn small" disabled={!onOpenSearch || !searchOpenAllowed}
                onClick={() => onOpenSearch?.(searchPreview)}>Open browser search</button>
              {onPrepareSearch && <button type="button" className="btn small" disabled={!searchOpenAllowed}
                onClick={() => onPrepareSearch(searchPreview)}>Review isolated browser task</button>}
            </div>}
          </div>
        ))}
      </div>
    </section>
  );
}
