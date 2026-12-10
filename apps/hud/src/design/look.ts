/**
 * LOOK: the appearance the owner chooses, applied live.
 *
 * This is the one surface every other appearance row hangs off, so it holds the whole
 * look in one place: the centre, the colour, the panel style, the background, the
 * motion level and the three finishing touches (glow, glass and scanlines).
 *
 * Three rules are load-bearing.
 *
 * **A colour is never accepted untested.** Every preset is built from colours the
 * design system has already measured against the WCAG targets, and a colour the owner
 * types in is refused when it would not pass. The check is the same
 * `contrastRatio` the token inventory uses.
 *
 * **The operating system's motion preference wins.** A look may ask for less motion
 * than the system allows, never for more: `effectiveMotion` clamps the request, so the
 * HUD can never animate against `prefers-reduced-motion`.
 *
 * **A choice already made is kept.** The look is stored under one key, and a stored
 * look that cannot be read is ignored rather than allowed to break the HUD.
 */

import { COLOR, contrastRatio } from './tokens';

/**
 * The centrepiece. Only the ones this build actually draws are offered.
 *
 * The reference offers three: the Arc Core, a software-rendered 3-D reactor and
 * a drawn face. The face needs the model files the reference ships separately,
 * so this build offers the two it can draw for real.
 */
export type Centre = 'core' | 'reactor';

/** A named colour preset, or the owner's own colour. */
export type Palette = 'midnight' | 'ember' | 'forest' | 'violet' | 'custom';

/** How the panels are drawn: as HUD modules, or as the classic boxed panels. */
export type PanelStyle = 'hud' | 'classic';

/** What is painted behind the panels. */
export type Background = 'grid' | 'hex' | 'stars' | 'plain';

/** How much the HUD moves. */
export type Motion = 'full' | 'calm' | 'still';

export interface Look {
  centre: Centre;
  palette: Palette;
  /** Used when the palette is 'custom'. A six-digit hex colour. */
  accent: string;
  panels: PanelStyle;
  background: Background;
  motion: Motion;
  glow: boolean;
  glass: boolean;
  parallax: boolean;
  scanlines: boolean;
  startUpBuild: boolean;
  /** Which panels are shown. A panel that is off is not drawn at all. */
  modules: Record<string, boolean>;
}

/**
 * The panels the owner can show or hide.
 *
 * The reference offers the same choice under the same name — "PANELS SHOWN" —
 * over the panels this build actually has. Every panel is on by default, and a
 * panel that is switched off is not drawn, rather than drawn empty.
 */
export const MODULE_PANELS: readonly { id: string; label: string }[] = [
  { id: 'systems', label: 'SYSTEMS' },
  { id: 'status', label: 'STATUS' },
  { id: 'tasks', label: 'TASKS' },
  { id: 'activity', label: 'ACTIVITY' },
  { id: 'news', label: 'NEWS' },
  { id: 'network', label: 'NETWORK' },
];

/** Every module is on unless the owner switched it off. */
export function defaultModules(): Record<string, boolean> {
  const modules: Record<string, boolean> = {};
  for (const panel of MODULE_PANELS) modules[panel.id] = true;
  return modules;
}

/**
 * Whether a module is shown.
 *
 * An unknown module is on, so a panel is never lost by a stored look that
 * predates it.
 */
export function moduleOn(modules: Record<string, boolean> | undefined, id: string): boolean {
  if (!modules) return true;
  return modules[id] !== false;
}

export interface PaletteChoice {
  id: Palette;
  label: string;
  /** The primary accent this preset paints with. */
  accent: string;
  /** The secondary accent, used for the violet highlights. */
  secondary: string;
}

/**
 * The presets.
 *
 * Every colour here is one the design system has already measured at 4.5:1 or better
 * against the panel surface, so a preset can never lower the contrast the token
 * inventory guarantees. The gate in `tests/security/test_hud_design_tokens.py` measures
 * them again with an independent implementation of the formula.
 */
