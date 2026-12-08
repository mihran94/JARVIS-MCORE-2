# HUD side-by-side: M-CORE 2.0 today and the Mark 58 appearance target

**Date:** 2026-12-08
**M-CORE side measured from:** `docs/evidence/ui-review/` (the default look) and
`docs/evidence/ui-review-look/` (the LOOK slice applied), both captured with
`scripts/hud_ui_review.py` against the **real** JARVIS backend in the isolated working
copy, on branch `feature/mark58-parity-audit`.
**Mark 58 side read from:** `Mark-LVIII-main.zip`, `readme.md:99-128` and
`readme.md:186-188` — behaviour and appearance only. No Mark LVIII file, asset or pixel
is used here, and the reference is CC BY-NC 4.0, so nothing of it is copied into M-CORE.

## The two captures

| Capture | Look | What it shows |
| --- | --- | --- |
| `docs/evidence/ui-review/` | the default look | The one-window workspace at five viewports |
| `docs/evidence/ui-review-look/` | Ember palette, HUD modules, hex background, calm motion, glow + glass + parallax + scanlines + start-up build | The same workspace with the LOOK slice applied |

**Both captures: 31 checks passed, 9 failed, 40 checks.** The failures are identical in
the two captures and are named below; they are not caused by the LOOK slice.

The LOOK capture was produced with the new option:

```bat
python scripts/hud_ui_review.py --out docs/evidence/ui-review-look ^
    --look-file <the look as JSON> --chromium "<the Chromium>"
```

## Side by side, row by row

| Mark 58 appearance row | What the reference describes | M-CORE 2.0 today | Measured | State |
| --- | --- | --- | --- | --- |
| One living screen | A single painted scene: grid, hex or stars, guide circles round the core, lines from every panel to the centre, pulses running along them | The background is now selectable — **grid, hex, stars or plain** — behind the panels | The hex capture shows the scene behind the workspace | **Partial** — the background is there; the guide circles, the lines to the centre and the pulses are not |
| Panels as HUD modules | A numbered tab, an outer ruler, a header line that meets the core's line; panels build themselves at start-up and flash when a value changes | The **HUD modules** panel style is now a choice: the panels lose their box, take a header rule and read as modules. The classic boxed panel stays the default | Both styles captured | **Partial** — the module style and the header rule are there; the numbered tab, the outer ruler and the value-change flash are not |
| Arc Core | A bearing scale, turning segmented rings, CPU and memory as thick arcs with their figures inside, a radar sweep, and a voice line that follows the real audio | A core in the header with rings, an orbit, a meridian and a platform; **no bearing scale, no CPU/memory arcs, no radar sweep, no audio line** | The core is present; the arcs are absent | **Not yet** |
| SYSTEMS as ring gauges | CPU, memory, GPU and the system disk as ring gauges, amber from 85 % | The measurements exist in `diagnostics/system_stats.py`; the HUD shows plain figures | The gauges are absent | **Not yet** |
| WINDOWS panel | Your open apps; a click brings one to the front | The window inventory exists and the panel can list it; raising a window goes through the scoped control path | The listing passes | **Done** |
| The dock | A row of round buttons at the bottom, with drawers opening upward over their button | The bottom dock exists with round buttons and the drawers open over it | Passes | **Done** |
| One pop-up at a time | Fitted between the header and the dock, on every resize; every pop-up wears the same frame: corner brackets, scanlines, a lit top edge | One overlay at a time, refitted on resize; the frame is not yet the reference's | One-at-a-time passes | **Partial** |
| LOOK in the dock | Centre, colour presets or your own, panels HUD or classic, background (grid / hex / stars / plain), motion (full / calm / still), glow, glass, parallax, scanlines, the start-up build, and which panels show — applied live and saved | **Now implemented.** The LOOK section is the first entry in the settings drawer. Everything it offers applies live and is kept on this PC | Both captures taken through it | **Done** — except the centre, which offers only what this build can draw |

## The LOOK slice, in detail

`apps/hud/src/design/look.ts` holds the whole look, and
`apps/hud/src/components/LookSettings.tsx` is the drawer that changes it.

| Control | What it does | How it is proved |
| --- | --- | --- |
| Centre | Chooses the centrepiece. Only the centres this build can draw are offered, so the picker cannot promise a centre that does not exist | `look.test.ts` — the picker lists exactly the implemented centres |
| Colour | Four presets, or a colour the owner types | `look.test.ts` — every preset meets the contrast target; the Python gate measures the presets again with an independent WCAG implementation |
| Your own colour | A colour input and a hex field | `look.test.ts` — a colour that would not be read is refused, and the measured ratio is reported rather than a bare "no" |
| Panels | HUD modules or classic panels | Captured in both styles |
| Background | Grid, hex, stars or plain | Captured |
| Motion | Full, calm or still | `look.test.ts` and the Python gate — the operating system's preference is the ceiling, and the stylesheet really does stop the animations |
| Glow, glass, parallax, scanlines, start-up build | The finishing touches | Captured; parallax and the start-up build are switched off when the motion is still |
| Restore the default look | Puts the default back | — |

