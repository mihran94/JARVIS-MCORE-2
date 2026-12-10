import { fireEvent, render, screen, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import { LookSettings } from '../components/LookSettings';
import { DEFAULT_LOOK, lookColours, readLook } from '../design/look';
import { COLOR, contrastRatio } from '../design/tokens';

it('applies all seven original Mark swatches through the existing LOOK preference', () => {
  const change = vi.fn();
  render(<LookSettings look={DEFAULT_LOOK} prefersReducedMotion={false} onChange={change} />);
  const group = within(screen.getByRole('group', { name: 'Mark 58 accents' }));
  const accents = [
    ['Cyan', '#00d4ff'], ['Ice', '#8fe3ff'], ['Emerald', '#00ffa3'], ['Gold', '#ffc233'],
    ['Crimson', '#ff3b5c'], ['Violet', '#a879ff'], ['White', '#d8e6ee'],
  ];
  for (const [label, colour] of accents) {
    const button = group.getByRole('button', { name: label });
    expect(button).toBeEnabled();
    fireEvent.click(button);
    const saved = readLook(JSON.stringify(change.mock.lastCall?.[0]));
    expect(lookColours(saved).accent).toBe(colour);
    expect(contrastRatio(colour, COLOR.bgSurface)).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio(colour, COLOR.bgBase)).toBeGreaterThanOrEqual(4.5);
  }
  expect(change).toHaveBeenCalledTimes(7);
});
