# HUD side-by-side: M-CORE 2.0 today and the Mark 58 appearance target

**Date:** 2026-12-08
**M-CORE side measured from:** `docs/evidence/ui-review/ui-review.md` and the five
screenshots beside it, captured with `scripts/hud_ui_review.py` against the **real**
JARVIS backend in the isolated working copy, on branch
`feature/mark58-parity-audit`.
**Mark 58 side read from:** `Mark-LVIII-main.zip`, `readme.md:99-128` and `readme.md:186-188`
— behaviour and appearance only. No Mark LVIII file, asset or pixel is used here, and
the reference is CC BY-NC 4.0, so nothing of it is copied into M-CORE.

## The screens that were measured

| Screenshot | Viewport | What it shows |
| --- | --- | --- |
| `workspace-1280x720.png` | 1280×720 | The one-window workspace at the smallest desktop viewport |
| `workspace-1366x768.png` | 1366×768 | The common laptop viewport |
| `workspace-1920x1080.png` | 1920×1080 | Full HD |
| `workspace-2560x1440.png` | 2560×1440 | QHD |
| `workspace-390x844.png` | 390×844 | The narrow viewport |
| `contact-sheet.svg` | — | All of the above in one sheet |

**Measured result: 31 checks passed, 9 failed, 40 checks.** The failures are named
below; they are not hidden and they are not caused by this slice.

## Side by side, row by row

| Mark 58 appearance row | What the reference describes | M-CORE 2.0 today | Measured | Next slice |
| --- | --- | --- | --- | --- |
| One living screen | A single painted scene: grid, hex or stars, guide circles round the core, lines from every panel to the centre, pulses running along them | A dark gradient workspace with the core in the header; no painted scene, no guide circles, no lines to the centre | The scene is **absent** | Paint the scene behind the panels as one layer, with the reduced-motion contract honoured |
| Panels as HUD modules | A numbered tab, an outer ruler, a header line that meets the core's line; panels build themselves at start-up and flash when a value changes | Numbered panels and a header line exist; the classic boxed panel is still the only presentation | Structure **PASS** | The build-up and the value-change flash, with motion levels full / calm / still |
| Arc Core | A bearing scale, turning segmented rings, CPU and memory as thick arcs with their figures inside, a radar sweep, and a voice line that follows the real audio | A core in the header with rings, an orbit, a meridian and a platform; **no bearing scale, no CPU/memory arcs, no radar sweep, no audio line** | The core is present; the arcs are **absent** | The Arc Core centrepiece, driven by the measured CPU/memory and the real voice state |
| SYSTEMS as ring gauges | CPU, memory, GPU and the system disk as ring gauges, amber from 85 % | The measurements exist in `diagnostics/system_stats.py`; the HUD shows plain figures | The gauges are **absent** | Ring gauges over the real readings, with the amber threshold |
| WINDOWS panel | Your open apps; a click brings one to the front | The window inventory exists and the panel can list it; raising a window goes through the scoped control path, not a click injection | The listing **PASS** | The panel, with the raise path unchanged |
| The dock | A row of round buttons at the bottom — SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN — with drawers opening upward over their button | The bottom dock exists with round buttons; the drawers open over it | **PASS** | The LOOK and PLUGINS entries of the reference dock |
| One pop-up at a time | Fitted between the header and the dock, on every resize, fullscreen included; every pop-up wears the same frame: corner brackets, scanlines, a lit top edge | One overlay at a time, refitted on resize; the frame is not yet the reference's | One-at-a-time **PASS**; the frame is the next slice | The shared overlay frame |
| LOOK in the dock | Centre (Arc Core / Reactor / Face), colour presets, panels HUD or classic, background (grid / hex / stars / plain), motion (full / calm / still), glow, glass, parallax, scanlines, the start-up build, and which panels show — applied live and saved | Design tokens carry the palette and the reduced-motion contract is honoured; there is no LOOK surface | Tokens **PASS**; the LOOK surface is **absent** | The LOOK drawer, applied live, saved locally, and a chosen centre kept across restarts |

## What the measured failures say

Nine checks failed. They fall into two groups, and **neither is caused by this slice**.

**Five are the compact round** — one per viewport, all with the same reason: *"this
build has no view-mode toggle, so the corner view could not be driven"*. The current
HUD has no view-mode toggle, so the repository's own evidence tool cannot enter the
corner view. That is now recorded as a failed check with its reason instead of
aborting the capture.

**Four are `span.core-orbit` escaping its panel** — at 1280×720, 1366×768, 1920×1080
and 2560×1440, but not at 390×844. The cause is visible in the stylesheet: `.core-orbit`
is `position: absolute` with `inset: -7%` (and `-5%` inside the holographic panel), so
the decorative orbit deliberately overhangs the core it belongs to. Whether the
correction is to clip the decoration or to let the checker exempt decorative overhang
is a **design decision**, not a mechanical fix, so it is left open here rather than
guessed at.

## The order the slices should follow

1. **The LOOK drawer** — one settings surface that applies the centre, the colour, the
   background and the motion level live, honours `prefers-reduced-motion`, and keeps a
   chosen centre across restarts. It is the surface every other appearance row hangs
   off, so it comes first.
2. **The painted scene** — one backdrop layer behind the panels, with the motion level
   driving it.
3. **The Arc Core** — the centrepiece, over the real measurements and the real audio
   state.
4. **The ring gauges** — CPU, memory, GPU and disk over the same readings.
5. **The shared overlay frame** — corner brackets, scanlines and a lit top edge on every
   pop-up.
6. **The view-mode toggle** — so the corner view can be measured and captured like the
   workspace view.

Each slice must keep the sheet green on the rows it does not touch, and the sheet is
regenerated with the same command, in the same isolated copy, so the evidence is
comparable.

## What is not claimed

* The Mark 58 screens were **not** rendered. Rendering them needs PyQt6 and the
  reference's own dependencies, which are not installed here and must not be installed.
  The reference side of this table is read from its README and its `gui/` sources, not
  measured.
* No appearance row above is marked **PASS** on the strength of the reference. A row is
  only **PASS** when M-CORE's own measurement proves it.
* The live owner's screen was not used, and the daily application was never restarted.
