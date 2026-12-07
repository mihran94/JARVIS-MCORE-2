import { useLayoutEffect, useRef } from 'react';

export interface ChatTurn {
  id: number;
  prompt: string;
  reply: string | null;
}

export function ChatTranscript({ turns }: { turns: ChatTurn[] }) {
  const log = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const element = log.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [turns]);

  return (
    <section className="chat-surface" aria-labelledby="chat-title">
      <h2 id="chat-title">Talk to JARVIS</h2>
      <div className="chat-transcript" role="log" aria-label="Conversation" ref={log} tabIndex={0}>
        {turns.length === 0 && <p className="muted">Send a message to plan a task or use a local command.</p>}
        {turns.map(({ id, prompt, reply }) => (
          <div className="chat-turn" key={id}>
            <p className="chat-message owner"><strong>You</strong><span dir="auto">{prompt}</span></p>
            <p className="chat-message"><strong>JARVIS</strong>{reply ?? 'Submitting…'}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
