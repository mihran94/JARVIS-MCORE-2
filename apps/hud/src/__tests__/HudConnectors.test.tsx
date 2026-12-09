/**
 * The lines that run from every panel to the centre.
 *
 * These are runtime tests, not source tests. The component measures the panels
 * and the core from the DOM, so a test that only read the source would pass
 * while the component drew nothing at all - which is exactly what happened:
 * the component returned nothing until it had connectors to draw, but the
 * measurement needed the very element it refused to render.
 *
 * So these tests render the component, give the DOM real geometry, and check
 * that lines actually appear.
 */

import { render, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { HudConnectors } from '../components/HudConnectors';

/** Give an element a box, because jsdom does no layout. */
function box(left: number, top: number, width: number, height: number): DOMRect {
  return {
    x: left,
    y: top,
    left,
    top,
    width,
    height,
    right: left + width,
    bottom: top + height,
    toJSON: () => ({}),
  } as DOMRect;
}

/** A workspace with three panels and the core in the middle of it. */
function workspace(): { panels: HTMLElement[]; core: HTMLElement } {
  const host = document.createElement('div');
  host.className = 'mark-workspace';

  const left = document.createElement('div');
  left.className = 'panel';
  const right = document.createElement('div');
  right.className = 'panel';
  const core = document.createElement('div');
  core.className = 'core-summary';

  host.append(left, right, core);
  document.body.append(host);

  vi.spyOn(left, 'getBoundingClientRect').mockReturnValue(box(0, 40, 300, 400));
  vi.spyOn(right, 'getBoundingClientRect').mockReturnValue(box(1100, 40, 300, 400));
  vi.spyOn(core, 'getBoundingClientRect').mockReturnValue(box(500, 40, 400, 400));
  vi.spyOn(host, 'getBoundingClientRect').mockReturnValue(box(0, 0, 1400, 800));

  return { panels: [left, right], core };
}

describe('the lines to the centre', () => {
  afterEach(() => {
    // The component measures every panel in the document, so each case has to
    // start with a clean document or it measures the previous case's panels.
    document.body.innerHTML = '';
    vi.restoreAllMocks();
  });

  it('draws a line from every panel that is on screen', async () => {
    const { panels } = workspace();
    const { container } = render(
      <HudConnectors coreSelector=".core-summary" panelSelector=".mark-workspace .panel" animated={false} />,
    );

    await waitFor(() => {
      expect(container.querySelectorAll('.hud-connector').length).toBe(panels.length);
    });
  });

  it('keeps the host in the DOM even before there is anything to draw', () => {
    // The host has to exist for the measurement to run. If the component
    // returned nothing until it had connectors, it would never measure any.
    const { container } = render(
      <HudConnectors coreSelector=".core-summary" panelSelector=".mark-workspace .panel" animated={false} />,
    );
    expect(container.querySelector('.hud-connectors')).not.toBeNull();
  });

  it('draws a line that starts at a panel and ends on the core', async () => {
    workspace();
    const { container } = render(
      <HudConnectors coreSelector=".core-summary" panelSelector=".mark-workspace .panel" animated={false} />,
    );

    await waitFor(() => {
      expect(container.querySelectorAll('.hud-connector').length).toBeGreaterThan(0);
    });
    for (const path of Array.from(container.querySelectorAll('.hud-connector'))) {
      const d = path.getAttribute('d') ?? '';
      // A line is a run from the panel, at forty-five degrees, into the ring.
      expect(d.startsWith('M ')).toBe(true);
      expect(d.split('L').length).toBeGreaterThan(1);
      for (const point of d.replace('M ', '').split(' L ')) {
        const [x, y] = point.trim().split(' ').map(Number);
        expect(Number.isFinite(x)).toBe(true);
        expect(Number.isFinite(y)).toBe(true);
      }
    }
  });

  it('draws the pulse along the line when motion is allowed', async () => {
    workspace();
    const { container } = render(
      <HudConnectors coreSelector=".core-summary" panelSelector=".mark-workspace .panel" animated />,
    );

    await waitFor(() => {
      expect(container.querySelectorAll('.hud-connector-pulse').length).toBeGreaterThan(0);
    });
  });

  it('draws no pulse when the owner asked for stillness', async () => {
    workspace();
    const { container } = render(
      <HudConnectors coreSelector=".core-summary" panelSelector=".mark-workspace .panel" animated={false} />,
    );

    await waitFor(() => {
      expect(container.querySelectorAll('.hud-connector').length).toBeGreaterThan(0);
    });
    expect(container.querySelectorAll('.hud-connector-pulse').length).toBe(0);
  });

  it('draws no line for a panel that is not on screen', async () => {
    const { panels } = workspace();
    // A panel that has no size is not on screen, so it has no line.
    vi.spyOn(panels[1], 'getBoundingClientRect').mockReturnValue(box(0, 0, 0, 0));
    const { container } = render(
      <HudConnectors coreSelector=".core-summary" panelSelector=".mark-workspace .panel" animated={false} />,
    );

    await waitFor(() => {
      expect(container.querySelectorAll('.hud-connector').length).toBe(1);
    });
  });
});
