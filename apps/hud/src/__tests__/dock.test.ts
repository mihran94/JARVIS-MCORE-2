import { describe, expect, it } from 'vitest';

import { DOCK_BUTTONS, isDockDrawer, nextDrawer, type DockDrawerId } from '../design/dock';

describe('the dock', () => {
  it('is the six round buttons the reference names, in order', () => {
    expect(DOCK_BUTTONS.map((button) => button.label)).toEqual([
      'SETUP',
      'CONTROLS',
      'LOOK',
      'PLUGINS',
      'MEMORY',
      'SCREEN',
    ]);
  });

  it('gives every button a drawer and a title', () => {
    for (const button of DOCK_BUTTONS) {
      expect(button.title.length).toBeGreaterThan(0);
      expect(isDockDrawer(button.id)).toBe(true);
    }
  });

  it('knows a drawer from anything else', () => {
    expect(isDockDrawer('setup')).toBe(true);
    expect(isDockDrawer('nope')).toBe(false);
    expect(isDockDrawer(null)).toBe(false);
    expect(isDockDrawer(7)).toBe(false);
  });

  it('shows one drawer at a time', () => {
    // Pressing another button replaces the open drawer.
    expect(nextDrawer('setup', 'look')).toBe('look');
    expect(nextDrawer(null, 'memory')).toBe('memory');
  });

  it('closes when the open button is pressed again', () => {
    expect(nextDrawer('look', 'look')).toBeNull();
  });

  it('never names two drawers at once', () => {
    let current: DockDrawerId | null = null;
    for (const button of DOCK_BUTTONS) {
      const before = current;
      current = nextDrawer(current, button.id);
      if (current === null) {
        // The open drawer was the one just pressed, and it closed.
        expect(before).toBe(button.id);
      } else {
        // The drawer now open is the one just pressed: it replaced the old one
        // rather than joining it.
        expect(current).toBe(button.id);
        expect(current).not.toBe(before);
      }
    }
  });
});
