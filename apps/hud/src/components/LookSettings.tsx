import { useEffect, useState } from 'react';

import {
  BACKGROUNDS,
  CENTRES,
  DEFAULT_LOOK,
  MODULE_PANELS,
  MOTIONS,
  PALETTES,
  PANEL_STYLES,
  checkAccent,
  moduleOn,
  type Look,
} from '../design/look';

// Original Mark LVIII accent names and values, FatihMakes © 2026, CC BY-NC 4.0.
// Adapted from gui/look.py into M-CORE's existing contrast-checked LOOK editor.
// https://github.com/FatihMakes/Mark-LVIII/blob/87ae1c6c50acbbee19020fe646b0f04512a70635/gui/look.py#L437-L439
// https://creativecommons.org/licenses/by-nc/4.0/
const MARK_ACCENTS = [
  ['Cyan', '#00d4ff'], ['Ice', '#8fe3ff'], ['Emerald', '#00ffa3'],
  ['Gold', '#ffc233'], ['Crimson', '#ff3b5c'], ['Violet', '#a879ff'], ['White', '#d8e6ee'],
] as const;

interface LookSettingsProps {
  look: Look;
  /** The operating system's motion preference. It is the ceiling, never a suggestion. */
  prefersReducedMotion: boolean;
  onChange: (look: Look) => void;
}

/**
 * LOOK: the appearance the owner chooses.
 *
 * Every control applies live - there is no "apply" button and nothing is saved
 * anywhere else. The colour the owner types is measured before it is accepted, and the
 * motion level says plainly that the operating system's preference is the ceiling.
 */
export function LookSettings({ look, prefersReducedMotion, onChange }: LookSettingsProps) {
  const [accent, setAccent] = useState(look.accent);
  const check = checkAccent(accent);

  useEffect(() => {
    setAccent(look.accent);
  }, [look.accent]);

  const update = (patch: Partial<Look>) => onChange({ ...look, ...patch });

  return (
    <section className="look-settings" aria-labelledby="settings-look">
      <h3 id="settings-look">LOOK</h3>
      <p className="muted">
        Applied as you choose it, and kept on this PC. Nothing here sends a request.
      </p>

      <fieldset className="look-field">
        <legend>Centre</legend>
        {CENTRES.map((item) => (
          <label key={item.id} className="look-choice">
            <input
              type="radio"
              name="look-centre"
              value={item.id}
              checked={look.centre === item.id}
              onChange={() => update({ centre: item.id })}
            />
            <span>{item.label}</span>
          </label>
        ))}
      </fieldset>

      <fieldset className="look-field">
        <legend>Colour</legend>
        {PALETTES.map((item) => (
          <label key={item.id} className="look-choice">
            <input
              type="radio"
              name="look-palette"
              value={item.id}
              checked={look.palette === item.id}
              onChange={() => update({ palette: item.id })}
            />
            <span className="look-swatch" style={{ background: item.accent }} aria-hidden="true" />
            <span>{item.label}</span>
          </label>
        ))}
        <label className="look-choice">
          <input
            type="radio"
            name="look-palette"
            value="custom"
            checked={look.palette === 'custom'}
            onChange={() => update({ palette: 'custom' })}
          />
          <span>Your own colour</span>
        </label>
        {look.palette === 'custom' && (
          <div className="look-custom">
            <label htmlFor="look-accent">Your colour</label>
            <input
              id="look-accent"
              type="color"
              value={/^#[0-9a-fA-F]{6}$/.test(accent) ? accent : DEFAULT_LOOK.accent}
              onChange={(event) => {
                const value = event.target.value;
                setAccent(value);
                if (checkAccent(value).ok) update({ accent: value });
              }}
            />
            <input
              type="text"
              value={accent}
              aria-label="Your colour as a hex value"
              onChange={(event) => {
                const value = event.target.value;
                setAccent(value);
                if (checkAccent(value).ok) update({ accent: value });
              }}
            />
            <p className={check.ok ? 'look-check' : 'look-check warn'} role="status">
              {check.ok
                ? `Accepted: ${check.reason}.`
                : `Not accepted: ${check.reason}. The colour stays as it was.`}
            </p>
          </div>
        )}
      </fieldset>

      <fieldset className="look-field">
        <legend>Mark 58 accents</legend>
        <div className="chip-row">
          {MARK_ACCENTS.map(([label, colour]) => (
            <button type="button" className="chip" key={colour}
              aria-pressed={look.palette === 'custom' && look.accent.toLowerCase() === colour}
              disabled={!checkAccent(colour).ok}
              onClick={() => update({ palette: 'custom', accent: colour })}>
              <span className="look-swatch" style={{ background: colour }} aria-hidden="true" />
              {label}
            </button>
          ))}
        </div>
        <p className="muted">Original accents by FatihMakes · CC BY-NC 4.0</p>
      </fieldset>

      <fieldset className="look-field">
        <legend>Panels</legend>
        {PANEL_STYLES.map((item) => (
          <label key={item.id} className="look-choice">
            <input
              type="radio"
              name="look-panels"
              value={item.id}
              checked={look.panels === item.id}
              onChange={() => update({ panels: item.id })}
            />
            <span>{item.label}</span>
          </label>
        ))}
      </fieldset>

      <fieldset className="look-field">
        <legend>Panels shown</legend>
        {MODULE_PANELS.map((panel) => (
          <label key={panel.id} className="look-choice">
            <input
              type="checkbox"
              checked={moduleOn(look.modules, panel.id)}
              onChange={(event) =>
                onChange({ ...look, modules: { ...look.modules, [panel.id]: event.target.checked } })}
            />
            <span>{panel.label}</span>
          </label>
        ))}
      </fieldset>

      <fieldset className="look-field">
        <legend>Background</legend>
        {BACKGROUNDS.map((item) => (
          <label key={item.id} className="look-choice">
            <input
              type="radio"
              name="look-background"
              value={item.id}
              checked={look.background === item.id}
              onChange={() => update({ background: item.id })}
            />
            <span>{item.label}</span>
          </label>
        ))}
      </fieldset>

      <fieldset className="look-field">
        <legend>Motion</legend>
        {MOTIONS.map((item) => (
          <label key={item.id} className="look-choice">
            <input
              type="radio"
              name="look-motion"
              value={item.id}
              checked={look.motion === item.id}
              onChange={() => update({ motion: item.id })}
            />
            <span>{item.label}</span>
          </label>
        ))}
        <p className="muted">
          {prefersReducedMotion
            ? 'This system asks for reduced motion, so the HUD stays still whatever is chosen here.'
            : 'Less motion is always allowed; more motion than the system allows is not.'}
        </p>
      </fieldset>

      <fieldset className="look-field">
        <legend>Finishing</legend>
        {([
          ['glow', 'Glow on the core'],
          ['glass', 'Glass on the panels'],
          ['parallax', 'Parallax behind the panels'],
          ['scanlines', 'Scanlines'],
          ['startUpBuild', 'Build the panels at start-up'],
        ] as const).map(([key, label]) => (
          <label key={key} className="look-choice">
            <input
              type="checkbox"
              checked={look[key]}
              onChange={(event) => update({ [key]: event.target.checked } as Partial<Look>)}
            />
            <span>{label}</span>
          </label>
        ))}
      </fieldset>

      <button type="button" className="btn small" onClick={() => onChange(DEFAULT_LOOK)}>
        Restore the default look
      </button>
    </section>
  );
}
