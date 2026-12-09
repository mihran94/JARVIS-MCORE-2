/**
 * The holographic layer.
 *
 * The layer itself lives in `design/holo.css`. This file is its typed
 * inventory: the colours the layer is allowed to use, the role each one plays,
 * and the motion budget it may spend. The test reads both, so the stylesheet
 * and the inventory cannot drift apart.
 *
 * The colours are design tokens. They are registered in `design/tokens.ts` and
 * `design/tokens.css` like every other colour in the system, and the
 * design-token test measures them against the AA target.
 */

import { COLOR, type ColorToken } from './tokens';

/**
 * The holographic colours that are allowed to carry text.
 *
 * These are the only holographic colours the layer may set a text colour to,
 * and the design-token test measures both of them against the panel and the
 * page ground.
 */
export const HOLO_TEXT_COLORS = ['holoCyan', 'holoViolet'] as const satisfies readonly ColorToken[];

/**
 * The holographic colours that are structural only.
 *
 * The grid lines and the scanline are texture, never text and never a state.
 * They are registered as tokens so they are documented and repeatable, but they
 * are deliberately left out of the contrast requirements: they carry no
 * information that a colour-blind owner could lose.
 */
export const HOLO_DECORATIVE_COLORS = ['holoGrid', 'holoScan'] as const satisfies readonly ColorToken[];

/** Every colour the holographic layer is allowed to use. */
export type HoloColorToken =
  | (typeof HOLO_TEXT_COLORS)[number]
  | (typeof HOLO_DECORATIVE_COLORS)[number];

/** The CSS custom property each holographic colour is carried by. */
export const HOLO_CSS_VARIABLE: Record<HoloColorToken, string> = {
  holoCyan: '--mc-holo-cyan',
  holoViolet: '--mc-holo-violet',
  holoGrid: '--mc-holo-grid',
  holoScan: '--mc-holo-scan',
};

/** The colour a holographic token carries. */
export function holoColor(token: HoloColorToken): string {
  return COLOR[token];
}

/**
 * The motion budget of the layer, in seconds.
 *
 * Every animation the layer defines spends one of these. The slowest is the
 * grid drift, the quickest is the scanline, and nothing is quicker than that:
 * a console that flickers is a console that cannot be read.
 */
export const HOLO_MOTION = {
  /** The parallax grid crossing one step. */
  drift: 64,
  /** The scanline rolling one period down the screen. */
  scan: 8,
  /** The edge of the core panel breathing. */
  breath: 9,
  /** The sheen crossing a bar. */
  sheen: 18,
} as const;

/** The quickest any animation in the layer may be, in milliseconds. */
export const HOLO_MIN_MOTION_MS = 8000;

/**
 * The CSS custom properties the layer defines its own geometry with.
 *
 * They are listed here so the test can prove the stylesheet and this
 * inventory agree.
 */
export const HOLO_GEOMETRY = [
  '--holo-grid-step',
  '--holo-grid-line',
  '--holo-scan-period',
  '--holo-scan-line',
  '--holo-glass-blur',
  '--holo-edge',
  '--holo-edge-bright',
  '--holo-glow',
  '--holo-motion-drift',
  '--holo-motion-scan',
  '--holo-motion-breath',
  '--holo-motion-sheen',
] as const;
