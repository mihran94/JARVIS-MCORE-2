/**
 * The dock: the window's foot.
 *
 * A row of round buttons — SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN —
 * instead of buttons in the header. Clicking one opens a drawer upward over
 * that button, and only one drawer is ever open: the dock is the window's one
 * pop-up, so a second click replaces the first rather than stacking on it.
 *
 * The rule is kept here, away from the drawing, so "one pop-up at a time" can
 * be tested without a browser.
 */

/** The drawers the dock can open. */
export type DockDrawerId = 'setup' | 'controls' | 'look' | 'plugins' | 'memory' | 'screen';

export interface DockButton {
  id: DockDrawerId;
  /** The word under the button. */
  label: string;
  /** The sentence the button's title carries. */
  title: string;
}

export const DOCK_BUTTONS: readonly DockButton[] = [
  { id: 'setup', label: 'SETUP', title: 'Setup: providers, voice and the workspace' },
  { id: 'controls', label: 'CONTROLS', title: 'Controls: the desktop and the browser' },
  { id: 'look', label: 'LOOK', title: 'Look: colour, panels, background and motion' },
  { id: 'plugins', label: 'PLUGINS', title: 'Plugins: what this build can reach' },
  { id: 'memory', label: 'MEMORY', title: 'Memory: the private notes kept on this PC' },
  { id: 'screen', label: 'SCREEN', title: 'Screen: the view, the panels and the window' },
];

/** Whether the given id is one of the dock's drawers. */
export function isDockDrawer(value: unknown): value is DockDrawerId {
  return typeof value === 'string' && DOCK_BUTTONS.some((button) => button.id === value);
}

/**
 * Which drawer the dock shows after a button is pressed.
 *
 * Pressing the open button closes it; pressing another one replaces it. There
 * is never a second drawer on screen.
 */
export function nextDrawer(current: DockDrawerId | null, requested: DockDrawerId): DockDrawerId | null {
  return current === requested ? null : requested;
}
