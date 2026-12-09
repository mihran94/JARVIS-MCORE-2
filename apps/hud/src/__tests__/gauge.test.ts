import { describe, expect, it } from 'vitest';

import {
  GAUGE_SEGMENT_COUNT,
  GAUGE_START_DEGREES,
  GAUGE_SWEEP_DEGREES,
  GAUGE_WARN_PERCENT,
  arcPath,
  clampPercent,
  gaugeFigure,
  gaugeLitCount,
  gaugeSegments,
  gaugeTone,
  polarPoint,
} from '../design/gauge';

describe('the ring gauge', () => {
  it('is a dial of 27 segments', () => {
    expect(GAUGE_SEGMENT_COUNT).toBe(27);
    expect(gaugeSegments(0)).toHaveLength(27);
  });

  it('covers 270°, leaving a 90° mouth at the bottom', () => {
    expect(GAUGE_SWEEP_DEGREES).toBe(270);
    const segments = gaugeSegments(100);
    const first = segments[0];
    const last = segments[segments.length - 1];
    // The dial starts at the lower left and runs to the lower right.
    expect(first.endDegrees).toBe(GAUGE_START_DEGREES);
    expect(last.startDegrees).toBe(GAUGE_START_DEGREES - GAUGE_SWEEP_DEGREES);
  });

  it('lights the segments up to the value', () => {
    expect(gaugeLitCount(0)).toBe(0);
    expect(gaugeLitCount(50)).toBe(14);
    expect(gaugeLitCount(100)).toBe(27);
    const segments = gaugeSegments(50);
    expect(segments.filter((segment) => segment.lit)).toHaveLength(14);
    expect(segments[13].lit).toBe(true);
    expect(segments[14].lit).toBe(false);
  });

  it('lights nothing when it has no reading', () => {
    expect(gaugeLitCount(null)).toBe(0);
    expect(gaugeSegments(null).every((segment) => !segment.lit)).toBe(true);
    expect(gaugeFigure(null)).toBe('N/A');
  });

  it('turns amber from 85 %', () => {
    expect(GAUGE_WARN_PERCENT).toBe(85);
    expect(gaugeTone(84.9)).toBe('normal');
    expect(gaugeTone(85)).toBe('warn');
    expect(gaugeTone(100)).toBe('warn');
  });

  it('keeps a reading inside the dial', () => {
    expect(clampPercent(-10)).toBe(0);
    expect(clampPercent(140)).toBe(100);
    expect(clampPercent(Number.NaN)).toBeNull();
    expect(clampPercent(null)).toBeNull();
  });

  it('puts the degrees where a dial is read', () => {
    // 0° is east; the screen flips the vertical axis, so north is up.
    expect(polarPoint(0, 0, 10, 0)).toEqual({ x: 10, y: 0 });
    expect(polarPoint(0, 0, 10, 90).y).toBeCloseTo(-10);
    expect(polarPoint(0, 0, 10, 180).x).toBeCloseTo(-10);
  });

  it('draws an arc that runs the way the dial is read', () => {
    const path = arcPath(50, 50, 40, 225, 215);
    expect(path.startsWith('M ')).toBe(true);
    expect(path).toContain('A 40 40');
    // A falling span runs clockwise on the screen.
    expect(path).toContain('0 1 ');
  });
});
