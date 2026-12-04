# ADR-0002 | React + TypeScript + Vite HUD, built after owner approval

**Date:** 2026-12-04
**Status:** Accepted and implemented

## Context

The blueprint specifies a React + TypeScript + Vite HUD. The owner's instruction was
explicit: *"Identify missing dependencies and request approval before installing them."*
Node.js v26.13.0 was present, but `react`, `vite` and `typescript` were not.

## Sequence

1. Phase 1 was first delivered with a **zero-dependency interim HUD** (`index.html`,
   `styles.css`, `app.js`) so the core could be demonstrated and launched with no install.
   That satisfied UI-01 without violating the approval rule.
2. The missing dependency was reported and approval was requested.
3. On approval, the React HUD was scaffolded in `apps/hud`, `npm install` was run, and the
   interim HUD was replaced. Its design was carried forward, not discarded.

## Decision

`apps/hud` is a Vite + React 19 + TypeScript project. The Python backend serves the built
`apps/hud/dist/` output; it never serves source. If `dist/` is absent the backend returns
HTTP 503 with an actionable page naming the exact build command, never a blank screen.

Resolved versions are locked in `apps/hud/package-lock.json`:

| Package | Version |
|---|---|
| react / react-dom | 19.3.1 |
| vite | 6.4.6 |
| @vitejs/plugin-react | 4.7.0 |
| typescript | 5.9.3 |
| vitest | 3.2.7 |
| @testing-library/react | 16.3.3 |
| esbuild | 0.25.12 |

## Rules the HUD still follows

- Every number and status comes from a backend response. Nothing is simulated or animated
  on a timer.
- A capability that does not exist in Phase 1 is labelled "not configured", never rendered
  as working. Mic, interrupt, file staging, news/weather and communication are all
  explicitly unavailable.
- All dynamic text goes through React text nodes, never `innerHTML`, so a goal or audit
  string cannot inject markup.
- `deriveCoreState()` is a pure function in `src/derive.ts`, unit tested without a DOM, so
  the "no invented state" rule is checkable in one place.

## Defects found by live browser verification and fixed

1. **First paint claimed the backend was unreachable.** `deriveCoreState` could not
   distinguish "nothing fetched yet" from "a fetch failed". Added a `loaded` flag; first
   paint now reads `Connecting to the backend…`.
2. **Primary task actions were clipped.** Approve, Deny and Run sat at the bottom of the
   scrolling centre panel, so their centre fell under the bottom bar and they could not be
   clicked. Added a sticky action bar at the top of the task-detail panel. Verified: the
   Run button is now clickable and the task completes.

The earlier vanilla-JS HUD had a third defect that React removes by construction: an
unconditional DOM rebuild on every poll made buttons go stale between inspect and click.
