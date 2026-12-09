/**
 * The shared overlay frame.
 *
 * Every pop-up in the HUD wears the same frame: corner brackets, scanlines and a
 * lit top edge. The reference draws that frame over any pop-up, on a layer that
 * follows the pop-up's size and never takes a click.
 *
 * The frame is expressed as a **class**, not as per-component rules, so a new
 * pop-up inherits it by naming it. The parts are separate custom properties, so a
 * pop-up can dim one of them without copying the whole frame.
 *
 * The frame is decoration. It carries no information that is not also in the
 * text, and it is drawn above the content with `pointer-events: none`, so it can
 * never cover a control or take a click.
 */

/** The class every pop-up names to wear the shared frame. */
export const OVERLAY_FRAME_CLASS = 'mc-overlay-frame';

/** The three parts of the frame, in the order the reference lists them. */
export const OVERLAY_FRAME_PARTS = ['brackets', 'scanlines', 'lit-edge'] as const;

export type OverlayFramePart = (typeof OVERLAY_FRAME_PARTS)[number];

/**
 * The parts a pop-up turns off.
 *
 * A pop-up that cannot hold one of them switches that part off, and only that
 * part.
 */
export type OverlayFrameOverrides = Partial<Record<OverlayFramePart, boolean>>;

/**
 * The attribute a pop-up carries to say which parts it wears.
 *
 * The stylesheet reads this, so the frame is one rule set driven by one attribute
 * rather than one rule set copied per component.
 */
export function overlayFrameAttribute(overrides: OverlayFrameOverrides = {}): Record<string, string> {
  const attribute: Record<string, string> = {};
  for (const part of OVERLAY_FRAME_PARTS) {
    attribute[`data-frame-${part}`] = overrides[part] === false ? 'off' : 'on';
  }
  return attribute;
}

/** The parts a pop-up wears by default: all of them. */
export const DEFAULT_OVERLAY_FRAME: OverlayFrameOverrides = {};
