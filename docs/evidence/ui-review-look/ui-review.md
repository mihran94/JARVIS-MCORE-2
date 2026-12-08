# HUD UI review sheet

**Build commit:** `3bb4ef935778dc78c2dc40ee939a60b9b79b14a1`
**Rendered against:** http://127.0.0.1:62044/
**Source of the data:** the real JARVIS backend, started by this script

**Checks:** 66 passed, 4 failed, 70 total.

## Uncommitted changes at build time

The tree was not clean when this review was captured:

- ` M apps/hud/src/App.tsx`
- ` M apps/hud/src/__tests__/App.test.tsx`
- ` M apps/hud/src/__tests__/placement.test.ts`
- ` M apps/hud/src/components/BottomBar.tsx`
- ` M apps/hud/src/components/CompactCorner.tsx`
- ` M apps/hud/src/components/SettingsDialog.tsx`
- ` M apps/hud/src/design/placement.ts`
- ` M apps/hud/src/styles.css`
- ` M scripts/hud_interaction_review.py`
- ` M scripts/hud_ui_review.py`
- `?? apps/hud/src/__tests__/overlay.test.ts`
- `?? apps/hud/src/design/overlay.ts`
- `?? docs/evidence/ui-review-look/look.json`
- `?? tests/security/test_hud_overlay_frame.py`

## Measured results

| Viewport | Mode | Check | Result | Detail |
| --- | --- | --- | --- | --- |
| 1280x720 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1280 against clientWidth 1280 |
| 1280x720 | workspace | the emergency stop is rendered | PASS | found |
| 1280x720 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1280x720 | workspace | the command input is reachable | PASS | visible |
| 1280x720 | workspace | no control is clipped | PASS | nothing clipped |
| 1280x720 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 1280x720 | workspace | the page raised no script error | PASS | no error |
| 1280x720 | corner | no unintended horizontal overflow | PASS | scrollWidth 1280 against clientWidth 1280 |
| 1280x720 | corner | the emergency stop is rendered | PASS | found |
| 1280x720 | corner | the emergency stop is inside the viewport | PASS | inside |
| 1280x720 | corner | the command input is reachable | PASS | visible |
| 1280x720 | corner | no control is clipped | PASS | nothing clipped |
| 1280x720 | corner | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1280x720 | corner | the page raised no script error | PASS | no error |
| 1366x768 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1366 against clientWidth 1366 |
| 1366x768 | workspace | the emergency stop is rendered | PASS | found |
| 1366x768 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1366x768 | workspace | the command input is reachable | PASS | visible |
| 1366x768 | workspace | no control is clipped | PASS | nothing clipped |
| 1366x768 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 1366x768 | workspace | the page raised no script error | PASS | no error |
| 1366x768 | corner | no unintended horizontal overflow | PASS | scrollWidth 1366 against clientWidth 1366 |
| 1366x768 | corner | the emergency stop is rendered | PASS | found |
| 1366x768 | corner | the emergency stop is inside the viewport | PASS | inside |
| 1366x768 | corner | the command input is reachable | PASS | visible |
| 1366x768 | corner | no control is clipped | PASS | nothing clipped |
| 1366x768 | corner | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1366x768 | corner | the page raised no script error | PASS | no error |
| 1920x1080 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1920 against clientWidth 1920 |
| 1920x1080 | workspace | the emergency stop is rendered | PASS | found |
| 1920x1080 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1920x1080 | workspace | the command input is reachable | PASS | visible |
| 1920x1080 | workspace | no control is clipped | PASS | nothing clipped |
| 1920x1080 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 1920x1080 | workspace | the page raised no script error | PASS | no error |
| 1920x1080 | corner | no unintended horizontal overflow | PASS | scrollWidth 1920 against clientWidth 1920 |
| 1920x1080 | corner | the emergency stop is rendered | PASS | found |
| 1920x1080 | corner | the emergency stop is inside the viewport | PASS | inside |
| 1920x1080 | corner | the command input is reachable | PASS | visible |
| 1920x1080 | corner | no control is clipped | PASS | nothing clipped |
| 1920x1080 | corner | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1920x1080 | corner | the page raised no script error | PASS | no error |
| 2560x1440 | workspace | no unintended horizontal overflow | PASS | scrollWidth 2560 against clientWidth 2560 |
| 2560x1440 | workspace | the emergency stop is rendered | PASS | found |
| 2560x1440 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 2560x1440 | workspace | the command input is reachable | PASS | visible |
| 2560x1440 | workspace | no control is clipped | PASS | nothing clipped |
| 2560x1440 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 2560x1440 | workspace | the page raised no script error | PASS | no error |
| 2560x1440 | corner | no unintended horizontal overflow | PASS | scrollWidth 2560 against clientWidth 2560 |
| 2560x1440 | corner | the emergency stop is rendered | PASS | found |
| 2560x1440 | corner | the emergency stop is inside the viewport | PASS | inside |
| 2560x1440 | corner | the command input is reachable | PASS | visible |
| 2560x1440 | corner | no control is clipped | PASS | nothing clipped |
| 2560x1440 | corner | no element escapes its panel | PASS | nothing clipped out of its panel |
| 2560x1440 | corner | the page raised no script error | PASS | no error |
| 390x844 | workspace | no unintended horizontal overflow | PASS | scrollWidth 390 against clientWidth 390 |
| 390x844 | workspace | the emergency stop is rendered | PASS | found |
| 390x844 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 390x844 | workspace | the command input is reachable | PASS | visible |
| 390x844 | workspace | no control is clipped | PASS | nothing clipped |
| 390x844 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 390x844 | workspace | the page raised no script error | PASS | no error |
| 390x844 | corner | no unintended horizontal overflow | PASS | scrollWidth 390 against clientWidth 390 |
| 390x844 | corner | the emergency stop is rendered | PASS | found |
| 390x844 | corner | the emergency stop is inside the viewport | PASS | inside |
| 390x844 | corner | the command input is reachable | PASS | visible |
| 390x844 | corner | no control is clipped | PASS | nothing clipped |
| 390x844 | corner | no element escapes its panel | PASS | nothing clipped out of its panel |
| 390x844 | corner | the page raised no script error | PASS | no error |

