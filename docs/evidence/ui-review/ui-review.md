# HUD UI review sheet

**Build commit:** `18f81eb72451f36429d5fad4b58012d45928e7a5`
**Rendered against:** http://127.0.0.1:47121/
**Source of the data:** the real JARVIS backend, started by this script

**Checks:** 120 passed, 0 failed, 120 total.

## Uncommitted changes at build time

The tree was not clean when this review was captured:

- ` M apps/hud/src/api.ts`
- ` M apps/hud/src/components/BottomBar.tsx`
- ` M apps/hud/src/styles.css`
- ` M apps/hud/src/types.ts`
- ` M docs/ACCEPTANCE_MATRIX.md`
- ` M docs/DEVELOPMENT_PROGRESS.md`
- ` M docs/VOICE_AGENT.md`
- ` M src/jarvis/__main__.py`
- ` M src/jarvis/api/schemas.py`
- ` M src/jarvis/api/server.py`
- ` M src/jarvis/app.py`
- ` M src/jarvis/voice/agent.py`
- `?? apps/hud/src/__tests__/VoicePanel.test.tsx`
- `?? apps/hud/src/components/VoicePanel.tsx`
- `?? src/jarvis/voice_console.py`
- `?? tests/integration/test_voice_turn_api.py`
- `?? tests/unit/test_voice_console.py`

## Measured results

