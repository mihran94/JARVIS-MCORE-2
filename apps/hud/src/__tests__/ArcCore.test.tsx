import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ArcCore } from '../components/ArcCore';

describe('the Arc Core', () => {
  it('draws the bearing scale with the degrees written on it', () => {
    const { container } = render(<ArcCore state="idle" cpu={10} memory={20} />);
    expect(container.querySelectorAll('.arc-core-bearing-tick').length).toBeGreaterThanOrEqual(70);
    expect(container.querySelectorAll('.arc-core-degree')).toHaveLength(8);
    expect(screen.getByText('270')).toBeInTheDocument();
  });

  it('draws the segmented ring, the radar sweep, the orbits and the broken rings', () => {
    const { container } = render(<ArcCore state="idle" cpu={10} memory={20} />);
    expect(container.querySelectorAll('.arc-core-segment').length).toBe(60);
    expect(container.querySelector('.arc-core-highlight')).not.toBeNull();
    expect(container.querySelector('.arc-core-radar-wedge')).not.toBeNull();
    expect(container.querySelectorAll('.arc-core-orbit')).toHaveLength(2);
    expect(container.querySelectorAll('.arc-core-broken-ring')).toHaveLength(3);
  });

  it('shows the CPU on the left and the memory on the right, with their figures inside', () => {
    const { container } = render(<ArcCore state="idle" cpu={37} memory={63} />);
    const loads = container.querySelectorAll('.arc-core-arc.load');
    expect(loads).toHaveLength(2);
    expect(loads[0]).toHaveAttribute('data-load', 'cpu');
    expect(loads[1]).toHaveAttribute('data-load', 'memory');
    const figures = Array.from(container.querySelectorAll('.arc-core-value')).map((node) => node.textContent);
    expect(figures).toEqual(['37%', '63%']);
  });

  it('lights no arc when the machine has not been read', () => {
    const { container } = render(<ArcCore state="idle" cpu={null} memory={null} />);
    expect(container.querySelectorAll('.arc-core-arc.load')).toHaveLength(0);
    expect(container.querySelectorAll('.arc-core-value')[0]).toHaveTextContent('N/A');
  });

  it('writes the name in the gap below the core', () => {
    render(<ArcCore state="thinking" cpu={1} memory={2} />);
    expect(screen.getByText('M-CORE')).toBeInTheDocument();
    // The state is announced once, by the core, and not written twice.
    expect(screen.queryByText('THINKING')).toBeNull();
  });

  it('keeps the voice line green while it listens and amber while JARVIS speaks', () => {
    const { container, rerender } = render(
      <ArcCore state="listening" cpu={1} memory={2} voicePhase="listening" />,
    );
    expect(container.querySelector('.arc-core-voice')).toHaveAttribute('data-phase', 'listening');
    rerender(<ArcCore state="speaking" cpu={1} memory={2} voicePhase="speaking" />);
    expect(container.querySelector('.arc-core-voice')).toHaveAttribute('data-phase', 'speaking');
    rerender(<ArcCore state="idle" cpu={1} memory={2} voicePhase={null} />);
    expect(container.querySelector('.arc-core-voice')).toHaveAttribute('data-phase', 'idle');
  });

  it('names its readings for anyone who cannot see them', () => {
    render(<ArcCore state="idle" cpu={12} memory={34} />);
    expect(screen.getByRole('img', { name: 'Core: idle. CPU 12%, memory 34%.' })).toBeInTheDocument();
  });
});
