import { fireEvent, render, screen, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

import { LookSettings } from '../components/LookSettings';
import { DEFAULT_LOOK, lookColours, readLook } from '../design/look';
import { COLOR, contrastRatio } from '../design/tokens';

it('applies all seven M-CORE swatches through the existing LOOK preference', () => {
  const change = vi.fn();
  render(<LookSettings look={DEFAULT_LOOK} prefersReducedMotion={false} onChange={change} />);
  const group = within(screen.getByRole('group', { name: 'M-CORE accents' }));
  const accents = [
    ['Ion Blue', '#6bbaff'], ['Arctic Mist', '#b6e4f0'], ['Pulse Mint', '#64ecc2'],
    ['Signal Amber', '#f4cc72'], ['Solar Rose', '#ff8eaa'], ['Orbit Lilac', '#c19aff'],
    ['Lunar Silver', '#d2dce8'],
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
