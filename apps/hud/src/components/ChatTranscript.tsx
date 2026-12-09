import { useLayoutEffect, useRef, useState } from 'react';

export interface ChatTurn {
  id: number;
  prompt: string;
  reply: string | null;
  source?: 'microphone';
  replyDelayMs?: number;
}

export function ChatTranscript({ turns, onDraftNote }: { turns: ChatTurn[]; onDraftNote?: (text: string) => void }) {
  const log = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const [unread, setUnread] = useState(false);
  useLayoutEffect(() => {
    const element = log.current;
    if (!element) return;
    if (atBottom.current) element.scrollTop = element.scrollHeight;
    else setUnread(true);
  }, [turns]);

  return (
    <section className="chat-surface" aria-labelledby="chat-title">
      <div className="chat-heading"><h2 id="chat-title">Communications</h2>{unread && <button type="button" className="btn small" onClick={() => { if (log.current) log.current.scrollTop = log.current.scrollHeight; atBottom.current = true; setUnread(false); }}>New message</button>}</div>
      <div className="chat-transcript" role="log" aria-label="Conversation" ref={log} tabIndex={0} onScroll={(event) => {
        const node = event.currentTarget;
        atBottom.current = node.scrollHeight - node.clientHeight - node.scrollTop < 24;
        if (atBottom.current) setUnread(false);
      }}>
        {turns.length === 0 && <p className="muted">Send a message or start speaking with Mic.</p>}
        {turns.map(({ id, prompt, reply, source, replyDelayMs }) => (
          <div className="chat-turn" key={id}>
            <div className="chat-message owner">
              <strong>{source === 'microphone' ? 'Microphone' : 'You'}</strong><span dir="auto">{prompt}</span>
              {source === 'microphone' && prompt !== 'Voice message' && onDraftNote && (
                <button type="button" className="btn small draft-transcript-note" onClick={() => onDraftNote(prompt)}>Save as note</button>
              )}
            </div>
            <p className="chat-message"><strong>JARVIS{replyDelayMs != null && (
              <span className="muted" title="Estimated from the last detected speech to speaker output">
                {' · '}{(replyDelayMs / 1000).toFixed(1)} s to reply
              </span>
            )}</strong><span dir="auto">{reply ?? 'Submitting…'}</span></p>
          </div>
        ))}
      </div>
    </section>
  );
}
