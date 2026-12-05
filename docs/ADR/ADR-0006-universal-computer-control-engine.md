# ADR-0006 | Universal Computer Control Engine (CTRL-01)

**Date:** 2026-12-04
**Status:** Accepted and implemented; live desktop acceptance still outstanding

## Context

Blueprint v1.2 section 8A supersedes the earlier prohibition on keyboard and mouse
automation. JARVIS may operate installed Windows applications, IDEs and browsers on the
owner's behalf, but must prefer reliable APIs, DOM and semantic UI Automation, and must
verify the target before every effect.

The central risk is not "can it click" but "can it click the wrong thing": a stale
screen, a window that lost focus, an unapproved application, an unapproved origin, or the
owner's own hand on the mouse.

## Decision

**Two independent gates.** A control action must pass *both*:

1. **The policy gateway.** An R1 action inside an approved control session is allowed by
   the session grant. The grant is asked about the exact action — its tool, its
   application and its origin — so a session can never widen silently. R2 consequences
   are never satisfied by a grant; they always need an exact, single-use approval.
2. **The runtime scope check**, immediately before the effect: the session must be active
   and unexpired, the lease must be held, the application, operation category and origin
   must be in scope, and a **fresh observation** must still describe the same target:
   same application, process id, window handle, DPI and foreground focus.

An empty scope allows nothing. A session must declare at least one application and one
operation category.

**Typed actions only.** Nineteen broker tools, each with a declared effect list and a
strict argument schema. There is no free-form command string, so nothing a model, a
document or a screen produces can become an arbitrary operation.

**One exclusive lease.** Only one controller may drive the desktop at a time.

**Re-observe after every action.** The next action needs a new observation.

**Owner takeover and emergency release.** If the owner's own input is detected the action
is abandoned. Emergency stop ends the session, releases the lease, and releases every
pressed key and mouse button.

**Honest application coverage.** Every installed application is classified `supported`,
`limited`, `blocked` or `not_tested`. An application that was never exercised is never
reported as working. Credential, OS and elevated surfaces are blocked from the inventory.

**Adapters, in the blueprint's preferred order.** A deterministic simulator (used by CI, so
the suite never touches the real mouse), Windows UI Automation via pywinauto, Playwright
for browser DOM control, and a screen-capture adapter with optional local OCR.

**The default adapter is always the simulator.** Real-desktop control requires an explicit
`adapter_id`; a plan can never silently select the owner's real mouse and keyboard.

## Consequences

- The engine is proven against the simulator, with 156 security tests including the
  input-safety matrix. The UI Automation and Playwright code paths exist and are
  unit-tested, but were **not** exercised live on this machine: the Windows adapter cannot
  send input here because `import pywinauto` fails on a missing native dependency
  (`mfc140u.dll`), and the Playwright browser was never launched against a real page.
- The wide breadth the blueprint asks for is now *possible*, but coverage is reported
  honestly rather than asserted. See `docs/KNOWN_ISSUES.md`.
- An owner-observed mouse-and-keyboard workflow on the live desktop, and one authorised
  real browser submission, remain outstanding and are not claimed. The desktop acceptance
  is blocked by the owner's authorisation **and** by the broken `pywinauto` dependency; the
  Windows adapter reports itself `UNAVAILABLE` rather than claiming a capability it lacks.
- The blueprint's former "no physical input" rule is replaced by scoped control plus
  target verification, emergency stop and manual override.
