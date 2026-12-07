/**
 * The JARVIS M-CORE 2.0 design system.
 *
 * One inventory, used by the HUD and checked by the tests. The CSS custom properties
 * in `tokens.css` carry the same values, and a test compares the two, so the
 * stylesheet cannot quietly drift away from the documented system.
 *
 * The palette is deliberately restrained: a deep navy ground, layered graphite
 * surfaces, a cyan primary accent, a violet secondary accent, amber for warnings and
 * red reserved for stop, destructive actions and errors. Red is never the only way a
 * status is signalled - every state also carries a word.
 */

export const COLOR = {
  bgBase: '#060a12',
  bgSurface: '#0d1420',
  bgSurfaceRaised: '#131d2b',
  bgSurfaceSunken: '#090e17',
  borderSubtle: '#1c2838',
  borderStrong: '#5a7095',
  textPrimary: '#e8f1fb',
  textSecondary: '#9db1c7',
  textMuted: '#6c8199',
  accentPrimary: '#3ecfff',
  accentSecondary: '#9d7bff',
  stateOk: '#3ddc97',
  stateWarn: '#ffb020',
  stateDanger: '#ff4d5e',
  stateInfo: '#5aa9ff',
  /* The holographic layer. Two luminous accents carry the glass edges and the
     glow; two structural colours carry the parallax grid and the scanline. */
  holoCyan: '#7fe3ff',
  holoViolet: '#b79bff',
  holoGrid: '#15324a',
  holoScan: '#2c6f96',
} as const;

export type ColorToken = keyof typeof COLOR;

/** The CSS custom property that carries each colour. */
export const CSS_VARIABLE: Record<ColorToken, string> = {
  bgBase: '--mc-bg-base',
  bgSurface: '--mc-bg-surface',
  bgSurfaceRaised: '--mc-bg-surface-raised',
  bgSurfaceSunken: '--mc-bg-surface-sunken',
  borderSubtle: '--mc-border-subtle',
  borderStrong: '--mc-border-strong',
  textPrimary: '--mc-text-primary',
  textSecondary: '--mc-text-secondary',
  textMuted: '--mc-text-muted',
  accentPrimary: '--mc-accent-primary',
  accentSecondary: '--mc-accent-secondary',
  stateOk: '--mc-state-ok',
  stateWarn: '--mc-state-warn',
  stateDanger: '--mc-state-danger',
  stateInfo: '--mc-state-info',
  holoCyan: '--mc-holo-cyan',
  holoViolet: '--mc-holo-violet',
  holoGrid: '--mc-holo-grid',
  holoScan: '--mc-holo-scan',
};

/** The 4/8 px spacing rhythm. Every value is a multiple of four. */
export const SPACING = {
  xxs: 4,
  xs: 8,
  sm: 12,
  md: 16,
  lg: 24,
  xl: 32,
  xxl: 48,
} as const;

/** Type scale in CSS pixels. Body copy is 14-16 px; nothing is shrunk to fit. */
export const TYPE = {
  label: 11,
  small: 12,
  body: 14,
  bodyLarge: 16,
  title: 20,
  display: 26,
} as const;

/** Minimum control sizes in CSS pixels. */
export const CONTROL = {
  /** A primary action is at least this tall. */
  primaryMinHeight: 40,
  /** A touch target is at least this tall. */
  touchMinHeight: 44,
  /** Text inputs are at least this tall. */
  inputMinHeight: 40,
} as const;

export const RADIUS = {
  sm: 4,
  md: 8,
  lg: 12,
  pill: 999,
} as const;

export const BORDER = {
  hairline: 1,
  strong: 2,
} as const;

export const ELEVATION = {
  flat: 'none',
  raised: '0 1px 2px rgba(0, 0, 0, 0.45)',
  overlay: '0 12px 32px rgba(0, 0, 0, 0.55)',
} as const;

/** Motion durations in milliseconds. Transitions explain a state change. */
export const MOTION = {
  fast: 120,
  base: 180,
  slow: 240,
} as const;

export const FOCUS = {
  ringWidth: 2,
  ringOffset: 2,
  color: COLOR.accentPrimary,
} as const;

/* --------------------------------------------------------------------------
   Contrast
   ------------------------------------------------------------------------ */

function channel(value: number): number {
  const scaled = value / 255;
  return scaled <= 0.03928 ? scaled / 12.92 : Math.pow((scaled + 0.055) / 1.055, 2.4);
}

