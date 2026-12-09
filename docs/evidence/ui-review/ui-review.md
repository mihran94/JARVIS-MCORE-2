# HUD UI review sheet

**Build commit:** `d63b1b04368ada1ad3cd4393c3c1aca3553e1d52`
**Rendered against:** http://127.0.0.1:65167/
**Source of the data:** the real JARVIS backend, started by this script

**Checks:** 105 passed, 0 failed, 105 total.

## Uncommitted changes at build time

The tree was not clean when this review was captured:

- ` M apps/hud/src/components/SelfDevPanel.tsx`
- ` M docs/MARK58_PARITY_MATRIX.md`
- `?? apps/hud/src/__tests__/SelfDevPanel.test.tsx`

## Measured results

| Viewport | Mode | Check | Result | Detail |
| --- | --- | --- | --- | --- |
| 1280x720 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1280 against clientWidth 1280 |
| 1280x720 | workspace | the emergency stop is rendered | PASS | found |
| 1280x720 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1280x720 | workspace | the command input is reachable | PASS | visible |
| 1280x720 | workspace | a line runs from every numbered module to the centre | PASS | 4 line(s) from 4 numbered module(s) |
| 1280x720 | workspace | the pulse runs along the line | PASS | 4 pulse(s) on 4 line(s) |
| 1280x720 | workspace | no control is clipped | PASS | nothing clipped |
| 1280x720 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1280x720 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 1280x720 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 1280x720 | workspace | the panels in a row are the same height | PASS | the row is even |
| 1280x720 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 1280x720 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1280x720 | workspace | the page raised no script error | PASS | no error |
| 1280x720 | workspace | every dock drawer opens | PASS | 6 of 6 opened: dock-setup, dock-controls, dock-look, dock-plugins, dock-memory, dock-screen |
| 1280x720 | workspace | every dock drawer opens upward over its button | PASS | each drawer stands above its own button |
| 1280x720 | workspace | every dock drawer stays inside the viewport | PASS | all drawers are on screen |
| 1280x720 | workspace | no dock drawer covers the command input | PASS | the command input stays clear |
| 1280x720 | workspace | one dock drawer is open at a time | PASS | one drawer at a time |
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
| 1366x768 | workspace | a line runs from every numbered module to the centre | PASS | 4 line(s) from 4 numbered module(s) |
| 1366x768 | workspace | the pulse runs along the line | PASS | 4 pulse(s) on 4 line(s) |
| 1366x768 | workspace | no control is clipped | PASS | nothing clipped |
| 1366x768 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1366x768 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 1366x768 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 1366x768 | workspace | the panels in a row are the same height | PASS | the row is even |
| 1366x768 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 1366x768 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1366x768 | workspace | the page raised no script error | PASS | no error |
| 1366x768 | workspace | every dock drawer opens | PASS | 6 of 6 opened: dock-setup, dock-controls, dock-look, dock-plugins, dock-memory, dock-screen |
| 1366x768 | workspace | every dock drawer opens upward over its button | PASS | each drawer stands above its own button |
| 1366x768 | workspace | every dock drawer stays inside the viewport | PASS | all drawers are on screen |
| 1366x768 | workspace | no dock drawer covers the command input | PASS | the command input stays clear |
| 1366x768 | workspace | one dock drawer is open at a time | PASS | one drawer at a time |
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
| 1920x1080 | workspace | a line runs from every numbered module to the centre | PASS | 4 line(s) from 4 numbered module(s) |
| 1920x1080 | workspace | the pulse runs along the line | PASS | 4 pulse(s) on 4 line(s) |
| 1920x1080 | workspace | no control is clipped | PASS | nothing clipped |
| 1920x1080 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1920x1080 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 1920x1080 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 1920x1080 | workspace | the panels in a row are the same height | PASS | the row is even |
| 1920x1080 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 1920x1080 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1920x1080 | workspace | the page raised no script error | PASS | no error |
| 1920x1080 | workspace | every dock drawer opens | PASS | 6 of 6 opened: dock-setup, dock-controls, dock-look, dock-plugins, dock-memory, dock-screen |
| 1920x1080 | workspace | every dock drawer opens upward over its button | PASS | each drawer stands above its own button |
| 1920x1080 | workspace | every dock drawer stays inside the viewport | PASS | all drawers are on screen |
| 1920x1080 | workspace | no dock drawer covers the command input | PASS | the command input stays clear |
| 1920x1080 | workspace | one dock drawer is open at a time | PASS | one drawer at a time |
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
| 2560x1440 | workspace | a line runs from every numbered module to the centre | PASS | 4 line(s) from 4 numbered module(s) |
| 2560x1440 | workspace | the pulse runs along the line | PASS | 4 pulse(s) on 4 line(s) |
| 2560x1440 | workspace | no control is clipped | PASS | nothing clipped |
| 2560x1440 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 2560x1440 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 2560x1440 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 2560x1440 | workspace | the panels in a row are the same height | PASS | the row is even |
| 2560x1440 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 2560x1440 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 2560x1440 | workspace | the page raised no script error | PASS | no error |
| 2560x1440 | workspace | every dock drawer opens | PASS | 6 of 6 opened: dock-setup, dock-controls, dock-look, dock-plugins, dock-memory, dock-screen |
| 2560x1440 | workspace | every dock drawer opens upward over its button | PASS | each drawer stands above its own button |
| 2560x1440 | workspace | every dock drawer stays inside the viewport | PASS | all drawers are on screen |
| 2560x1440 | workspace | no dock drawer covers the command input | PASS | the command input stays clear |
| 2560x1440 | workspace | one dock drawer is open at a time | PASS | one drawer at a time |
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
| 390x844 | workspace | a line runs from every numbered module to the centre | PASS | 4 line(s) from 4 numbered module(s) |
| 390x844 | workspace | the pulse runs along the line | PASS | 4 pulse(s) on 4 line(s) |
| 390x844 | workspace | no control is clipped | PASS | nothing clipped |
| 390x844 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 390x844 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 390x844 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 390x844 | workspace | the panels in a row are the same height | PASS | the row is even |
| 390x844 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 390x844 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 390x844 | workspace | the page raised no script error | PASS | no error |
| 390x844 | workspace | every dock drawer opens | PASS | 6 of 6 opened: dock-setup, dock-controls, dock-look, dock-plugins, dock-memory, dock-screen |
| 390x844 | workspace | every dock drawer opens upward over its button | PASS | each drawer stands above its own button |
| 390x844 | workspace | every dock drawer stays inside the viewport | PASS | all drawers are on screen |
| 390x844 | workspace | no dock drawer covers the command input | PASS | the command input stays clear |
| 390x844 | workspace | one dock drawer is open at a time | PASS | one drawer at a time |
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
## Accessibility notes

- Every control carries a text label; the destructive control says "Emergency stop", not only red.
- The compact assistant states that no audio is captured, because no microphone is configured.
- The command input keeps a visible focus ring and is reachable by keyboard.
- Status is never carried by colour alone: every state also carries a word.

## Windows scaling

NOT RUN. The viewports above are browser emulations. Windows display scaling at 100%,
125%, 150% and 200% needs the owner's own screen and is recorded as not run.
