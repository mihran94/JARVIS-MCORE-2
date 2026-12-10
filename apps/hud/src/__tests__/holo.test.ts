import { describe, expect, it } from 'vitest';

import { COLOR, CSS_VARIABLE } from '../design/tokens';
import {
  HOLO_CSS_VARIABLE,
  HOLO_DECORATIVE_COLORS,
  HOLO_GEOMETRY,
  HOLO_MIN_MOTION_MS,
  HOLO_MOTION,
  HOLO_TEXT_COLORS,
  holoColor,
  type HoloColorToken,
} from '../design/holo';

/* ------------------------------------------------------------------ helpers */

/**
 * The design files are read from disk.
 *
 * Vite cannot hand a stylesheet back as text: its CSS plugin claims every
 * `.css` request, a `?raw` one included, and answers with an empty module.
 * Reading the files directly means the test measures the stylesheet the browser
 * is actually given.
 */
function readDesignFile(relativePath: string): string {
  const node = (globalThis as { process?: { getBuiltinModule?: (id: string) => unknown } }).process;
  const fileSystem = node?.getBuiltinModule?.('fs') as
    | { readFileSync(path: string, encoding: 'utf-8'): string }
    | undefined;
  if (!fileSystem) {
    throw new Error('the design files could not be read from disk');
  }
  const url = node?.getBuiltinModule?.('url') as { fileURLToPath(value: string): string } | undefined;
  if (!url) throw new Error('the design file path could not be resolved');
  return fileSystem.readFileSync(url.fileURLToPath(new URL(relativePath, import.meta.url).href), 'utf-8');
}

/** Comments are removed before the stylesheet is read as rules. */
function stripComments(css: string): string {
  return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

const holoCss = stripComments(readDesignFile('../design/holo.css'));
const stylesCss = readDesignFile('../styles.css');
const tokensCss = readDesignFile('../design/tokens.css');
const topBarSource = readDesignFile('../components/TopBar.tsx');
const leftPanelSource = readDesignFile('../components/LeftPanel.tsx');
const bottomBarSource = readDesignFile('../components/BottomBar.tsx');
const settingsSource = readDesignFile('../components/SettingsDialog.tsx');

/** The body of the block that opens at `openIndex`, braces matched. */
function blockBody(css: string, openIndex: number): string {
  let depth = 0;
  for (let index = openIndex; index < css.length; index += 1) {
    if (css[index] === '{') depth += 1;
    else if (css[index] === '}') {
      depth -= 1;
      if (depth === 0) return css.slice(openIndex + 1, index);
    }
  }
  return '';
}

/** Every style rule, with at-rule blocks left out. */
function styleRules(css: string): { selector: string; body: string }[] {
  const rules: { selector: string; body: string }[] = [];
  let index = 0;
  while (index < css.length) {
    const open = css.indexOf('{', index);
    if (open === -1) break;
    const body = blockBody(css, open);
    const selector = css.slice(index, open).trim();
    if (!selector.startsWith('@')) rules.push({ selector, body });
    index = open + body.length + 2;
  }
  return rules;
}

/** The body of the first block whose header matches `header`. */
function atRuleBody(css: string, header: string): string {
  const index = css.indexOf(header);
  if (index === -1) return '';
  return blockBody(css, css.indexOf('{', index));
}

/** The custom properties the layer declares in its own `:root` block. */
function ownProperties(): Record<string, string> {
  const body = atRuleBody(holoCss, ':root');
  const properties: Record<string, string> = {};
  for (const match of body.matchAll(/(--[a-z-]+)\s*:\s*([^;]+);/g)) {
    properties[match[1]] = match[2].trim();
  }
  return properties;
}

/** Replace every `var(--name)` with the value the layer declares for it. */
function resolve(value: string): string {
  const properties = ownProperties();
  return value.replace(/var\((--[a-z-]+)\)/g, (whole, name: string) => properties[name] ?? whole);
}

/**
 * The relative luminance of a colour, per WCAG 2.x.
 *
 * This is deliberately a second implementation: the design-token test measures
 * the same formula in Python, and the inventory measures it again in
 * TypeScript. A mistake in one is caught by the other.
 */
function luminance(hex: string): number {
  const clean = hex.replace('#', '').trim();
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) {
    throw new Error(`not a six-digit hex colour: ${hex}`);
  }
  const channel = (value: number): number => {
    const scaled = value / 255;
    return scaled <= 0.03928 ? scaled / 12.92 : ((scaled + 0.055) / 1.055) ** 2.4;
  };
  const red = parseInt(clean.slice(0, 2), 16);
  const green = parseInt(clean.slice(2, 4), 16);
  const blue = parseInt(clean.slice(4, 6), 16);
  return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue);
}

