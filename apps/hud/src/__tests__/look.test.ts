/**
 * LOOK: the appearance model.
 *
 * The rules under test are the ones that would hurt the owner if they broke: a colour
 * that cannot be read is refused with a number, the operating system's motion
 * preference is never overridden, a stored look that cannot be parsed is ignored, and
 * every preset meets the same contrast target the design system already guarantees.
 */

import { describe, expect, it } from 'vitest';

import {
  ACCENT_MINIMUM,
  BACKGROUNDS,
  CENTRES,
  DEFAULT_LOOK,
  LOOK_STORAGE_KEY,
  MODULE_PANELS,
  MOTIONS,
  PALETTES,
  PANEL_STYLES,
  applyLook,
  checkAccent,
  defaultModules,
  effectiveMotion,
  loadLook,
  lookColours,
  moduleOn,
  readLook,
  saveLook,
  type Look,
} from '../design/look';
import { COLOR, contrastRatio } from '../design/tokens';

function store(value: string | null) {
  const map = new Map<string, string>();
  if (value !== null) map.set(LOOK_STORAGE_KEY, value);
  return {
    getItem: (key: string) => map.get(key) ?? null,
    setItem: (key: string, next: string) => {
      map.set(key, next);
    },
  };
}

describe('the look model', () => {
  it('starts with the documented default', () => {
    expect(DEFAULT_LOOK.palette).toBe('midnight');
    expect(DEFAULT_LOOK.panels).toBe('hud');
    expect(DEFAULT_LOOK.motion).toBe('full');
    expect(DEFAULT_LOOK.centre).toBe('core');
  });

  it('keeps every preset colour at or above the contrast target on a panel', () => {
    for (const preset of PALETTES) {
      const onSurface = contrastRatio(preset.accent, COLOR.bgSurface);
      const onBase = contrastRatio(preset.accent, COLOR.bgBase);
      const secondary = contrastRatio(preset.secondary, COLOR.bgSurface);
      expect(onSurface).toBeGreaterThanOrEqual(ACCENT_MINIMUM);
      expect(onBase).toBeGreaterThanOrEqual(ACCENT_MINIMUM);
      expect(secondary).toBeGreaterThanOrEqual(ACCENT_MINIMUM);
    }
  });

  it('refuses a colour that could not be read, and says what it measured', () => {
    const bad = checkAccent('#101010');
    expect(bad.ok).toBe(false);
    expect(bad.reason).toContain(`${ACCENT_MINIMUM}:1`);

    const good = checkAccent('#3ecfff');
    expect(good.ok).toBe(true);
    expect(good.ratio).toBeGreaterThanOrEqual(ACCENT_MINIMUM);

    expect(checkAccent('not a colour').ok).toBe(false);
  });

  it('never animates against the operating system preference', () => {
    const calm: Look = { ...DEFAULT_LOOK, motion: 'calm' };
    expect(effectiveMotion(calm, false)).toBe('calm');
    // The system asks for less motion, so the ceiling wins whatever was chosen.
    expect(effectiveMotion(calm, true)).toBe('still');
    expect(effectiveMotion({ ...DEFAULT_LOOK, motion: 'full' }, true)).toBe('still');
    expect(effectiveMotion({ ...DEFAULT_LOOK, motion: 'still' }, false)).toBe('still');
  });

  it('paints the look onto an element and paints the chosen colours', () => {
    const root = document.createElement('div');
    applyLook(root, { ...DEFAULT_LOOK, palette: 'ember', panels: 'hud', background: 'stars' });

    expect(root.dataset.lookPalette).toBeUndefined();
    expect(root.dataset.lookPanels).toBe('hud');
    expect(root.dataset.lookBackground).toBe('stars');
    expect(root.style.getPropertyValue('--mc-accent-primary')).toBe(lookColours({ ...DEFAULT_LOOK, palette: 'ember' }).accent);
  });

  it('turns the parallax and the start-up build off when the motion is still', () => {
    const root = document.createElement('div');
    applyLook(root, { ...DEFAULT_LOOK, motion: 'still', parallax: true, startUpBuild: true }, true);

    expect(root.dataset.lookMotion).toBe('still');
    expect(root.dataset.lookParallax).toBe('off');
    expect(root.dataset.lookBuild).toBe('off');
  });

  it('keeps a stored look and ignores one that cannot be read', () => {
    const chosen: Look = { ...DEFAULT_LOOK, palette: 'forest', background: 'hex', motion: 'calm' };
    expect(saveLook(store(null), chosen)).toBe(true);
    const loaded = loadLook(store(JSON.stringify(chosen)));
    expect(loaded.palette).toBe('forest');
    expect(loaded.background).toBe('hex');
    expect(loaded.motion).toBe('calm');

    // A broken stored value must not break the HUD.
    expect(loadLook(store('{not json')).palette).toBe(DEFAULT_LOOK.palette);
    expect(loadLook(store('null')).palette).toBe(DEFAULT_LOOK.palette);
    // A value of the wrong shape is ignored field by field.
    const partial = readLook(JSON.stringify({ palette: 'ember', motion: 'warp', glow: 'yes' }));
    expect(partial.palette).toBe('ember');
    expect(partial.motion).toBe(DEFAULT_LOOK.motion);
    expect(partial.glow).toBe(DEFAULT_LOOK.glow);
  });

  it('survives a storage that refuses', () => {
    const broken = {
      getItem: () => {
        throw new Error('denied');
      },
      setItem: () => {
        throw new Error('denied');
      },
    };
    expect(loadLook(broken).palette).toBe(DEFAULT_LOOK.palette);
    expect(saveLook(broken, DEFAULT_LOOK)).toBe(false);
  });

  it('offers only the centres, panels, backgrounds and motions this build can draw', () => {
    expect(CENTRES.map((item) => item.id)).toEqual(['core', 'reactor']);
    expect(PANEL_STYLES.map((item) => item.id)).toEqual(['hud', 'classic']);
    expect(BACKGROUNDS.map((item) => item.id)).toEqual(['grid', 'hex', 'stars', 'plain']);
    expect(MOTIONS.map((item) => item.id)).toEqual(['full', 'calm', 'still']);
  });

  it('shows every panel by default', () => {
    const modules = defaultModules();
    expect(Object.keys(modules).sort()).toEqual(MODULE_PANELS.map((panel) => panel.id).sort());
    for (const panel of MODULE_PANELS) expect(modules[panel.id]).toBe(true);
  });

  it('keeps a panel that was switched off switched off', () => {
    const modules = { ...defaultModules(), systems: false };
    expect(moduleOn(modules, 'systems')).toBe(false);
    expect(moduleOn(modules, 'status')).toBe(true);
  });

  it('never loses a panel to a stored look that predates the choice', () => {
    expect(moduleOn(undefined, 'systems')).toBe(true);
    expect(moduleOn({}, 'systems')).toBe(true);
    const stored = readLook(JSON.stringify({ palette: 'ember' }));
    expect(moduleOn(stored.modules, 'systems')).toBe(true);
  });

  it('reads the panel choice back out of a stored look', () => {
    const stored = readLook(JSON.stringify({ modules: { systems: false, status: true } }));
    expect(stored.modules.systems).toBe(false);
    expect(stored.modules.status).toBe(true);
    // A panel that was never stored is on, not lost.
    expect(stored.modules.tasks).toBe(true);
  });

  it('ignores a stored panel choice that is not a choice', () => {
    const stored = readLook(JSON.stringify({ modules: { systems: 'yes' } }));
    expect(stored.modules.systems).toBe(true);
  });
});