| Viewport | Mode | Check | Result | Detail |
| --- | --- | --- | --- | --- |
| 1280x720 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1280 against clientWidth 1280 |
| 1280x720 | workspace | the emergency stop is rendered | PASS | found |
| 1280x720 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1280x720 | workspace | the command input is reachable | PASS | visible |
| 1280x720 | workspace | no control is clipped | PASS | nothing clipped |
| 1280x720 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1280x720 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 1280x720 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 1280x720 | workspace | the panels in a row are the same height | PASS | the row is even |
| 1280x720 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 1280x720 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1280x720 | workspace | the page raised no script error | PASS | no error |
| 1280x720 | compact | no unintended horizontal overflow | PASS | scrollWidth 1280 against clientWidth 1280 |
| 1280x720 | compact | the emergency stop is rendered | PASS | found |
| 1280x720 | compact | the emergency stop is inside the viewport | PASS | inside |
| 1280x720 | compact | the command input is reachable | PASS | visible |
| 1280x720 | compact | no control is clipped | PASS | nothing clipped |
| 1280x720 | compact | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1280x720 | compact | every queue entry is one line | PASS | every queue entry is one line |
| 1280x720 | compact | the newest task status is whole and visible | PASS | whole and visible |
| 1280x720 | compact | the panels in a row are the same height | PASS | the row is even |
| 1280x720 | compact | the task detail is inside the visible panel | PASS | the detail is visible |
| 1280x720 | compact | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1280x720 | compact | the page raised no script error | PASS | no error |
| 1366x768 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1366 against clientWidth 1366 |
| 1366x768 | workspace | the emergency stop is rendered | PASS | found |
| 1366x768 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1366x768 | workspace | the command input is reachable | PASS | visible |
| 1366x768 | workspace | no control is clipped | PASS | nothing clipped |
| 1366x768 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1366x768 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 1366x768 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 1366x768 | workspace | the panels in a row are the same height | PASS | the row is even |
| 1366x768 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 1366x768 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1366x768 | workspace | the page raised no script error | PASS | no error |
| 1366x768 | compact | no unintended horizontal overflow | PASS | scrollWidth 1366 against clientWidth 1366 |
| 1366x768 | compact | the emergency stop is rendered | PASS | found |
| 1366x768 | compact | the emergency stop is inside the viewport | PASS | inside |
| 1366x768 | compact | the command input is reachable | PASS | visible |
| 1366x768 | compact | no control is clipped | PASS | nothing clipped |
| 1366x768 | compact | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1366x768 | compact | every queue entry is one line | PASS | every queue entry is one line |
| 1366x768 | compact | the newest task status is whole and visible | PASS | whole and visible |
| 1366x768 | compact | the panels in a row are the same height | PASS | the row is even |
| 1366x768 | compact | the task detail is inside the visible panel | PASS | the detail is visible |
| 1366x768 | compact | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1366x768 | compact | the page raised no script error | PASS | no error |
| 1920x1080 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1920 against clientWidth 1920 |
| 1920x1080 | workspace | the emergency stop is rendered | PASS | found |
| 1920x1080 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1920x1080 | workspace | the command input is reachable | PASS | visible |
| 1920x1080 | workspace | no control is clipped | PASS | nothing clipped |
| 1920x1080 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1920x1080 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 1920x1080 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 1920x1080 | workspace | the panels in a row are the same height | PASS | the row is even |
| 1920x1080 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 1920x1080 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1920x1080 | workspace | the page raised no script error | PASS | no error |
| 1920x1080 | compact | no unintended horizontal overflow | PASS | scrollWidth 1920 against clientWidth 1920 |
| 1920x1080 | compact | the emergency stop is rendered | PASS | found |
| 1920x1080 | compact | the emergency stop is inside the viewport | PASS | inside |
| 1920x1080 | compact | the command input is reachable | PASS | visible |
| 1920x1080 | compact | no control is clipped | PASS | nothing clipped |
| 1920x1080 | compact | no element escapes its panel | PASS | nothing clipped out of its panel |
| 1920x1080 | compact | every queue entry is one line | PASS | every queue entry is one line |
| 1920x1080 | compact | the newest task status is whole and visible | PASS | whole and visible |
| 1920x1080 | compact | the panels in a row are the same height | PASS | the row is even |
| 1920x1080 | compact | the task detail is inside the visible panel | PASS | the detail is visible |
| 1920x1080 | compact | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 1920x1080 | compact | the page raised no script error | PASS | no error |
| 2560x1440 | workspace | no unintended horizontal overflow | PASS | scrollWidth 2560 against clientWidth 2560 |
| 2560x1440 | workspace | the emergency stop is rendered | PASS | found |
| 2560x1440 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 2560x1440 | workspace | the command input is reachable | PASS | visible |
| 2560x1440 | workspace | no control is clipped | PASS | nothing clipped |
| 2560x1440 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 2560x1440 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 2560x1440 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 2560x1440 | workspace | the panels in a row are the same height | PASS | the row is even |
| 2560x1440 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 2560x1440 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 2560x1440 | workspace | the page raised no script error | PASS | no error |
| 2560x1440 | compact | no unintended horizontal overflow | PASS | scrollWidth 2560 against clientWidth 2560 |
| 2560x1440 | compact | the emergency stop is rendered | PASS | found |
| 2560x1440 | compact | the emergency stop is inside the viewport | PASS | inside |
| 2560x1440 | compact | the command input is reachable | PASS | visible |
| 2560x1440 | compact | no control is clipped | PASS | nothing clipped |
| 2560x1440 | compact | no element escapes its panel | PASS | nothing clipped out of its panel |
| 2560x1440 | compact | every queue entry is one line | PASS | every queue entry is one line |
| 2560x1440 | compact | the newest task status is whole and visible | PASS | whole and visible |
| 2560x1440 | compact | the panels in a row are the same height | PASS | the row is even |
| 2560x1440 | compact | the task detail is inside the visible panel | PASS | the detail is visible |
| 2560x1440 | compact | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 2560x1440 | compact | the page raised no script error | PASS | no error |
| 390x844 | workspace | no unintended horizontal overflow | PASS | scrollWidth 390 against clientWidth 390 |
| 390x844 | workspace | the emergency stop is rendered | PASS | found |
| 390x844 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 390x844 | workspace | the command input is reachable | PASS | visible |
| 390x844 | workspace | no control is clipped | PASS | nothing clipped |
| 390x844 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 390x844 | workspace | every queue entry is one line | PASS | every queue entry is one line |
| 390x844 | workspace | the newest task status is whole and visible | PASS | whole and visible |
| 390x844 | workspace | the panels in a row are the same height | PASS | the row is even |
| 390x844 | workspace | the task detail is inside the visible panel | PASS | the detail is visible |
| 390x844 | workspace | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 390x844 | workspace | the page raised no script error | PASS | no error |
| 390x844 | compact | no unintended horizontal overflow | PASS | scrollWidth 390 against clientWidth 390 |
| 390x844 | compact | the emergency stop is rendered | PASS | found |
| 390x844 | compact | the emergency stop is inside the viewport | PASS | inside |
| 390x844 | compact | the command input is reachable | PASS | visible |
| 390x844 | compact | no control is clipped | PASS | nothing clipped |
| 390x844 | compact | no element escapes its panel | PASS | nothing clipped out of its panel |
| 390x844 | compact | every queue entry is one line | PASS | every queue entry is one line |
| 390x844 | compact | the newest task status is whole and visible | PASS | whole and visible |
| 390x844 | compact | the panels in a row are the same height | PASS | the row is even |
| 390x844 | compact | the task detail is inside the visible panel | PASS | the detail is visible |
| 390x844 | compact | the workspace comes first on a narrow viewport | PASS | the workspace is first |
| 390x844 | compact | the page raised no script error | PASS | no error |

## Rendered screens

![Every rendered screen](contact-sheet.svg)

| Screen | File |
| --- | --- |
| workspace at 1280x720 | `workspace-1280x720.png` |
| compact at 1280x720 | `compact-1280x720.png` |
| workspace at 1366x768 | `workspace-1366x768.png` |
| compact at 1366x768 | `compact-1366x768.png` |
| workspace at 1920x1080 | `workspace-1920x1080.png` |
| compact at 1920x1080 | `compact-1920x1080.png` |
| workspace at 2560x1440 | `workspace-2560x1440.png` |
| compact at 2560x1440 | `compact-2560x1440.png` |
| workspace at 390x844 | `workspace-390x844.png` |
| compact at 390x844 | `compact-390x844.png` |
## Accessibility notes

- Every control carries a text label; the destructive control says "Emergency stop", not only red.
- The compact assistant states that no audio is captured, because no microphone is configured.
- The command input keeps a visible focus ring and is reachable by keyboard.
- Status is never carried by colour alone: every state also carries a word.

## Windows scaling

NOT RUN. The viewports above are browser emulations. Windows display scaling at 100%,
125%, 150% and 200% needs the owner's own screen and is recorded as not run.