/** The relative luminance of a six-digit hex colour, per WCAG 2.x. */
export function relativeLuminance(hex: string): number {
  const clean = hex.replace('#', '').trim();
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) {
    throw new Error(`not a six-digit hex colour: ${hex}`);
  }
  const red = parseInt(clean.slice(0, 2), 16);
  const green = parseInt(clean.slice(2, 4), 16);
  const blue = parseInt(clean.slice(4, 6), 16);
  return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue);
}

/** The contrast ratio between two colours, from 1 to 21. */
export function contrastRatio(foreground: string, background: string): number {
  const first = relativeLuminance(foreground);
  const second = relativeLuminance(background);
  const lighter = Math.max(first, second);
  const darker = Math.min(first, second);
  return (lighter + 0.05) / (darker + 0.05);
}

export interface ContrastRequirement {
  id: string;
  foreground: ColorToken;
  background: ColorToken;
  /** The WCAG 2.2 AA target for this pair. */
  minimum: number;
  /** What the pair is used for, so a failure names a real surface. */
  usage: string;
}

/**
 * The colour pairs the HUD actually renders.
 *
 * Normal text needs 4.5:1. Large text and the boundaries of a control need 3:1.
 * The test below checks every one of these against the palette, so the contrast
 * claim is measured rather than asserted.
 */
export const CONTRAST_REQUIREMENTS: readonly ContrastRequirement[] = [
  { id: 'body-on-surface', foreground: 'textPrimary', background: 'bgSurface', minimum: 4.5, usage: 'body copy on a panel' },
  { id: 'body-on-base', foreground: 'textPrimary', background: 'bgBase', minimum: 4.5, usage: 'body copy on the page ground' },
  { id: 'secondary-on-surface', foreground: 'textSecondary', background: 'bgSurface', minimum: 4.5, usage: 'secondary copy on a panel' },
  { id: 'secondary-on-base', foreground: 'textSecondary', background: 'bgBase', minimum: 4.5, usage: 'secondary copy on the page ground' },
  { id: 'muted-on-surface', foreground: 'textMuted', background: 'bgSurface', minimum: 4.5, usage: 'de-emphasised copy on a panel' },
  { id: 'accent-on-surface', foreground: 'accentPrimary', background: 'bgSurface', minimum: 4.5, usage: 'accent text and section headings' },
  { id: 'violet-on-surface', foreground: 'accentSecondary', background: 'bgSurface', minimum: 4.5, usage: 'secondary accent text' },
  { id: 'ok-on-surface', foreground: 'stateOk', background: 'bgSurface', minimum: 4.5, usage: 'a success word beside its icon' },
  { id: 'warn-on-surface', foreground: 'stateWarn', background: 'bgSurface', minimum: 4.5, usage: 'a warning word beside its icon' },
  { id: 'danger-on-surface', foreground: 'stateDanger', background: 'bgSurface', minimum: 4.5, usage: 'the emergency stop and error words' },
  { id: 'info-on-surface', foreground: 'stateInfo', background: 'bgSurface', minimum: 4.5, usage: 'an informational word' },
  { id: 'danger-on-raised', foreground: 'stateDanger', background: 'bgSurfaceRaised', minimum: 4.5, usage: 'the emergency stop on a raised surface' },
  { id: 'accent-on-base', foreground: 'accentPrimary', background: 'bgBase', minimum: 4.5, usage: 'accent text on the page ground' },
  { id: 'border-strong-on-surface', foreground: 'borderStrong', background: 'bgSurface', minimum: 3, usage: 'the boundary of a control' },
  { id: 'focus-ring-on-base', foreground: 'accentPrimary', background: 'bgBase', minimum: 3, usage: 'the focus ring' },
  { id: 'holo-cyan-on-surface', foreground: 'holoCyan', background: 'bgSurface', minimum: 4.5, usage: 'the holographic edge highlight on a panel' },
  { id: 'holo-cyan-on-base', foreground: 'holoCyan', background: 'bgBase', minimum: 4.5, usage: 'the holographic edge highlight on the page ground' },
  { id: 'holo-violet-on-surface', foreground: 'holoViolet', background: 'bgSurface', minimum: 4.5, usage: 'the violet edge highlight on a panel' },
  { id: 'holo-violet-on-base', foreground: 'holoViolet', background: 'bgBase', minimum: 4.5, usage: 'the violet edge highlight on the page ground' },
];
