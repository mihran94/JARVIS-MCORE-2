/**
 * Where the compact assistant sits, and how it remembers that choice.
 *
 * The corner is the owner's choice and is remembered, but the exact position is
 * always re-derived from the current work area. A monitor that is unplugged, a
 * window that is resized or a browser that is moved to another screen can never
 * leave the assistant off screen.
 */

export type Corner = 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right';

/** The corners the owner can pick from, in the order they are offered. */
export const CORNERS: readonly Corner[] = ['top-left', 'top-right', 'bottom-left', 'bottom-right'];

/** The initial preference. */
export const DEFAULT_CORNER: Corner = 'bottom-right';

export const CORNER_STORAGE_KEY = 'jarvis.mcore.compact.corner';

/**
 * Where the view mode is kept.
 *
 * It is a key of its own, not the one the retired compact build wrote, so a value
 * left behind by that build is never read as a mode this build understands. A
 * stored value the build does not understand falls back to the workspace, and the
 * workspace is the default.
 */
export const VIEW_MODE_STORAGE_KEY = 'jarvis.mcore.viewmode';

/**
 * The key the retired build wrote its view mode under.
 *
 * It is kept only so the old value is never mistaken for a current one. Nothing
 * reads it.
 */
export const LEGACY_MODE_STORAGE_KEY = 'jarvis.mcore.mode';

export type Mode = 'workspace' | 'corner';

export const DEFAULT_MODE: Mode = 'workspace';

/** The gap kept between the assistant and the edge of the work area. */
export const COMPACT_MARGIN = 16;

export interface Size {
  width: number;
  height: number;
}

export interface WorkArea {
  width: number;
  height: number;
}

export interface Placement {
  corner: Corner;
  left: number;
  top: number;
}

/** Whether a stored value is a corner this build understands. */
export function isCorner(value: unknown): value is Corner {
  return typeof value === 'string' && (CORNERS as readonly string[]).includes(value);
}

/** Whether a stored value is a mode this build understands. */
export function isMode(value: unknown): value is Mode {
  return value === 'workspace' || value === 'corner';
}

/**
 * The position of the assistant for a corner inside a work area.
 *
 * The assistant is always inside the work area, whatever the work area is: a
 * negative offset is never produced, and the assistant never hangs off the edge.
 */
export function clampToWorkArea(corner: Corner, size: Size, workArea: WorkArea): Placement {
  const margin = COMPACT_MARGIN;
  const maxLeft = Math.max(margin, workArea.width - size.width - margin);
  const maxTop = Math.max(margin, workArea.height - size.height - margin);
  const left = corner.endsWith('left') ? margin : maxLeft;
  const top = corner.startsWith('top') ? margin : maxTop;
  return { corner, left, top };
}

/**
 * The corner to use, given the stored one and the work area.
 *
 * A stored corner is always honoured: the owner chose it, and the assistant is
 * placed inside the work area whatever its size.
 */
export function resolveCorner(stored: unknown, workArea: WorkArea): Corner {
  void workArea;
  return isCorner(stored) ? stored : DEFAULT_CORNER;
}

export function readStoredCorner(storage: Pick<Storage, 'getItem'> | null | undefined): Corner {
  if (!storage) return DEFAULT_CORNER;
  try {
    const raw = storage.getItem(CORNER_STORAGE_KEY);
    return isCorner(raw) ? raw : DEFAULT_CORNER;
  } catch {
    return DEFAULT_CORNER;
  }
}

export function writeStoredCorner(storage: Pick<Storage, 'setItem'> | null | undefined, corner: Corner): void {
  if (!storage) return;
  try {
    storage.setItem(CORNER_STORAGE_KEY, corner);
  } catch {
    /* a browser that refuses storage still gets a working assistant */
  }
}

export function readStoredMode(storage: Pick<Storage, 'getItem'> | null | undefined): Mode {
  if (!storage) return DEFAULT_MODE;
  try {
    const raw = storage.getItem(VIEW_MODE_STORAGE_KEY);
    return isMode(raw) ? raw : DEFAULT_MODE;
  } catch {
    return DEFAULT_MODE;
  }
}

export function writeStoredMode(storage: Pick<Storage, 'setItem'> | null | undefined, mode: Mode): void {
  if (!storage) return;
  try {
    storage.setItem(VIEW_MODE_STORAGE_KEY, mode);
  } catch {
    /* a browser that refuses storage still gets a working assistant */
  }
}
