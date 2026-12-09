import { describe, expect, it } from 'vitest';

import {
  DEFAULT_OVERLAY_FRAME,
  OVERLAY_FRAME_CLASS,
  OVERLAY_FRAME_PARTS,
  overlayFrameAttribute,
} from '../design/overlay';

describe('the shared overlay frame', () => {
  it('is one class, worn by every pop-up', () => {
    expect(OVERLAY_FRAME_CLASS).toBe('mc-overlay-frame');
  });

  it('has the three parts the reference names', () => {
    expect(OVERLAY_FRAME_PARTS).toEqual(['brackets', 'scanlines', 'lit-edge']);
  });

  it('switches every part on by default', () => {
    const attribute = overlayFrameAttribute();
    expect(attribute).toEqual({
      'data-frame-brackets': 'on',
      'data-frame-scanlines': 'on',
      'data-frame-lit-edge': 'on',
    });
  });

  it('switches off only the part a pop-up cannot hold', () => {
    const attribute = overlayFrameAttribute({ 'lit-edge': false });
    expect(attribute['data-frame-lit-edge']).toBe('off');
    expect(attribute['data-frame-brackets']).toBe('on');
    expect(attribute['data-frame-scanlines']).toBe('on');
  });

  it('wears every part when the default is used', () => {
    const attribute = overlayFrameAttribute(DEFAULT_OVERLAY_FRAME);
    expect(Object.values(attribute)).not.toContain('off');
  });
});
