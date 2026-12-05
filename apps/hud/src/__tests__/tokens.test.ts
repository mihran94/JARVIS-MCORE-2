import { describe, expect, it } from 'vitest';

import {
  COLOR,
  CONTRAST_REQUIREMENTS,
  CONTROL,
  CSS_VARIABLE,
  MOTION,
  SPACING,
  TYPE,
  contrastRatio,
  relativeLuminance,
} from '../design/tokens';


describe('the M-CORE design system', () => {
  it('measures luminance and contrast the way WCAG does', () => {
    expect(relativeLuminance('#000000')).toBeCloseTo(0, 5);
    expect(relativeLuminance('#ffffff')).toBeCloseTo(1, 5);
    expect(contrastRatio('#ffffff', '#000000')).toBeCloseTo(21, 5);
    expect(contrastRatio('#3ecfff', '#3ecfff')).toBeCloseTo(1, 5);
  });

  it('keeps every colour pair the HUD renders at its contrast target', () => {
    for (const requirement of CONTRAST_REQUIREMENTS) {
      const ratio = contrastRatio(COLOR[requirement.foreground], COLOR[requirement.background]);
      expect(
        ratio,
        `${requirement.id} (${requirement.usage}) is ${ratio.toFixed(2)}:1, below ${requirement.minimum}:1`,
      ).toBeGreaterThanOrEqual(requirement.minimum);
    }
  });

  it('names every colour a CSS variable', () => {
    for (const variable of Object.values(CSS_VARIABLE)) {
      expect(variable).toMatch(/^--mc-[a-z-]+$/);
    }
    expect(Object.keys(CSS_VARIABLE)).toHaveLength(Object.keys(COLOR).length);
  });

  it('keeps the spacing on a four pixel rhythm', () => {
    for (const [name, value] of Object.entries(SPACING)) {
      expect(value % 4, `spacing.${name} is not on the 4px rhythm`).toBe(0);
    }
  });

  it('keeps the body text readable and the targets large enough', () => {
    expect(TYPE.body).toBeGreaterThanOrEqual(14);
    expect(TYPE.bodyLarge).toBeGreaterThanOrEqual(14);
    expect(CONTROL.primaryMinHeight).toBeGreaterThanOrEqual(40);
    expect(CONTROL.touchMinHeight).toBeGreaterThanOrEqual(44);
    expect(CONTROL.inputMinHeight).toBeGreaterThanOrEqual(40);
  });

  it('keeps the motion inside the documented window', () => {
    for (const [name, value] of Object.entries(MOTION)) {
      expect(value, `motion.${name} is outside 120-240ms`).toBeGreaterThanOrEqual(120);
      expect(value, `motion.${name} is outside 120-240ms`).toBeLessThanOrEqual(240);
    }
  });

  it('reserves red for stop, destruction and error', () => {
    expect(COLOR.stateDanger).toBe('#ff4d5e');
    expect(COLOR.accentPrimary).not.toBe(COLOR.stateDanger);
    expect(COLOR.accentSecondary).not.toBe(COLOR.stateDanger);
  });
});