export const PALETTES: readonly PaletteChoice[] = [
  { id: 'midnight', label: 'Midnight (the default)', accent: COLOR.accentPrimary, secondary: COLOR.accentSecondary },
  { id: 'ember', label: 'Ember', accent: COLOR.stateWarn, secondary: COLOR.stateDanger },
  { id: 'forest', label: 'Forest', accent: COLOR.stateOk, secondary: COLOR.stateInfo },
  { id: 'violet', label: 'Violet', accent: COLOR.accentSecondary, secondary: COLOR.accentPrimary },
];

/** The centres this build can draw. The Arc Core is the one this build draws. */
export const CENTRES: readonly { id: Centre; label: string }[] = [
  { id: 'core', label: 'Arc Core' },
  { id: 'reactor', label: 'Reactor' },
];

export const PANEL_STYLES: readonly { id: PanelStyle; label: string }[] = [
  { id: 'hud', label: 'HUD modules' },
  { id: 'classic', label: 'Classic panels' },
];

export const BACKGROUNDS: readonly { id: Background; label: string }[] = [
  { id: 'grid', label: 'Grid' },
  { id: 'hex', label: 'Hex' },
  { id: 'stars', label: 'Stars' },
  { id: 'plain', label: 'Plain' },
];

export const MOTIONS: readonly { id: Motion; label: string }[] = [
  { id: 'full', label: 'Full' },
  { id: 'calm', label: 'Calm' },
  { id: 'still', label: 'Still' },
];

/**
 * The look a fresh install starts with.
 *
 * The panels start as HUD modules, which is the reference's own default: its
 * look ships "panels": "hud". A stored look keeps whatever the owner chose,
 * so this only decides what a fresh install sees.
 */
export const DEFAULT_LOOK: Look = {
  centre: 'core',
  palette: 'midnight',
  accent: COLOR.accentPrimary,
  panels: 'hud',
  background: 'grid',
  motion: 'full',
  glow: true,
  glass: false,
  parallax: false,
  scanlines: false,
  startUpBuild: false,
  modules: defaultModules(),
};

/** Where the look is kept. It holds nothing personal, so it stays on this machine. */
export const LOOK_STORAGE_KEY = 'jarvis.look';

const HEX = /^#[0-9a-fA-F]{6}$/;

/** The contrast an accent must reach against the panel surface to be accepted. */
export const ACCENT_MINIMUM = 4.5;

export interface AccentCheck {
  ok: boolean;
  ratio: number;
  reason: string;
}

/**
 * Measure a colour the owner typed against the surface it would be painted on.
 *
 * A colour that fails is refused with the measured ratio, so the owner is told the
 * number rather than being told "no".
 */
export function checkAccent(hex: string): AccentCheck {
  const value = hex.trim();
  if (!HEX.test(value)) {
    return { ok: false, ratio: 0, reason: 'a colour is written as #rrggbb' };
  }
  const ratio = contrastRatio(value, COLOR.bgSurface);
  if (ratio < ACCENT_MINIMUM) {
    return {
      ok: false,
      ratio: Math.round(ratio * 100) / 100,
      reason: `it reaches ${ratio.toFixed(2)}:1 on a panel and needs ${ACCENT_MINIMUM}:1`,
    };
  }
  return { ok: true, ratio: Math.round(ratio * 100) / 100, reason: `it reaches ${ratio.toFixed(2)}:1 on a panel` };
}

/** The colours a look actually paints with. */
export function lookColours(look: Look): { accent: string; secondary: string } {
  if (look.palette === 'custom') {
    return { accent: look.accent, secondary: COLOR.accentSecondary };
  }
  const preset = PALETTES.find((item) => item.id === look.palette) ?? PALETTES[0];
  return { accent: preset.accent, secondary: preset.secondary };
}

/**
 * The motion the HUD may actually use.
 *
 * The operating system's preference is the ceiling: a look may ask for less motion than
 * the system allows, never for more.
 */
export function effectiveMotion(look: Look, prefersReducedMotion: boolean): Motion {
  if (prefersReducedMotion) return 'still';
  return look.motion;
}

