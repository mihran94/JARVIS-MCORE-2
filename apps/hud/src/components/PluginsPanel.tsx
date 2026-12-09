import { useEffect, useState } from 'react';

import { api } from '../api';
import type { BuiltInPlugin } from '../types';
import { DotHandoffPanel } from './DotHandoffPanel';

export function PluginsPanel({ stopped, onOpenComputerUse }: {
  stopped: boolean;
  onOpenComputerUse: () => void;
}) {
  const [plugins, setPlugins] = useState<BuiltInPlugin[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(true);
  const [dotOpen, setDotOpen] = useState(false);
  useEffect(() => {
    let current = true;
    void api.plugins().then(({ plugins }) => { if (current) setPlugins(plugins); })
      .catch(() => { if (current) setError('The plugin list is unavailable.'); })
      .finally(() => { if (current) setBusy(false); });
    return () => { current = false; };
  }, []);

  async function change(plugin: BuiltInPlugin) {
    if (plugin.id === 'dot-handoff' && plugin.enabled) setDotOpen(false);
    setBusy(true);
    setError('');
    try {
      const updated = await api.setPlugin(plugin.id, !plugin.enabled);
      setPlugins(updated.plugins);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not change plugin state.');
      // A failure can occur after control is stopped. Use the backend's state.
      try { setPlugins((await api.plugins()).plugins); } catch { setPlugins([]); }
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="Built-in plugins">
      <h3>Plugins</h3>
      <p className="muted">Built-in tools only. Enabling a plugin does not approve any action.</p>
      {busy && <p role="status">Checking plugins…</p>}
      {error && <p role="alert">{error}</p>}
      {plugins.map((plugin) => (
        <article className="provider-row" key={plugin.id}>
          <h4>{plugin.name} <span className="muted">· {plugin.enabled ? 'Enabled' : 'Disabled'}</span></h4>
          <p>{plugin.description}</p>
          {plugin.id === 'computer-use' && <p className="muted">Disabling ends the control session and cancels pending control tasks. Work already underway may need checking.</p>}
          {plugin.id === 'dot-handoff' && <p className="muted">Manual copy and paste only. No account connection or automatic sending.</p>}
          <div className="btn-row">
            {plugin.id === 'computer-use' && <button type="button" className="btn"
              disabled={busy || stopped || !plugin.enabled} onClick={onOpenComputerUse}>Open Computer Use</button>}
            {plugin.id === 'dot-handoff' && <button type="button" className="btn"
              disabled={busy || stopped || !plugin.enabled} aria-expanded={dotOpen}
              onClick={() => setDotOpen(open => !open)}>{dotOpen ? 'Close Dot Handoff' : 'Open Dot Handoff'}</button>}
            <button type="button" className="btn" disabled={busy || (stopped && !plugin.enabled)}
              onClick={() => void change(plugin)}>{plugin.enabled ? 'Disable' : 'Enable'} {plugin.name}</button>
          </div>
          {plugin.id === 'dot-handoff' && plugin.enabled && dotOpen && <DotHandoffPanel stopped={stopped} />}
        </article>
      ))}
    </section>
  );
}
