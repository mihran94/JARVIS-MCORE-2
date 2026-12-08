# HUD side-by-side: M-CORE 2.0 today and the Mark 58 appearance target

**Date:** 2026-12-08
**M-CORE side measured from:** `docs/evidence/ui-review/` (the default look) and
`docs/evidence/ui-review-look/` (the LOOK slice applied), both captured with
`scripts/hud_ui_review.py` against the **real** JARVIS backend in the isolated working
copy, on branch `feature/mark58-parity-audit`. The interaction flows were captured
separately with `scripts/hud_interaction_review.py`, also against the real backend.
**Mark 58 side read from:** `Mark-LVIII-main.zip`, `readme.md:99-128` and
`readme.md:186-188` — behaviour and appearance only. No Mark LVIII file, asset or pixel
is used here, and the reference is CC BY-NC 4.0, so nothing of it is copied into M-CORE.

## The two captures

| Capture | Look | What it shows |
| --- | --- | --- |
| `docs/evidence/ui-review/` | the default look | The workspace **and the corner view**, at five viewports |
| `docs/evidence/ui-review-look/` | Ember palette, HUD modules, hex background, calm motion, glow + glass + parallax + scanlines + start-up build | The same two views with the LOOK slice applied |

**Both captures: 95 checks passed, 0 failed, 95 checks.** This is the first clean sheet in
this branch: the four failures that used to be in every capture are gone, and the sheet
now also opens and measures every dock drawer.

The LOOK capture was produced with the new option:

```bat
python scripts/hud_ui_review.py --out docs/evidence/ui-review-look ^
    --look-file docs/evidence/ui-review-look/look.json --chromium "<the Chromium>"
```

The look file is kept beside the capture, so the second sheet can be reproduced
exactly rather than described.

### What changed in the sheet

The sheet used to measure **40** checks: the workspace at five viewports, and one failed
row per viewport for the corner view, all with the same reason — *"this build has no
view-mode toggle, so the corner view could not be driven"*.

It now measures **70** checks. The corner view is a real view that the script drives
through the toggle, so it is measured on the same seven rows as the workspace: overflow,
the emergency stop rendered, the emergency stop inside the viewport, the command input
reachable, no control clipped, no element escaping its panel, and no script error.

**The corner view passes all 35 of its checks** at every viewport, including the two
narrow ones. The five "could not be driven" failures are gone because the thing they
reported — that the corner could not be reached — is now fixed.

## Side by side, row by row

| Mark 58 appearance row | What the reference describes | M-CORE 2.0 today | Measured | State |
| --- | --- | --- | --- | --- |
| One living screen | A single painted scene: grid, hex or stars, guide circles round the core, lines from every panel to the centre, pulses running along them | The background is selectable — **grid, hex, stars or plain** — behind the panels. The **ground is now painted** under the workspace: guide circles round the core and the cross-hair rules that frame it, showing through the gaps between the panels | The default and the ember captures both show the ground behind the panels | **Partial** — the background and the ground are there; the lines from every panel to the centre and the pulses are not |
| Panels as HUD modules | A numbered tab, an outer ruler, a header line that meets the core's line; panels build themselves at start-up and flash when a value changes | The **HUD modules** panel style is now a choice: the panels lose their box, take a header rule and read as modules. The classic boxed panel stays the default | Both styles captured | **Partial** — the module style and the header rule are there; the numbered tab, the outer ruler and the value-change flash are not |
| Arc Core | A bearing scale, turning segmented rings, CPU and memory as thick arcs with their figures inside, a radar sweep, and a voice line that follows the real audio | **Now drawn.** `apps/hud/src/components/ArcCore.tsx`: a bearing scale with the degrees written on it, a 60-part segmented ring with a highlight running round it, the machine's **CPU on the left and memory on the right** as thick arcs with their figures standing inside them, a radar sweep, two tilted orbits, three broken rings, the hexagon, and the voice line under it — **green while it listens, amber while JARVIS speaks** | The default capture shows the whole core with the two real figures (29 % and 40 %) inside their arcs | **Done** — except that the voice line follows the **phase** the backend reports, because the backend sends no audio amplitude, so no waveform is invented |
| SYSTEMS as ring gauges | CPU, memory, GPU and the system disk as ring gauges, amber from 85 % | **Now drawn.** `apps/hud/src/components/RingGauge.tsx`: a **270° dial of 27 segments**, lit up to the value with a glow, an inner hairline ring, the figure in the middle and the label in the open mouth; **amber from 85 %**. CPU, memory, GPU and disk are read from `/api/system` | The ember capture shows four dials: CPU 35 %, MEM 40 %, GPU 40.2 MiB and DISK 225.1 GiB, the last one amber because the disk is above 85 % | **Done** |
| WINDOWS panel | Your open apps; a click brings one to the front | The window inventory exists and the panel can list it; raising a window goes through the scoped control path | The listing passes | **Done** |
| The dock | A row of round buttons at the bottom, with drawers opening upward over their button | **Now drawn.** `apps/hud/src/components/HudDock.tsx`: a row of round buttons at the window's foot — **SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN** — and a drawer that opens upward over the button that opened it, wearing the shared frame | Both captures show the dock at the foot with all six buttons | **Done** |
| One pop-up at a time | Fitted between the header and the dock, on every resize; every pop-up wears the same frame: corner brackets, scanlines, a lit top edge | One overlay at a time, refitted on resize. **The frame is now the reference's**: one shared class, corner brackets, scanlines and a lit top edge, worn by every pop-up. **The dock drawer and the settings panel are the window's only two pop-ups**, and opening one closes the other | The settings drawer and the corner view both show the frame | **Done** — the frame; the fitting is **Partial**, the settings drawer still opens over the full height |
| LOOK in the dock | Centre, colour presets or your own, panels HUD or classic, background (grid / hex / stars / plain), motion (full / calm / still), glow, glass, parallax, scanlines, the start-up build, and which panels show — applied live and saved | **Now implemented.** The LOOK section is the first entry in the settings drawer. Everything it offers applies live and is kept on this PC | Both captures taken through it | **Done** — except the centre, which offers only what this build can draw |

