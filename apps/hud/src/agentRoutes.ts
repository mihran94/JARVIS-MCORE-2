/** Deterministic role routing over existing, owner-reviewed workflows. */
const ROLES = {
  diagnostics: { label: 'Diagnostics & Workspace', command: '/agent diagnostics', scope: 'Read-only PC and workspace check.' },
  windows: { label: 'Windows', command: '/agent windows', scope: 'Open the Computer Use review panel without controlling an app.' },
  browser: { label: 'Browser', command: '/agent browser <query>', scope: 'Preview an exact public search query and destination.' },
  coding: { label: 'Coding', command: '/agent coding <request>', scope: 'Preview a prompt for the selected provider. Sending is separate.' },
  editing: { label: 'Editing', command: '/agent editing', scope: 'Read-only check of the configured CapCut draft.' },
  phone: { label: 'Phone', command: '/agent phone', scope: 'Open owner review for existing phone pairing requests.' },
} as const;

export type AgentRole = keyof typeof ROLES;
export type AgentRoute =
  | { kind: 'directory' }
  | { kind: 'unknown'; message: string }
  | { kind: 'handoff'; role: AgentRole; label: string; workflow: string };

export function agentDirectory(): string {
  return ['Main Agent can route these tasks:',
    ...Object.values(ROLES).map(role => `${role.label} · ${role.command} · ${role.scope}`),
    'A role does not grant permission, switch providers, or run unreviewed changes.'].join('\n');
}

export function parseAgentRoute(text: string): AgentRoute | null {
  const spoken = text.trim().replace(/^(?:(?:hey|hi)\s+jarvis|ஹே\s+ஜார்விஸ்)(?:[\s,!:]+|$)/iu, '').trim();
  if (/^(?:\/agents|show (?:my )?agents)[.!?]?$/iu.test(spoken)) return { kind: 'directory' };

  const match = /^(?:\/agent|(?:ask|use) (?:the )?agent)(?:\s+([^\s]+)(?:\s+([\s\S]*))?)?$/iu.exec(spoken);
  if (!match) return null;
  const role = match[1]?.toLowerCase();
  if (!role || !Object.hasOwn(ROLES, role)) {
    return { kind: 'unknown', message: 'Choose a supported role from /agents. No task was sent.' };
  }
  const id = role as AgentRole;
  const payload = (match[2] ?? '').trim();
  if ((id === 'browser' || id === 'coding') && !payload) {
    return { kind: 'unknown', message: `Enter ${ROLES[id].command}. Nothing was sent.` };
  }
  if (id !== 'browser' && id !== 'coding' && payload) {
    return { kind: 'unknown', message: `Use ${ROLES[id].command} without extra instructions. Nothing was run.` };
  }
  const workflow = id === 'diagnostics' ? '/agent-check'
    : id === 'browser' ? '/search ' + payload
    : id === 'coding' ? '/code ' + payload
    : id === 'editing' ? '/check-capcut' : '';
  return { kind: 'handoff', role: id, label: ROLES[id].label, workflow };
}
