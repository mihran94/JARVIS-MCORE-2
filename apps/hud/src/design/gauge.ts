/**
 * The ring gauge: a 270° dial of 27 segments, lit up to the value with a
 * glow, an inner hairline ring, the figure in the middle and the label in
 * the gauge's open mouth.
 *
 * The geometry lives here, away from the drawing, so the dial can be measured
 * without a browser and the numbers can be checked by a gate. The gauge never
 * invents a reading: a value it has not been given is shown as unavailable,
 * and an unavailable gauge lights nothing.
 *
 * Angles are measured the way a dial is read: 0° is east, the degrees grow
 * counter-clockwise, and the screen flips the vertical axis, so a point at
 * angle `a` sits at `cx + r·cos a`, `cy − r·sin a`.
 */

/** How many segments the dial is divided into. */
export const GAUGE_SEGMENT_COUNT = 27;

/** How much of the circle the dial covers. The rest is the open mouth. */
export const GAUGE_SWEEP_DEGREES = 270;

/**
 * Where the dial starts. At 225° the first segment sits at the lower left and
 * the dial runs clockwise over the top to the lower right, leaving a 90° gap
 * at the bottom for the label.
 */
export const GAUGE_START_DEGREES = 225;

/** The reading at which a gauge wants a look. */
export const GAUGE_WARN_PERCENT = 85;

/** The gap left between two neighbouring segments. */
export const GAUGE_SEGMENT_GAP_DEGREES = 2.4;

export type GaugeTone = 'normal' | 'warn';

export interface GaugeSegment {
  /** The segment's place in the dial, counted from the start. */
  index: number;
  /** Whether the value reaches this segment. */
  lit: boolean;
  /** The segment's centre, in degrees. */
  midDegrees: number;
  /** The segment's upper end, in degrees. */
  startDegrees: number;
  /** The segment's lower end, in degrees. */
  endDegrees: number;
}

/**
 * A reading inside the dial, or nothing at all when it is unknown.
 *
 * A reading that cannot be trusted is not rounded into the dial and then
 * shown as if it were whole: `null` means no reading, and the gauge says so.
 */
export function clampPercent(value: number | null | undefined): number | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== 'number' || !Number.isFinite(value)) return null;
  return Math.min(100, Math.max(0, value));
}

/** Whether the reading has reached the point where it wants a look. */
export function gaugeTone(value: number | null): GaugeTone {
  if (value === null) return 'normal';
  return value >= GAUGE_WARN_PERCENT ? 'warn' : 'normal';
}

/** How many segments the value lights. */
export function gaugeLitCount(value: number | null): number {
  if (value === null) return 0;
  return Math.round((GAUGE_SEGMENT_COUNT * value) / 100);
}

/** Every segment of the dial, in order, with the lit ones marked. */
export function gaugeSegments(value: number | null): GaugeSegment[] {
  const lit = gaugeLitCount(value);
  const step = GAUGE_SWEEP_DEGREES / GAUGE_SEGMENT_COUNT;
  const segments: GaugeSegment[] = [];
  for (let index = 0; index < GAUGE_SEGMENT_COUNT; index += 1) {
    const end = GAUGE_START_DEGREES - index * step;
    segments.push({
      index,
      lit: index < lit,
      midDegrees: end - step / 2,
      startDegrees: end - step,
      endDegrees: end,
    });
  }
  return segments;
}

/** The figure in the middle of the dial. */
export function gaugeFigure(value: number | null, fallback = 'N/A'): string {
  if (value === null) return fallback;
  return `${Math.round(value)}%`;
}

/** A point on the dial. */
export function polarPoint(cx: number, cy: number, r: number, degrees: number): { x: number; y: number } {
  const radians = (degrees * Math.PI) / 180;
  return { x: cx + r * Math.cos(radians), y: cy - r * Math.sin(radians) };
}

/**
 * The path of an arc between two angles.
 *
 * A falling angle runs clockwise on the screen, which is the direction the
 * dial is read in, so the sweep flag follows the sign of the span.
 */
export function arcPath(cx: number, cy: number, r: number, startDegrees: number, endDegrees: number): string {
  const span = endDegrees - startDegrees;
  const start = polarPoint(cx, cy, r, startDegrees);
  const end = polarPoint(cx, cy, r, endDegrees);
  const largeArc = Math.abs(span) > 180 ? 1 : 0;
  const sweepFlag = span < 0 ? 1 : 0;
  return `M ${start.x.toFixed(3)} ${start.y.toFixed(3)} A ${r} ${r} 0 ${largeArc} ${sweepFlag} ${end.x.toFixed(3)} ${end.y.toFixed(3)}`;
}
