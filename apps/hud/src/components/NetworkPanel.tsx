import { useEffect, useState } from 'react';
import type { NetworkTotals } from '../types';

type Rate = { down: number; up: number };
type History = { baseline: NetworkTotals | null; rates: Rate[] };
const EMPTY: History = { baseline: null, rates: [] };

export function nextNetworkSample(current: History, sample: NetworkTotals | null): History {
  if (!sample || ![sample.received_bytes, sample.sent_bytes].every(n => Number.isSafeInteger(n) && n >= 0)
      || !Number.isFinite(sample.sampled_at)) return EMPTY;
  const previous = current.baseline;
  if (!previous) return { baseline: sample, rates: [] };
  const elapsed = sample.sampled_at - previous.sampled_at;
  if (elapsed === 0) return current;
  const down = sample.received_bytes - previous.received_bytes;
  const up = sample.sent_bytes - previous.sent_bytes;
  if (elapsed < 0 || elapsed > 20 || down < 0 || up < 0) return { baseline: sample, rates: [] };
  return { baseline: sample, rates: [...current.rates.slice(-29), { down: down / elapsed, up: up / elapsed }] };
}

function formatRate(rate: number) {
  const scale = rate >= 1048576 ? 1048576 : rate >= 1024 ? 1024 : 1;
  const unit = scale === 1048576 ? 'MiB/s' : scale === 1024 ? 'KiB/s' : 'B/s';
  return `${(rate / scale).toFixed(scale === 1 ? 0 : 1)} ${unit}`;
}

export function NetworkPanel({ sample }: { sample: NetworkTotals | null }) {
  const [history, setHistory] = useState<History>(EMPTY);
  useEffect(() => setHistory(previous => nextNetworkSample(previous, sample)), [sample]);
  const latest = sample ? history.rates.at(-1) : undefined;
  const ceiling = Math.max(1024, ...history.rates.flatMap(rate => [rate.down, rate.up]));
  const line = (key: keyof Rate) => history.rates.map((rate, index) =>
    `${(30 - history.rates.length + index) * 8},${38 - 36 * rate[key] / ceiling}`,
  ).join(' ');
  return (
    <section className="panel dashboard-summary hud-network" data-hud-side="left" aria-labelledby="mark-network">
      <h2 id="mark-network">Network</h2>
      <dl className="mark-status-list">
        <div><dt>Download</dt><dd>{latest ? formatRate(latest.down) : '—'}</dd></div>
        <div><dt>Upload</dt><dd>{latest ? formatRate(latest.up) : '—'}</dd></div>
      </dl>
      {latest && history.rates.length > 1 ? (
        <svg className="hud-network-chart" viewBox="0 0 232 40" preserveAspectRatio="none" aria-hidden="true">
          <polyline className="hud-network-down" points={line('down')} />
          <polyline className="hud-network-up" points={line('up')} />
        </svg>
      ) : <p className="muted">{!sample ? 'Local counters unavailable' : !latest ? 'Measuring local traffic…' : 'Collecting graph history…'}</p>}
    </section>
  );
}
