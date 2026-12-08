# HUD UI review sheet

**Build commit:** `259d74c4539cc53590abdf0306acddd980081324`
**Rendered against:** http://127.0.0.1:54475/
**Source of the data:** the real JARVIS backend, started by this script

**Checks:** 31 passed, 9 failed, 40 total.

## Uncommitted changes at build time

The tree was not clean when this review was captured:

- ` M apps/hud/src/App.tsx`
- ` M apps/hud/src/components/SettingsDialog.tsx`
- ` M apps/hud/src/styles.css`
- ` M scripts/hud_ui_review.py`
- ` M tests/security/test_hud_design_tokens.py`
- `?? apps/hud/src/__tests__/look.test.ts`
- `?? apps/hud/src/components/LookSettings.tsx`
- `?? apps/hud/src/design/look.ts`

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
| 1280x720 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |
| 1366x768 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1366 against clientWidth 1366 |
| 1366x768 | workspace | the emergency stop is rendered | PASS | found |
| 1366x768 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1366x768 | workspace | the command input is reachable | PASS | visible |
| 1366x768 | workspace | no control is clipped | PASS | nothing clipped |
| 1366x768 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 1366x768 | workspace | the page raised no script error | PASS | no error |
| 1366x768 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |
| 1920x1080 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1920 against clientWidth 1920 |
| 1920x1080 | workspace | the emergency stop is rendered | PASS | found |
| 1920x1080 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1920x1080 | workspace | the command input is reachable | PASS | visible |
| 1920x1080 | workspace | no control is clipped | PASS | nothing clipped |
| 1920x1080 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 1920x1080 | workspace | the page raised no script error | PASS | no error |
| 1920x1080 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |
| 2560x1440 | workspace | no unintended horizontal overflow | PASS | scrollWidth 2560 against clientWidth 2560 |
| 2560x1440 | workspace | the emergency stop is rendered | PASS | found |
| 2560x1440 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 2560x1440 | workspace | the command input is reachable | PASS | visible |
| 2560x1440 | workspace | no control is clipped | PASS | nothing clipped |
| 2560x1440 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 2560x1440 | workspace | the page raised no script error | PASS | no error |
| 2560x1440 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |
| 390x844 | workspace | no unintended horizontal overflow | PASS | scrollWidth 390 against clientWidth 390 |
| 390x844 | workspace | the emergency stop is rendered | PASS | found |
| 390x844 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 390x844 | workspace | the command input is reachable | PASS | visible |
| 390x844 | workspace | no control is clipped | PASS | nothing clipped |
| 390x844 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 390x844 | workspace | the page raised no script error | PASS | no error |
| 390x844 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |

## Rendered screens

![Every rendered screen](contact-sheet.svg)

| Screen | File |
| --- | --- |
| workspace at 1280x720 | `workspace-1280x720.png` |
| workspace at 1366x768 | `workspace-1366x768.png` |
| workspace at 1920x1080 | `workspace-1920x1080.png` |
| workspace at 2560x1440 | `workspace-2560x1440.png` |
| workspace at 390x844 | `workspace-390x844.png` |
## Remaining visual defects

- 1280x720 (workspace): no element escapes its panel - span.core-orbit
- 1280x720 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven
- 1366x768 (workspace): no element escapes its panel - span.core-orbit
- 1366x768 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven
- 1920x1080 (workspace): no element escapes its panel - span.core-orbit
- 1920x1080 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven
- 2560x1440 (workspace): no element escapes its panel - span.core-orbit
- 2560x1440 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven
- 390x844 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven

## Accessibility notes

- Every control carries a text label; the destructive control says "Emergency stop", not only red.
- The compact assistant states that no audio is captured, because no microphone is configured.
- The command input keeps a visible focus ring and is reachable by keyboard.
- Status is never carried by colour alone: every state also carries a word.

## Windows scaling

NOT RUN. The viewports above are browser emulations. Windows display scaling at 100%,
125%, 150% and 200% needs the owner's own screen and is recorded as not run.