/** A stored look that cannot be read is ignored, so a bad value never breaks the HUD. */
export function readLook(raw: string | null): Look {
  if (!raw) return DEFAULT_LOOK;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return DEFAULT_LOOK;
    const value = parsed as Partial<Look>;
    const palette = PALETTES.some((item) => item.id === value.palette) || value.palette === 'custom'
      ? (value.palette as Palette)
      : DEFAULT_LOOK.palette;
    const accent = typeof value.accent === 'string' && HEX.test(value.accent)
      ? value.accent
      : DEFAULT_LOOK.accent;
    return {
      centre: CENTRES.some((item) => item.id === value.centre) ? (value.centre as Centre) : DEFAULT_LOOK.centre,
      palette,
      accent,
      panels: PANEL_STYLES.some((item) => item.id === value.panels) ? (value.panels as PanelStyle) : DEFAULT_LOOK.panels,
      background: BACKGROUNDS.some((item) => item.id === value.background)
        ? (value.background as Background)
        : DEFAULT_LOOK.background,
      motion: MOTIONS.some((item) => item.id === value.motion) ? (value.motion as Motion) : DEFAULT_LOOK.motion,
      glow: typeof value.glow === 'boolean' ? value.glow : DEFAULT_LOOK.glow,
      glass: typeof value.glass === 'boolean' ? value.glass : DEFAULT_LOOK.glass,
      parallax: typeof value.parallax === 'boolean' ? value.parallax : DEFAULT_LOOK.parallax,
      scanlines: typeof value.scanlines === 'boolean' ? value.scanlines : DEFAULT_LOOK.scanlines,
      startUpBuild: typeof value.startUpBuild === 'boolean' ? value.startUpBuild : DEFAULT_LOOK.startUpBuild,
      modules: readModules(value.modules),
    };
  } catch {
    return DEFAULT_LOOK;
  }
}

/**
 * The panel choices from a stored look.
 *
 * A look stored before this choice existed has no modules, so every panel is
 * on. A stored value that is not an object is ignored the same way.
 */
function readModules(value: unknown): Record<string, boolean> {
  const modules = defaultModules();
  if (!value || typeof value !== 'object') return modules;
  for (const [key, shown] of Object.entries(value as Record<string, unknown>)) {
    if (typeof shown === 'boolean') modules[key] = shown;
  }
  return modules;
}

/** Read the stored look. A storage that refuses is treated as no stored look. */
export function loadLook(storage: Pick<Storage, 'getItem'> | null | undefined): Look {
  if (!storage) return DEFAULT_LOOK;
  try {
    return readLook(storage.getItem(LOOK_STORAGE_KEY));
  } catch {
    return DEFAULT_LOOK;
  }
}

/** Keep the look. A storage that refuses is not a reason to fail the HUD. */
export function saveLook(storage: Pick<Storage, 'setItem'> | null | undefined, look: Look): boolean {
  if (!storage) return false;
  try {
    storage.setItem(LOOK_STORAGE_KEY, JSON.stringify(look));
    return true;
  } catch {
    return false;
  }
}

/**
 * Paint the look onto an element.
 *
 * The look is expressed as data attributes and two custom properties, so the stylesheet
 * can honour it without any component having to know about it.
 */
export function applyLook(root: HTMLElement, look: Look, prefersReducedMotion = false): void {
  const colours = lookColours(look);
  const motion = effectiveMotion(look, prefersReducedMotion);
  root.dataset.lookCentre = look.centre;
  root.dataset.lookPanels = look.panels;
  root.dataset.lookBackground = look.background;
  root.dataset.lookMotion = motion;
  root.dataset.lookGlow = look.glow ? 'on' : 'off';
  root.dataset.lookGlass = look.glass ? 'on' : 'off';
  root.dataset.lookParallax = look.parallax && motion !== 'still' ? 'on' : 'off';
  root.dataset.lookScanlines = look.scanlines ? 'on' : 'off';
  root.dataset.lookBuild = look.startUpBuild && motion !== 'still' ? 'on' : 'off';
  root.style.setProperty('--mc-accent-primary', colours.accent);
  root.style.setProperty('--mc-accent-secondary', colours.secondary);
}