/** The contrast ratio between two colours, from 1 to 21. */
function contrastRatio(first: string, second: string): number {
  const one = luminance(first);
  const other = luminance(second);
  const lighter = Math.max(one, other);
  const darker = Math.min(one, other);
  return (lighter + 0.05) / (darker + 0.05);
}

/** The colours the design system declares in `tokens.css`. */
function tokenColours(): Record<string, string> {
  const colours: Record<string, string> = {};
  for (const match of tokensCss.matchAll(/(--[a-z-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;/g)) {
    colours[match[1]] = match[2].toLowerCase();
  }
  return colours;
}

/** Every custom property the design system declares, whatever its value. */
function declaredVariables(): Set<string> {
  return new Set([...tokensCss.matchAll(/(--[a-z-]+)\s*:/g)].map((match) => match[1]));
}

/** The rules of the layer that run an animation. */
function animatedRules(): { selector: string; body: string }[] {
  return styleRules(holoCss).filter((rule) => /animation\s*:\s*(?!none\b)/.test(rule.body));
}

/** The animation shorthand a rule declares. */
function animationShorthand(body: string): string {
  const match = body.match(/animation\s*:\s*([^;]+);/);
  return resolve(match?.[1] ?? '');
}

/* -------------------------------------------------------------------- tests */

describe('the holographic layer is wired into the HUD', () => {
  it('is imported by the stylesheet, exactly once, before any rule', () => {
    const imports = stylesCss.match(/@import\s+['"][^'"]+['"]\s*;/g) ?? [];
    const holoImports = imports.filter((line) => line.includes('holo.css'));
    expect(holoImports, 'the layer must be imported exactly once').toHaveLength(1);
    expect(holoImports[0]).toContain('./design/holo.css');

    // An @import after a rule is ignored by the browser, so the layer would
    // silently never load. The first block of the stylesheet bounds the import.
    const firstBlock = stylesCss.indexOf('{');
    expect(stylesCss.lastIndexOf('@import')).toBeLessThan(firstBlock);
  });

  it('is imported after the design tokens it builds on', () => {
    expect(stylesCss.indexOf('design/holo.css')).toBeGreaterThan(
      stylesCss.indexOf('design/tokens.css'),
    );
  });

  it('reaches the surfaces the HUD actually renders', () => {
    const sources = [topBarSource, leftPanelSource, bottomBarSource, settingsSource].join('\n');
    for (const surface of ['topbar', 'panel', 'bottombar', 'settings-dialog']) {
      expect(sources, `the HUD does not render .${surface}`).toContain(surface);
      expect(holoCss, `the layer does not style .${surface}`).toContain(`.${surface}`);
    }
  });
});

describe('the holographic palette', () => {
  const properties = tokenColours();

  it('registers every holographic colour in the token inventory', () => {
    for (const token of [...HOLO_TEXT_COLORS, ...HOLO_DECORATIVE_COLORS]) {
      expect(COLOR[token], `${token} is missing from the colour inventory`).toMatch(/^#[0-9a-f]{6}$/i);
      expect(CSS_VARIABLE[token]).toBe(HOLO_CSS_VARIABLE[token]);
      expect(CSS_VARIABLE[token]).toMatch(/^--mc-holo-[a-z-]+$/);
    }
  });

  it('registers every holographic colour in the stylesheet too', () => {
    for (const token of [...HOLO_TEXT_COLORS, ...HOLO_DECORATIVE_COLORS]) {
      const variable = HOLO_CSS_VARIABLE[token];
      expect(properties[variable], `${variable} is missing from tokens.css`).toBeDefined();
      expect(properties[variable]).toBe(COLOR[token].toLowerCase());
    }
  });

  it('introduces no colour of its own: every colour is a design token', () => {
    expect(holoCss, 'the layer must not carry a raw hex colour').not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
    expect(holoCss, 'the layer must not carry a raw rgb colour').not.toMatch(/\b(rgba?|hsla?)\s*\(/);

    const declared = declaredVariables();
    for (const match of holoCss.matchAll(/var\((--[a-z-]+)\)/g)) {
      const variable = match[1];
      if (variable.startsWith('--holo-')) continue;
      expect(
        declared.has(variable),
        `${variable} is used by the layer but the design system does not declare it`,
      ).toBe(true);
    }
  });

  it('keeps every holographic colour that may carry text at the AA target', () => {
    for (const token of HOLO_TEXT_COLORS) {
      const colour = holoColor(token);
      for (const ground of ['bgBase', 'bgSurface', 'bgSurfaceRaised'] as const) {
        const ratio = contrastRatio(colour, COLOR[ground]);
        expect(
          ratio,
          `${token} on ${ground} is ${ratio.toFixed(2)}:1, below the 4.5:1 target`,
        ).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it('leaves the decorative colours out of the text role', () => {
    for (const token of HOLO_DECORATIVE_COLORS) {
      expect(HOLO_TEXT_COLORS).not.toContain(token);
      expect(HOLO_CSS_VARIABLE[token]).toMatch(/^--mc-holo-/);
    }
  });

  it('never restyles text, so the declared text colours do not change', () => {
    // A text colour would be a bare "color:" property. "border-color:" and
    // "background-color:" are not, and are deliberately not matched here.
    //
    // This says nothing about the backdrop: the panels behind a text do become
    // translucent, so a ratio measured on a rendered panel moves a little. The
    // design-token test measures the declared pairs against their AA target,
    // and that is where the contrast is proved.
    expect(holoCss, 'the layer must not set a text colour').not.toMatch(/(?:^|[;{ \n])color\s*:/);
  });
});

describe('the motion of the layer', () => {
  const reducedMotion = atRuleBody(holoCss, '@media (prefers-reduced-motion: reduce)');

  it('has a reduced-motion block', () => {
    expect(reducedMotion, 'the layer must switch its motion off on request').not.toBe('');
  });

  it('gates every animation it defines', () => {
    const animated = animatedRules();
    expect(animated.length, 'the layer defines no animation at all').toBeGreaterThan(0);

    const gated = new Set<string>();
    for (const rule of styleRules(reducedMotion)) {
      expect(rule.body, `\`${rule.selector}\` does not switch its motion off`).toMatch(
        /animation\s*:\s*none\s*!important/,
      );
      for (const selector of rule.selector.split(',').map((part) => part.trim())) {
        gated.add(selector);
      }
    }

    for (const rule of animated) {
      for (const selector of rule.selector.split(',').map((part) => part.trim())) {
        expect(
          gated,
          `\`${selector}\` animates but is not switched off under prefers-reduced-motion`,
        ).toContain(selector);
      }
    }
  });

  it('switches its transitions off on request as well', () => {
    // The layer's hover transition is killed by the stylesheet's own global
    // rule, which reaches it because every transition is switched off.
    const stylesReducedMotion = atRuleBody(stylesCss, '@media (prefers-reduced-motion: reduce)');
    expect(stylesReducedMotion).toMatch(/transition\s*:\s*none\s*!important/);
  });

  it('defines every keyframe it uses', () => {
    const defined = new Set([...holoCss.matchAll(/@keyframes\s+([a-z-]+)/g)].map((match) => match[1]));
    expect(defined.size).toBeGreaterThan(0);

    for (const rule of animatedRules()) {
      const name = animationShorthand(rule.body).split(/\s+/)[0];
      expect(defined, `\`${name}\` has no keyframes`).toContain(name);
    }
  });

  it('moves slowly: every animation is at least the slowest allowed pace', () => {
    const budget = Object.values(HOLO_MOTION);
    for (const rule of animatedRules()) {
      const resolved = animationShorthand(rule.body);
      const duration = resolved.match(/(\d+(?:\.\d+)?)s\b/);
      expect(duration, `\`${rule.selector}\` has no duration`).not.toBeNull();

      const seconds = Number(duration?.[1]);
      expect(
        seconds * 1000,
        `\`${rule.selector}\` runs for ${seconds}s, under the ${HOLO_MIN_MOTION_MS}ms floor`,
      ).toBeGreaterThanOrEqual(HOLO_MIN_MOTION_MS);
      expect(budget, `\`${rule.selector}\` spends a pace the inventory does not name`).toContain(seconds);
    }
  });

  it('never strobes: no stepped timing and no fast iteration', () => {
    for (const rule of animatedRules()) {
      const resolved = animationShorthand(rule.body);
      expect(resolved, `\`${rule.selector}\` uses a stepped timing function`).not.toMatch(/steps\(/);
      const iterations = resolved.match(/\b(\d+)\b/);
      if (iterations) {
        expect(Number(iterations[1]), `\`${rule.selector}\` iterates too fast`).toBe(1);
      }
    }
  });

  it('spends only the paces the inventory names', () => {
    const properties = ownProperties();
    expect(properties['--holo-motion-drift']).toBe(`${HOLO_MOTION.drift}s`);
    expect(properties['--holo-motion-scan']).toBe(`${HOLO_MOTION.scan}s`);
    expect(properties['--holo-motion-breath']).toBe(`${HOLO_MOTION.breath}s`);
    expect(properties['--holo-motion-sheen']).toBe(`${HOLO_MOTION.sheen}s`);
  });

  it('declares the geometry the inventory lists', () => {
    const properties = ownProperties();
    for (const variable of HOLO_GEOMETRY) {
      expect(properties[variable], `${variable} is not declared by the layer`).toBeDefined();
    }
  });
});

describe('the hologram itself', () => {
  it('has a parallax grid behind the console', () => {
    const ground = styleRules(holoCss).find((rule) => rule.selector.includes('body::before'));
    expect(ground, 'the layer has no ground behind the console').toBeDefined();
    expect(ground?.body, 'the grid must not scroll with the console').toContain('position: fixed');
    expect(ground?.body).toContain('--holo-grid-step');
    expect(ground?.body).toContain('--mc-holo-grid');
    expect(ground?.body).toContain('animation');
  });

  it('has a scanline above the console', () => {
    const scanline = styleRules(holoCss).find((rule) => rule.selector.includes('body::after'));
    expect(scanline, 'the layer has no scanline').toBeDefined();
    expect(scanline?.body).toContain('repeating-linear-gradient');
    expect(scanline?.body).toContain('--holo-scan-period');
    expect(scanline?.body).toContain('--mc-holo-scan');
  });

  it('has glass panels with a glow', () => {
    expect(holoCss).toContain('backdrop-filter');
    expect(holoCss).toContain('box-shadow');
    expect(holoCss).toContain('color-mix');
  });

  it('never lets the pointer through to a decorative layer', () => {
    const overlays = styleRules(holoCss).filter(
      (rule) => rule.selector.includes('::before') || rule.selector.includes('::after'),
    );
    expect(overlays.length).toBeGreaterThan(0);
    for (const overlay of overlays) {
      expect(overlay.body, `\`${overlay.selector}\` would swallow clicks`).toContain(
        'pointer-events: none',
      );
    }
  });

  it('uses only the holographic colours the inventory registers', () => {
    const referenced = new Set(
      [...holoCss.matchAll(/var\((--mc-holo-[a-z-]+)\)/g)].map((match) => match[1]),
    );
    const allowed = new Set(
      [...HOLO_TEXT_COLORS, ...HOLO_DECORATIVE_COLORS].map(
        (token) => HOLO_CSS_VARIABLE[token as HoloColorToken],
      ),
    );
    for (const variable of referenced) {
      expect(allowed, `${variable} is not a registered holographic colour`).toContain(variable);
    }
  });
});
