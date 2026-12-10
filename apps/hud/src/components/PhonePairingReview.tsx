import { useEffect, useRef, useState } from 'react';
import { api, type MobilePairingCode, type MobilePairingReview } from '../api';

const display = (label: string) => label.replace(/[\p{Cc}\p{Cf}]/gu, ' ').slice(0, 100);

export function PhonePairingReview({ enabled }: { enabled: boolean }) {
  const operation = useRef(0);
  const inFlight = useRef(false);
  const [data, setData] = useState<MobilePairingReview | null>(null);
  const [selected, setSelected] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [issued, setIssued] = useState<MobilePairingCode | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    operation.current += 1;
    inFlight.current = false;
    setData(null);
    setSelected('');
    setConfirmation('');
    setIssued(null);
    setBusy(false);
    setNotice('');
    return () => { operation.current += 1; };
  }, [enabled]);

  useEffect(() => {
    if (!issued) return;
    const hide = () => setIssued(null);
    const timer = window.setTimeout(hide, Math.max(0, issued.expires_at * 1000 - Date.now()));
    window.addEventListener('blur', hide);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('blur', hide);
    };
  }, [issued]);

  async function review() {
    if (!enabled || inFlight.current) return;
    const ticket = ++operation.current;
    inFlight.current = true;
    setBusy(true);
    setIssued(null);
    setNotice('');
    setSelected('');
    setConfirmation('');
    try {
      const current = await api.mobilePairingReview();
      if (ticket === operation.current) setData(current);
    } catch {
      if (ticket === operation.current) {
        setData(null);
        setNotice('Could not read the phone pairing requests.');
      }
    } finally { finish(ticket); }
  }

  function finish(ticket: number) {
    if (ticket === operation.current) {
      inFlight.current = false;
      setBusy(false);
    }
  }

  async function approve() {
    if (!enabled || inFlight.current || !data?.can_pair || confirmation.trim() !== selected ||
        !data.requests.some(item => item.request_id === selected && item.expires_at * 1000 > Date.now())) return;
    const ticket = ++operation.current;
    inFlight.current = true;
    setBusy(true);
    setNotice('');
    try {
      const code = await api.approveReadOnlyPhone(selected, confirmation.trim());
      if (ticket !== operation.current) return;
      setData(current => current ? { ...current, requests: current.requests.filter(item => item.request_id !== selected) } : null);
      setSelected('');
      setConfirmation('');
      if (!document.hidden && document.hasFocus() && code.request_id === selected && code.expires_at * 1000 > Date.now()) {
        setIssued(code);
      } else {
        setNotice('A code may have been issued. Do not retry; start a fresh request after expiry.');
      }
    } catch (error) {
      if (ticket === operation.current) {
        setData(null);
        setNotice(error instanceof Error ? error.message + ' Refresh before retrying.'
          : 'Approval could not be confirmed. Refresh before retrying.');
      }
    } finally { finish(ticket); }
  }

  const pending = data?.requests.find(item => item.request_id === selected);
  return <section className="panel block" aria-label="Phone pairing review">
    <h3>Phone pairing</h3>
    <p className="muted">Approve only the request ID shown on your own phone. This grants read-only task status, not PC control.
      This panel does not turn on remote access or create a phone request.</p>
    <button className="btn small" type="button" disabled={!enabled || busy} onClick={() => void review()}>
      Refresh phone requests
    </button>
    {enabled && data && <>
      {data.requests.length ? <ul className="list">
        {data.requests.map(item => <li key={item.request_id}>
          <div><bdi>{display(item.label)}</bdi> · <code>{item.request_id}</code></div>
          <button className="btn small" type="button" disabled={busy || !data.can_pair}
            onClick={() => { setSelected(item.request_id); setConfirmation(''); setIssued(null); }}>
            Review read-only access
          </button>
        </li>)}
      </ul> : <p>No pending read-only phone requests.</p>}
      {pending && <form onSubmit={event => { event.preventDefault(); void approve(); }}>
        <label>Request ID shown on your phone <input value={confirmation} maxLength={128}
          disabled={busy} onChange={event => setConfirmation(event.target.value)} /></label>
        <button className="btn small" type="submit" disabled={busy || confirmation.trim() !== selected}>
          Approve read-only task status
        </button>
      </form>}
      <h4>Recorded devices</h4>
      {data.devices.length ? <ul className="list">{data.devices.map(device => <li key={device.device_id}>
        <bdi>{display(device.label)}</bdi> · {device.active ? 'Active' : 'Inactive'} · {device.scopes.join(', ') || 'No scopes'}
      </li>)}</ul> : <p>No devices recorded.</p>}
    </>}
    {enabled && issued && <div className="notice" role="group" aria-label="Single-use phone pairing code">
      <strong>Enter this once on the selected phone</strong>
      <p><code>{issued.code}</code></p>
      <button className="btn small" type="button" onClick={() => setIssued(null)}>Hide code</button>
    </div>}
    {enabled && notice && <p role="status">{notice}</p>}
  </section>;
}
