"""Static companion UI; the existing mobile router remains the authority."""

from __future__ import annotations

import base64
import hashlib

_STYLE = """html{color-scheme:dark;font:100% system-ui;background:#0a101a;color:#ecf5ff}
main{max-width:38rem;margin:auto;padding:1.5rem}
section{margin:1rem 0;padding:1.2rem;border:1px solid #425974;border-radius:1rem;background:#111e2e}
h1,h2{margin:.25rem 0 .75rem}p,li{line-height:1.6;overflow-wrap:anywhere}button,input{font:inherit;
box-sizing:border-box;min-height:44px;border-radius:.45rem;padding:.45rem .7rem;border:1px solid #8da7c3}
input{display:block;width:100%;margin:.5rem 0;background:#0a101a;color:inherit}
button{color:#081520;background:#a5e3fc;margin:.4rem .3rem .4rem 0}button:disabled{opacity:.55}
:focus-visible{outline:2px solid #ffd47e;outline-offset:3px}code{overflow-wrap:anywhere;user-select:all}
[hidden]{display:none}"""

_SCRIPT = """'use strict';
const byId = id => document.getElementById(id);
const say = text => { byId('status').textContent = text; };
const endpoints = {
  request: ['pair/request', 'POST'],
  complete: ['pair/complete', 'POST'],
  tasks: ['tasks', 'GET'],
};
const secure = window.isSecureContext &&
  (location.protocol === 'https:' ||
    ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname));
let requestId = '', credential, expiry, generation = 0, pending;
function clearSession() {
  generation++;
  pending?.abort();
  pending = undefined;
  clearTimeout(expiry);
  credential = undefined;
  requestId = '';
  byId('pair-id').textContent = '';
  byId('code').value = '';
  byId('tasks').replaceChildren();
  byId('complete').hidden = byId('task-panel').hidden = true;
  byId('request').hidden = !secure;
  busy(false);
}
function busy(value) {
  document.querySelectorAll('button[data-action]').forEach(button => { button.disabled = value; });
}
async function call(action, body, headers = {}) {
  const [path, method] = endpoints[action];
  const target = new URL(path, location.href);
  if (!secure || target.origin !== location.origin) throw new Error();
  const controller = new AbortController();
  pending = controller;
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch(target, {
      method, credentials: 'omit', cache: 'no-store', redirect: 'error',
      referrerPolicy: 'no-referrer', signal: controller.signal,
      headers: body ? { 'Content-Type': 'application/json' } : headers,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) throw response.status;
    return await response.json();
  } finally {
    clearTimeout(timer);
    if (pending === controller) pending = undefined;
  }
}
function handle(element, event, task, failure) {
  byId(element).addEventListener(event, async e => {
    e.preventDefault();
    if (pending || !secure) return;
    const ticket = generation;
    busy(true);
    try { await task(ticket); }
    catch (error) { if (ticket === generation) failure(error); }
    finally { if (ticket === generation) busy(false); }
  });
}
handle('request', 'submit', async ticket => {
  const label = byId('label').value.trim();
  if (!label) return;
  const result = await call('request', {label, scopes: ['read:tasks']});
  if (ticket !== generation) return;
  if (typeof result.request_id !== 'string' || !result.request_id ||
      !Number.isFinite(result.expires_at) || result.expires_at * 1000 <= Date.now()) throw new Error();
  requestId = result.request_id;
  byId('pair-id').textContent = requestId;
  byId('request').hidden = true;
  byId('complete').hidden = false;
  expiry = setTimeout(() => { clearSession(); say('Pairing request expired. Start a new request.'); },
    result.expires_at * 1000 - Date.now());
  say('On the PC, approve this exact request ID in Settings → Workspace → Phone.');
}, () => say('Could not confirm the request. Check the PC before starting a new one.'));
handle('complete', 'submit', async ticket => {
  const code = byId('code').value.trim();
  byId('code').value = '';
  if (!requestId || !code) return;
  const result = await call('complete', {request_id: requestId, code});
  if (ticket !== generation) return;
  if (!result.device_id || !result.device_token || !Array.isArray(result.scopes) ||
      result.scopes.length !== 1 || result.scopes[0] !== 'read:tasks' ||
      !Number.isFinite(result.expires_at) || result.expires_at * 1000 <= Date.now()) throw new Error();
  credential = { 'X-Jarvis-Device-Id': result.device_id, 'X-Jarvis-Device-Token': result.device_token };
  clearTimeout(expiry);
  expiry = setTimeout(() => { clearSession(); say('Read-only session expired. Pair again to view tasks.'); },
    result.expires_at * 1000 - Date.now());
  requestId = '';
  byId('pair-id').textContent = '';
  byId('complete').hidden = true;
  byId('task-panel').hidden = false;
  say('Paired for read-only access. Select Refresh tasks.');
}, () => say('Could not confirm pairing. Check your code and its expiry, or start a fresh request.'));
handle('refresh', 'click', async ticket => {
  byId('tasks').replaceChildren();
  if (!credential) return;
  const result = await call('tasks', undefined, credential);
  if (ticket !== generation) return;
  if (!Array.isArray(result.tasks)) throw new Error();
  for (const row of result.tasks.slice(0, 30)) {
    if (!row || typeof row.status !== 'string') continue;
    const item = document.createElement('li');
    const id = typeof row.task_id === 'string' ? row.task_id.slice(0, 96) : 'Task';
    item.textContent = id + ' · ' + row.status.slice(0, 48);
    byId('tasks').append(item);
  }
  say(byId('tasks').childElementCount ? 'Task statuses updated.' : 'No tasks to show.');
}, error => {
  if (error === 401 || error === 403) {
    clearSession();
    say('Read-only access ended or was revoked. Pair again to view tasks.');
  } else say('Could not refresh task statuses.');
});
byId('reset').addEventListener('click', () => { clearSession(); say('Session cleared on this device.'); });
window.addEventListener('pagehide', clearSession);
if (secure) { clearSession(); say('Start a pairing request when you are ready.'); }
"""


def _digest(value: str) -> str:
    return base64.b64encode(hashlib.sha256(value.encode()).digest()).decode('ascii')


CSP = (
    "default-src 'none'; "
    f"script-src 'sha256-{_digest(_SCRIPT)}'; style-src 'sha256-{_digest(_STYLE)}'; "
    "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)

# The page is intentionally independent of the desktop HUD build and makes no requests at load.
HTML = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JARVIS M-CORE Phone Companion</title><style>{_STYLE}</style></head>
<body><main><h1>JARVIS M-CORE</h1><p>Phone Companion · Read-only task status</p>
<p>The desktop must approve pairing. Remote access is off by default. This page cannot control your PC.</p>
<p id="status" role="status">A secure connection to JARVIS is required.</p>
<form id="request" hidden><section><h2>Request pairing</h2>
<label>Device label<input id="label" required maxlength="60" autocomplete="off"></label>
<button data-action>Request read-only access</button></section></form>
<form id="complete" hidden autocomplete="off"><section><h2>Complete pairing</h2>
<p>Request ID: <code id="pair-id"></code></p>
<label>Single-use code shown on the PC<input id="code" type="password" maxlength="128"
 required autocomplete="off" autocapitalize="off" spellcheck="false"></label>
<button data-action>Pair this device</button></section></form>
<section id="task-panel" hidden><h2>Recent tasks</h2>
<button id="refresh" type="button" data-action>Refresh tasks</button><ul id="tasks"></ul></section>
<button id="reset" type="button">Clear this session</button>
</main><script>{_SCRIPT}</script></body></html>"""