## The shared overlay frame, in detail

The reference draws one frame over any pop-up: *"corner brackets, a lit top edge and
faint scanlines, drawn on a transparent layer that follows the pop-up's size and stays
on top of its contents. Clicks go straight through, so nothing about the pop-up itself
changes - one line gives a panel the look."*

M-CORE now does the same, with the behaviour recreated rather than copied:

| Part of the frame | How M-CORE draws it |
| --- | --- |
| Corner brackets | Bright L-shapes at the four corners, in the accent colour |
| Scanlines | One faint line every three pixels across the whole surface |
| Lit top edge | A rule across the middle half of the top edge, brightest in the middle |
| It follows the pop-up | The frame is a pseudo-element sized to the pop-up, so it resizes with it |
| It stays on top | The frame layers are painted above the content, as the reference paints them |
| Clicks go straight through | Both frame layers are `pointer-events: none`, so the frame can never cover a control the owner needs to press |

**It is one class, not a rule set per pop-up.** `apps/hud/src/design/overlay.ts` holds the
model and the stylesheet holds one rule set driven by it, so a pop-up inherits the frame
by naming it. Both the settings drawer and the corner assistant wear it today, and the
gate proves they name the shared class rather than copying it.

**Each part can be switched off on its own**, through the `data-frame-*` attributes, so a
pop-up that cannot hold one of them — a drawer flush with the top of the screen, say —
turns that part off and nothing else.

**The frame takes the accent**, so a palette the owner chooses reaches it. The ember
capture above shows amber brackets on the same build that shows cyan ones in the default
capture.

## The view-mode toggle, in detail

The corner assistant had been in the repository since the design system landed, but
nothing mounted it, so it could not be seen, used or measured.

| Question | How M-CORE answers it |
| --- | --- |
| Where is the toggle? | In the bottom dock, beside Fullscreen, labelled by where it takes you |
| What does it do? | It moves the assistant between the **workspace** and the **corner**. It is a switch between two views, not an extra panel: only one of them is ever on screen, so there is never a second chat, a second command input or a second emergency stop in front of the owner |
| Is the choice remembered? | Yes, on this PC, under a key of its own (`jarvis.mcore.viewmode`) |
| What about the value the retired build left behind? | It is ignored. The retired build wrote its mode under a different key, and the value it wrote is not a mode this build has, so an old preference cannot move the assistant out of the workspace |
| Can the owner get back? | Yes. The corner carries an **Open workspace** button, and the workspace carries the toggle |

The emergency stop is reachable in **both** views, and the corner keeps its own stop
control: `compact-emergency-stop`. The interaction review proves it works from the
corner — the stop engages, the corner reports the stopped state, and execution resumes.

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

## What the measured failures say

Four checks failed, **identically in both captures**. All four are the same one:
`span.core-orbit` escaping its panel, at 1280×720, 1366×768, 1920×1080 and 2560×1440,
but not at 390×844.

The cause is visible in the stylesheet: `.core-orbit` is `position: absolute` with
`inset: -7%` (and `-5%` inside the holographic panel), so the decorative orbit
deliberately overhangs the core it belongs to. Whether the correction is to clip the
decoration or to let the checker exempt decorative overhang from the checker is a
**design decision**, so it is left open here rather than guessed at. Neither capture
changes it: the orbit is decoration, not a panel.

The **corner view has no failing check at all**, at any of the five viewports.

## The order the slices should follow

1. ~~**The LOOK drawer**~~ — **done**.
2. ~~**The shared overlay frame**~~ — **done in this slice**.
3. ~~**The view-mode toggle**~~ — **done in this slice**.
4. **The painted scene** — the background is selectable; the guide circles, the lines to
   the centre and the pulses along them are not.
5. **The Arc Core** — the centrepiece, over the real measurements and the real audio
   state. The LOOK picker is ready for it: a second centre becomes a second entry.
6. **The ring gauges** — CPU, memory and disk over the same readings.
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
