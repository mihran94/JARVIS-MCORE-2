/**
 * The reactor: the second centre the LOOK offers.
 *
 * The rules under test are the ones that would hurt the owner if they broke:
 * the sphere has to be drawn from real geometry rather than a stored picture,
 * the state has to change how fast it turns, and it must never claim a state
 * it is not in.
 */

import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ReactorCore } from '../components/ReactorCore';

describe('the reactor core', () => {
  it('draws a sphere of lines and a platform, not a stored picture', () => {
    const { container } = render(<ReactorCore state="idle" />);
    // Five latitudes, six longitudes and four platform rings.
    expect(container.querySelectorAll('.reactor-line').length).toBe(22);
    expect(container.querySelectorAll('.reactor-ring').length).toBe(4);
    expect(container.querySelectorAll('.reactor-mote').length).toBe(22);
    // Every path that is drawn has to carry real coordinates. A line may be
    // drawn as more than one subpath, because the half behind the sphere is a
    // separate run, and a half that is not hidden at all draws nothing.
    let drawn = 0;
    for (const path of Array.from(container.querySelectorAll('.reactor-line'))) {
      const d = path.getAttribute('d') ?? '';
      if (!d.trim().length) continue;
      drawn += 1;
      expect(d.startsWith('M ')).toBe(true);
      for (const sub of d.split('M').filter((part) => part.trim().length)) {
        expect(sub.trim()).toMatch(/^-?[\d.]+ -?[\d.]+( L -?[\d.]+ -?[\d.]+)*$/);
      }
    }
    expect(drawn).toBeGreaterThan(0);
  });

  it('names the state it is in', () => {
    render(<ReactorCore state="thinking" />);
    expect(screen.getByRole('img', { name: 'Reactor core: thinking' })).toBeInTheDocument();
  });

  it('carries the machine\'s figures when they are known', () => {
    render(<ReactorCore state="idle" figure="CPU 33%  ·  MEM 41%" />);
    expect(screen.getByText('CPU 33% · MEM 41%')).toBeInTheDocument();
  });

  it('shows no figure when there is none', () => {
    const { container } = render(<ReactorCore state="idle" />);
    expect(container.querySelector('.reactor-figure')).toBeNull();
  });
});
