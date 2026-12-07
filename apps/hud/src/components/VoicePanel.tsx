import { useCallback, useEffect, useState } from 'react';

import { api } from '../api';
import type { VoiceStatus, VoiceTurnRecord } from '../types';

const WAKE_HINT = 'Start with the wake phrase: Hey Jarvis, list the windows on this machine';

/**
 * The colour of each outcome. The turn status says what the agent did; the
 * outcome says what happened to the task, and a blocked task is never green.
 */
const OUTCOME_BADGE: Record<string, string> = {
  succeeded: 'SUCCEEDED',
  awaiting_approval: 'WAITING_APPROVAL',
  uncertain: 'NEEDS_RECONCILIATION',
  blocked: 'BLOCKED',
  in_progress: 'RUNNING',
  ignored: 'ignored',
  refused: 'refused',
};

function readiness(status: VoiceStatus): string {
  const mic =
    status.devices.device_count > 0
      ? 'Microphone: ' + status.devices.device_count + ' device(s) configured.'
      : 'Microphone: not configured, so this turn is typed.';
  const live =
    status.live_sessions > 0
      ? 'Live sessions: ' + status.live_sessions + '.'
      : 'Live sessions: 0, so no provider has carried a real session.';
  return mic + ' ' + live;
}

/**
 * The voice agent, in the HUD.
 *
 * The turn is typed, so this panel proves the wake gate, the language detection,
 * the task and the spoken answer. It never proves a microphone and it never
 * produces audio: the speaker behind it is a fixture. The panel says so on its
 * face, because a panel that looks like a voice but is not one is worse than no
 * panel at all.
 *
 * An action that needs the owner's approval waits here with its exact hash, the
 * same way it waits in the command line. The panel never approves for anyone.
 */
export function VoicePanel() {
  const [status, setStatus] = useState<VoiceStatus | null>(null);
  const [statusError, setStatusError] = useState('');
  const [turn, setTurn] = useState<VoiceTurnRecord | null>(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    try {
      setStatus(await api.voiceStatus());
      setStatusError('');
    } catch (cause) {
      setStatusError(cause instanceof Error ? cause.message : 'The voice readiness could not be read.');
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const send = useCallback(async () => {
    const value = text.trim();
    if (!value) return;
    setBusy(true);
    setError('');
    try {
      setTurn(await api.voiceTurn(value));
      setText('');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The turn was refused.');
    } finally {
      setBusy(false);
    }
  }, [text]);

  const pending = turn ? turn.actions.filter((action) => action.status === 'proposed') : [];

  return (
    <div className="voice-strip" id="voice-panel" data-testid="voice-panel">
      <div className="row-head">
        <span>Voice</span>
        <span
          className="badge"
          data-s={turn ? OUTCOME_BADGE[turn.outcome] ?? 'BLOCKED' : 'RUNNING'}
          data-testid="voice-outcome"
        >
          {turn ? turn.outcome : 'ready'}
        </span>
      </div>

      <p className="muted">
        {status
          ? readiness(status)
          : statusError
            ? 'The voice readiness could not be read.'
            : 'The voice readiness is being read.'}
      </p>

      {status && Object.keys(status.transports).length > 0 ? (
        <ul className="list">
          {Object.entries(status.transports).map(([providerId, row]) => (
            <li key={providerId}>
              <div className="row-head">
                <span>{providerId}</span>
                <span className="badge" data-s={row.state === 'live_tested' ? 'SUCCEEDED' : 'BLOCKED'}>
                  {row.state}
                </span>
              </div>
              <div className="muted">{row.detail}</div>
            </li>
          ))}
        </ul>
      ) : null}

      <form
        className="command"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <label className="visually-hidden" htmlFor="voice-input">
          Say it to JARVIS
        </label>
        <input
          id="voice-input"
          name="voice"
          type="text"
          maxLength={2000}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={WAKE_HINT}
        />
        <button type="submit" className="btn primary" disabled={busy || text.trim().length === 0}>
          Speak
        </button>
      </form>

      {error ? <p className="muted">{error}</p> : null}

      {turn ? (
        <ul className="list">
          <li>
            <div className="row-head">
              <span>
                {turn.wake_triggered
                  ? 'the wake phrase was typed'
                  : 'no wake phrase, nothing ran'}
              </span>
              <span className="badge" data-s={turn.status}>
                {turn.status}
              </span>
            </div>
            <div className="muted">transcript ({turn.transcript_source}): {turn.transcript}</div>
            {turn.goal ? <div className="task-id">goal: {turn.goal}</div> : null}
            {turn.task_status ? <div className="task-id">task: {turn.task_status}</div> : null}
            {turn.task_id ? <div className="task-id">{turn.task_id}</div> : null}
            {turn.task_error_code ? <div className="task-id">error: {turn.task_error_code}</div> : null}
            {turn.task_error_detail ? <div className="muted">{turn.task_error_detail}</div> : null}
            <div className="voice-answer">{turn.answer || 'Nothing was said.'}</div>
            <div className="muted">
              Speaker: {turn.speaker}. No audio is produced here, and {turn.spoken_chunks} audio chunk(s) were
              spoken.
            </div>
            {pending.map((action) => (
              <div key={action.action_id}>
                <div className="hashline">
                  {action.tool_id} waits for your approval: {action.action_hash}
                </div>
              </div>
            ))}
          </li>
        </ul>
      ) : null}
    </div>
  );
}
