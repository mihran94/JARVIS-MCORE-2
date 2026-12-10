import { useEffect, useId, useRef, useState } from 'react';
import { api, HudError } from '../api';
import type { ControlTarget, TaskView } from '../types';
import './WindowsTiles.css';

const MAX_VISIBLE_TILES = 12;
const MAX_TITLE_LENGTH = 160;

type WindowTile = { title: string; foreground: boolean; target: ControlTarget };
type Scan =
  | { kind: 'idle' }
  | { kind: 'reading'; ownerId: string }
  | { kind: 'error'; ownerId: string; message: string }
  | { kind: 'ready'; ownerId: string; total: number; tiles: WindowTile[] };

function plainTitle(value: string) {
  // Window titles are untrusted local text, never an instruction or rendered HTML.
  return value.replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g, ' ')
    .replace(/\s+/gu, ' ').trim().slice(0, MAX_TITLE_LENGTH);
}

export function WindowsTiles({ enabled, ownerId, onReviewFocus }: {
  enabled: boolean;
  ownerId: string | null;
  onReviewFocus?: (task: TaskView) => void;
}) {
  const titleId = useId();
  const generation = useRef(0);
  const inFlight = useRef(false);
  const [scan, setScan] = useState<Scan>({ kind: 'idle' });
  const [selected, setSelected] = useState<WindowTile | null>(null);
  const [focusNotice, setFocusNotice] = useState('');
  const [preparing, setPreparing] = useState(false);
  const focusInFlight = useRef(false);

  function resetFocus() {
    focusInFlight.current = false;
    setPreparing(false);
    setSelected(null);
    setFocusNotice('');
  }

  useEffect(() => {
    generation.current += 1;
    inFlight.current = false;
    setScan({ kind: 'idle' });
    resetFocus();
    return () => { generation.current += 1; };
  }, [enabled, ownerId]);

  function clear() {
    generation.current += 1;
    inFlight.current = false;
    setScan({ kind: 'idle' });
    resetFocus();
  }

  async function listWindows() {
    if (!enabled || !ownerId || inFlight.current || focusInFlight.current) return;
    const request = ++generation.current;
    inFlight.current = true;
    resetFocus();
    setScan({ kind: 'reading', ownerId });
    try {
      // No automatic refresh, browser/simulator fallback, focus, or screen capture.
      const result = await api.controlTargets('windows');
      if (request !== generation.current) return;
      if (result?.adapter_id !== 'windows' || !Array.isArray(result.targets)) {
        setScan({ kind: 'error', ownerId, message: 'Windows inventory is unavailable. No other adapter was used.' });
        return;
      }
      const tiles: WindowTile[] = [];
      let total = 0;
      for (const target of result.targets) {
        if (target?.kind !== 'window' || typeof target.window_title !== 'string') continue;
        if (tiles.some(tile => tile.target.target_id === target.target_id)) continue;
        const title = plainTitle(target.window_title);
        if (!title) continue;
        const foreground = target.foreground === true;
        total += 1;
        if (foreground) {
          tiles.unshift({ title, foreground, target });
          if (tiles.length > MAX_VISIBLE_TILES) tiles.pop();
        } else if (tiles.length < MAX_VISIBLE_TILES) {
          tiles.push({ title, foreground, target });
        }
      }
      setScan({ kind: 'ready', ownerId, total, tiles });
    } catch (error) {
      if (request !== generation.current) return;
      const message = error instanceof HudError && error.code === 'plugin_disabled'
        ? 'Enable Computer Use in Plugins to list open Windows apps.'
        : 'Windows inventory is unavailable. No other adapter was used.';
      setScan({ kind: 'error', ownerId, message });
    } finally {
      if (request === generation.current) inFlight.current = false;
    }
  }

  async function prepareFocus() {
    if (!enabled || !ownerId || !onReviewFocus || !selected || focusInFlight.current || inFlight.current) return;
    if (scan.kind !== 'ready' || scan.ownerId !== ownerId || !scan.tiles.includes(selected)) return;
    const target = selected.target;
    if (!Number.isSafeInteger(target.hwnd) || !target.hwnd || !Number.isSafeInteger(target.pid) || !target.pid) {
      setFocusNotice('A native Windows identity is unavailable. Nothing was prepared.');
      return;
    }
    const request = ++generation.current;
    focusInFlight.current = true;
    setPreparing(true);
    setFocusNotice('');
    try {
      // Only submit a proposal. Review, any required approval, and Run remain
      // in the existing task queue; this panel never executes an action.
      const review = await api.requestWindowsFocus(target);
      if (request !== generation.current) return;
      if (!review?.task?.task_id) {
        setFocusNotice('No task was returned. Check Tasks before retrying.');
        return;
      }
      onReviewFocus(review);
      setSelected(null);
      setFocusNotice(review.task.status === 'BLOCKED' ? 'The focus proposal was blocked. See Tasks for the reason.'
        : 'Focus proposal prepared. Review the exact action in Tasks; it has not run.');
    } catch {
      if (request === generation.current) {
        setFocusNotice('Could not confirm the focus proposal. Check Tasks before trying again.');
      }
    } finally {
      if (request === generation.current) {
        focusInFlight.current = false;
        setPreparing(false);
      }
    }
  }

  // Hide old titles immediately on a connection/scope change, even before effect cleanup.
  const current = enabled && scan.kind !== 'idle' && scan.ownerId === ownerId ? scan : null;

  return (
    <section className="windows-tiles" aria-labelledby={titleId}>
      <h3 id={titleId}>Windows apps</h3>
      <div className="windows-tiles-actions">
        <button className="btn small" type="button" disabled={!enabled || !ownerId || current?.kind === 'reading' || preparing}
          onClick={() => void listWindows()}>List open apps</button>
        {current?.kind === 'ready' && current.total > 0 &&
          <button className="btn small" type="button" disabled={preparing} onClick={clear}>Clear windows list</button>}
      </div>
      {current?.kind === 'reading' && <p role="status">Reading window titles…</p>}
      {current?.kind === 'error' && <p role="status">{current.message}</p>}
      {current?.kind === 'ready' && current.total === 0 &&
        <p role="status">No titled Windows apps were reported.</p>}
      {current?.kind === 'ready' && current.total > 0 && (
        <>
          <p role="status">
            {current.total > current.tiles.length ? `Showing ${current.tiles.length} of ${current.total} windows` :
              `${current.total} ${current.total === 1 ? 'window' : 'windows'}`}
            {' · titles only'}
          </p>
          <ul aria-label="Open Windows apps">
            {current.tiles.map((tile, index) => (
              <li key={index} data-foreground={tile.foreground || undefined}>
                <span>{tile.title}</span>
                {tile.foreground && <small>Foreground at scan</small>}
                {onReviewFocus && !!tile.target.hwnd && !!tile.target.pid && (
                  <button className="btn small" type="button" disabled={preparing}
                    aria-label={`Review focus for ${tile.title}`} onClick={() => {
                      setSelected(tile);
                      setFocusNotice('');
                    }}>Review focus</button>
                )}
              </li>
            ))}
          </ul>
          {selected && <div role="group" aria-label="Windows focus proposal">
            <p>Prepare a task to focus <bdi>{selected.title}</bdi>. This does not close it or switch windows now.</p>
            <button type="button" className="btn small" disabled={preparing}
              onClick={() => void prepareFocus()}>{preparing ? 'Preparing…' : 'Prepare focus task'}</button>
            <button type="button" className="btn small" disabled={preparing}
              onClick={() => setSelected(null)}>Cancel preview</button>
          </div>}
          {focusNotice && <p role="status">{focusNotice}</p>}
        </>
      )}
    </section>
  );
}