**The three rules the slice obeys.**

*Nothing is accepted untested.* Every preset colour is one the design system had already
measured, and a typed colour is measured before it is accepted. The Python gate
(`tests/security/test_hud_design_tokens.py`) re-measures all four presets with its own
WCAG implementation, so a preset can never quietly become unreadable.

*The operating system's motion preference wins.* `effectiveMotion` clamps the request, so
the HUD can ask for less motion than the system allows and never for more. The stylesheet
carries the `still` rule with `!important`, and a gate proves the rule is there and
really stops the animations.

*A choice already made is kept.* The look is stored under one key, and a stored look
that cannot be read is ignored field by field rather than allowed to break the HUD.

### A defect the slice exposed, and fixed

The first LOOK capture showed the ember palette **not** applied: the panels and the
background changed, but every accent stayed cyan. The cause was in the stylesheet, and
it was not the LOOK's fault.

`styles.css` carries a later `:root` block - the *"Final ZIP visual composition"* block -
that hard-codes `--accent: #22d3ee` and `--accent-2: #8b5cf6`. That block came **after**
the one that binds `--accent` to `var(--mc-accent-primary)`, so it silently overrode the
design system. Two consequences:

1. **The LOOK could not reach the HUD.** A palette change wrote `--mc-accent-primary`,
   but `--accent` was pinned to a literal, so the colour the owner picked never appeared.
2. **The colour the HUD painted was not the colour the system measures.** The contrast
   gate measures the token palette; the HUD was painting a different accent. The gate
   was measuring a colour that was not on screen.

The fix removes the two literal accent lines from that block, so the design tokens own
the accent again and the LOOK drives it through them. Measured in the browser after the
fix, with the ember palette seeded:

```
--mc-accent-primary : #ffb020     (the palette the owner chose)
--accent            : #ffb020     (what the HUD now paints)
panel border-top    : rgb(255, 176, 32)
```

The two captures now differ in colour as well as in layout: the default sheet is cyan
and the LOOK sheet is ember, from the same build.

## What the measured failures say

Nine checks failed, **identically in both captures**.

**Five are the compact round** — one per viewport, all with the same reason: *"this
build has no view-mode toggle, so the corner view could not be driven"*. The current
HUD has no view-mode toggle, so the repository's own evidence tool cannot enter the
corner view. That is recorded as a failed check with its reason instead of aborting the
capture.

**Four are `span.core-orbit` escaping its panel** — at 1280×720, 1366×768, 1920×1080
and 2560×1440, but not at 390×844. The cause is visible in the stylesheet: `.core-orbit`
is `position: absolute` with `inset: -7%` (and `-5%` inside the holographic panel), so
the decorative orbit deliberately overhangs the core it belongs to. Whether the
correction is to clip the decoration or to let the checker exempt decorative overhang
is a **design decision**, so it is left open here rather than guessed at. The LOOK
slice does not change it: the orbit is decoration, not a panel.

## The order the slices should follow

1. ~~**The LOOK drawer**~~ — **done in this slice**.
2. **The painted scene** — the background is selectable; the guide circles, the lines to
   the centre and the pulses along them are not.
3. **The Arc Core** — the centrepiece, over the real measurements and the real audio
   state. The LOOK picker is ready for it: a second centre becomes a second entry.
4. **The ring gauges** — CPU, memory, GPU and disk over the same readings.
5. **The shared overlay frame** — corner brackets, scanlines and a lit top edge.
6. **The view-mode toggle** — so the corner view can be measured like the workspace view.
7. **The HUD module details** — the numbered tab, the outer ruler and the value-change
   flash.

Each slice must keep the sheet green on the rows it does not touch, and the sheet is
regenerated with the same command, in the same isolated copy, so the evidence is
comparable.

## What is not claimed

* The Mark 58 screens were **not** rendered. Rendering them needs PyQt6 and the
  reference's own dependencies, which are not installed here and must not be installed.
  The reference side of this table is read from its README and its `gui/` sources, not
  measured.
* No appearance row is marked **Done** on the strength of the reference. A row is only
  **Done** when M-CORE's own measurement proves it.
* The live owner's screen was not used, and the daily application was never restarted.
