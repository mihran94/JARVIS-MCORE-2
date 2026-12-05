import { describe, expect, it } from 'vitest';

import {
  COMPACT_MARGIN,
  CORNERS,
  CORNER_STORAGE_KEY,
  DEFAULT_CORNER,
  DEFAULT_MODE,
  MODE_STORAGE_KEY,
  clampToWorkArea,
  isCorner,
  readStoredCorner,
  readStoredMode,
  writeStoredCorner,
  writeStoredMode,
} from '../design/placement';

function memoryStorage(): Storage {
  const values = new Map<string, string>();
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => void values.set(key, value),
    removeItem: (key: string) => void values.delete(key),
    clear: () => values.clear(),
    key: (index: number) => Array.from(values.keys())[index] ?? null,
    get length() {
      return values.size;
    },
  } as Storage;
}

describe('the compact corner placement', () => {
  it('offers four corners and prefers the bottom right', () => {
    expect(CORNERS).toHaveLength(4);
    expect(DEFAULT_CORNER).toBe('bottom-right');
  });

  it('keeps the assistant inside the work area', () => {
    const size = { width: 320, height: 240 };
    const work = { width: 1280, height: 720 };
    const placement = clampToWorkArea('bottom-right', size, work);
    expect(placement.left + size.width).toBeLessThanOrEqual(work.width);
    expect(placement.top + size.height).toBeLessThanOrEqual(work.height);
    expect(placement.left).toBe(work.width - size.width - COMPACT_MARGIN);
    expect(placement.top).toBe(work.height - size.height - COMPACT_MARGIN);
  });

  it('never places the assistant off screen when the work area is tiny', () => {
    const size = { width: 320, height: 240 };
    for (const corner of CORNERS) {
      const placement = clampToWorkArea(corner, size, { width: 200, height: 150 });
      expect(placement.left).toBeGreaterThanOrEqual(0);
      expect(placement.top).toBeGreaterThanOrEqual(0);
    }
  });

  it('puts the assistant in the corner the owner chose', () => {
    const size = { width: 320, height: 240 };
    const work = { width: 1280, height: 720 };
    expect(clampToWorkArea('top-left', size, work).left).toBe(COMPACT_MARGIN);
    expect(clampToWorkArea('top-left', size, work).top).toBe(COMPACT_MARGIN);
    expect(clampToWorkArea('bottom-left', size, work).left).toBe(COMPACT_MARGIN);
    expect(clampToWorkArea('bottom-left', size, work).top).toBe(work.height - size.height - COMPACT_MARGIN);
  });

  it('remembers the corner the owner chose', () => {
    const storage = memoryStorage();
    writeStoredCorner(storage, 'top-left');
    expect(storage.getItem(CORNER_STORAGE_KEY)).toBe('top-left');
    expect(readStoredCorner(storage)).toBe('top-left');
  });

  it('falls back when the stored value is not understood', () => {
    const storage = memoryStorage();
    storage.setItem(CORNER_STORAGE_KEY, 'middle-of-nowhere');
    expect(readStoredCorner(storage)).toBe(DEFAULT_CORNER);
    expect(isCorner('middle-of-nowhere')).toBe(false);
    expect(isCorner('bottom-right')).toBe(true);
  });

  it('survives a browser that refuses storage', () => {
    const hostile = {
      getItem: () => {
        throw new Error('storage is blocked');
      },
      setItem: () => {
        throw new Error('storage is blocked');
      },
    } as unknown as Storage;
    expect(readStoredCorner(hostile)).toBe(DEFAULT_CORNER);
    expect(() => writeStoredCorner(hostile, 'top-left')).not.toThrow();
  });

  it('remembers the view mode', () => {
    const storage = memoryStorage();
    expect(readStoredMode(storage)).toBe(DEFAULT_MODE);
    writeStoredMode(storage, 'compact');
    expect(storage.getItem(MODE_STORAGE_KEY)).toBe('compact');
    expect(readStoredMode(storage)).toBe('compact');
  });
});