## Rendered screens

![Every rendered screen](contact-sheet.svg)

| Screen | File |
| --- | --- |
| workspace at 1280x720 | `workspace-1280x720.png` |
| corner at 1280x720 | `corner-1280x720.png` |
| workspace at 1366x768 | `workspace-1366x768.png` |
| corner at 1366x768 | `corner-1366x768.png` |
| workspace at 1920x1080 | `workspace-1920x1080.png` |
| corner at 1920x1080 | `corner-1920x1080.png` |
| workspace at 2560x1440 | `workspace-2560x1440.png` |
| corner at 2560x1440 | `corner-2560x1440.png` |
| workspace at 390x844 | `workspace-390x844.png` |
| corner at 390x844 | `corner-390x844.png` |
## Remaining visual defects

- 1280x720 (workspace): no element escapes its panel - span.core-orbit
- 1366x768 (workspace): no element escapes its panel - span.core-orbit
- 1920x1080 (workspace): no element escapes its panel - span.core-orbit
- 2560x1440 (workspace): no element escapes its panel - span.core-orbit

## Accessibility notes

- Every control carries a text label; the destructive control says "Emergency stop", not only red.
- The compact assistant states that no audio is captured, because no microphone is configured.
- The command input keeps a visible focus ring and is reachable by keyboard.
- Status is never carried by colour alone: every state also carries a word.

## Windows scaling

NOT RUN. The viewports above are browser emulations. Windows display scaling at 100%,
125%, 150% and 200% needs the owner's own screen and is recorded as not run.
