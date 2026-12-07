import { useId, useState } from 'react';

import { LocalCamera } from './LocalCamera';

export function LocalDevices({ enabled, workspace = false }: { enabled: boolean; workspace?: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const controlsId = useId();
  const visible = workspace || expanded;

  return (
    <section className="local-devices" aria-label="Local devices">
      <h2>
        {workspace ? 'Local devices' : (
          <button type="button" className="device-toggle" aria-expanded={expanded}
            aria-controls={controlsId} onClick={() => setExpanded(!expanded)}>
            Local devices
          </button>
        )}
      </h2>
      <div id={controlsId} hidden={!visible}>
        <div className="device-grid">
          <LocalCamera enabled={enabled && visible} />
        </div>
        {!workspace && <details className="disclosure">
          <summary>Unavailable controls</summary>
          <div className="inactive-controls">
            <button type="button" className="btn" disabled>Live voice: off</button>
            <button type="button" className="btn" disabled>Stop speaking: not configured</button>
          </div>
        </details>}
      </div>
    </section>
  );
}
