import { describe, expect, it } from 'vitest';
import { agentDirectory, parseAgentRoute } from '../agentRoutes';

describe('Main Agent handoff routing', () => {
  it('lists only the registered specialist routes', () => {
    expect(parseAgentRoute('Hi Jarvis, show my agents.')).toEqual({ kind: 'directory' });
    expect(agentDirectory()).toContain('/agent browser <query>');
    expect(agentDirectory()).toContain('/agent editing');
    expect(parseAgentRoute('/agent phone')).toMatchObject({ kind: 'handoff', role: 'phone' });
  });

  it('reuses the existing reviewed workflows with original argument data', () => {
    expect(parseAgentRoute('/agent browser JARVIS + CapCut')).toMatchObject({
      kind: 'handoff', role: 'browser', workflow: '/search JARVIS + CapCut',
    });
    expect(parseAgentRoute('ask the agent coding Compare NVIDIA and MiniMax')).toMatchObject({
      kind: 'handoff', role: 'coding', workflow: '/code Compare NVIDIA and MiniMax',
    });
    expect(parseAgentRoute('/agent diagnostics')).toMatchObject({ workflow: '/agent-check' });
    expect(parseAgentRoute('/agent editing')).toMatchObject({ workflow: '/check-capcut' });
  });

  it('does not interpret unsupported roles or extra command text', () => {
    expect(parseAgentRoute('/agent arbitrary run it')).toMatchObject({ kind: 'unknown' });
    expect(parseAgentRoute('/agent constructor')).toMatchObject({ kind: 'unknown' });
    expect(parseAgentRoute('/agent coding')).toMatchObject({ kind: 'unknown' });
    expect(parseAgentRoute('/agent windows close all')).toMatchObject({ kind: 'unknown' });
    expect(parseAgentRoute('Please tell me what an agent does')).toBeNull();
  });
});
