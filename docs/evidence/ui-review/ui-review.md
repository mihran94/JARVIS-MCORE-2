# HUD UI review sheet

**Build commit:** `dd2426efa82cdfc390066f0e67975ff1c1db2a33`
**Rendered against:** http://127.0.0.1:36769/
**Source of the data:** a local fixture API, because this build machine has no package index and cannot install FastAPI. A fixture is not a live backend: the real backend states are proved by the backend test suite, not by this sheet.

**Checks:** 60 passed, 0 failed, 60 total.

## Measured results

| Viewport | Mode | Check | Result | Detail |
| --- | --- | --- | --- | --- |
| 1280x720 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1280 against clientWidth 1280 |
| 1280x720 | workspace | the emergency stop is rendered | PASS | found |
| 1280x720 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1280x720 | workspace | the command input is reachable | PASS | visible |
| 1280x720 | workspace | no control is clipped | PASS | nothing clipped |
| 1280x720 | workspace | the page raised no script error | PASS | no error |
| 1280x720 | compact | no unintended horizontal overflow | PASS | scrollWidth 1280 against clientWidth 1280 |
| 1280x720 | compact | the emergency stop is rendered | PASS | found |
| 1280x720 | compact | the emergency stop is inside the viewport | PASS | inside |
| 1280x720 | compact | the command input is reachable | PASS | visible |
| 1280x720 | compact | no control is clipped | PASS | nothing clipped |
| 1280x720 | compact | the page raised no script error | PASS | no error |
| 1366x768 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1366 against clientWidth 1366 |
| 1366x768 | workspace | the emergency stop is rendered | PASS | found |
| 1366x768 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1366x768 | workspace | the command input is reachable | PASS | visible |
| 1366x768 | workspace | no control is clipped | PASS | nothing clipped |
| 1366x768 | workspace | the page raised no script error | PASS | no error |
| 1366x768 | compact | no unintended horizontal overflow | PASS | scrollWidth 1366 against clientWidth 1366 |
| 1366x768 | compact | the emergency stop is rendered | PASS | found |
| 1366x768 | compact | the emergency stop is inside the viewport | PASS | inside |
| 1366x768 | compact | the command input is reachable | PASS | visible |
| 1366x768 | compact | no control is clipped | PASS | nothing clipped |
| 1366x768 | compact | the page raised no script error | PASS | no error |
| 1920x1080 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1920 against clientWidth 1920 |
| 1920x1080 | workspace | the emergency stop is rendered | PASS | found |
| 1920x1080 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1920x1080 | workspace | the command input is reachable | PASS | visible |
| 1920x1080 | workspace | no control is clipped | PASS | nothing clipped |
| 1920x1080 | workspace | the page raised no script error | PASS | no error |
| 1920x1080 | compact | no unintended horizontal overflow | PASS | scrollWidth 1920 against clientWidth 1920 |
| 1920x1080 | compact | the emergency stop is rendered | PASS | found |
| 1920x1080 | compact | the emergency stop is inside the viewport | PASS | inside |
| 1920x1080 | compact | the command input is reachable | PASS | visible |
| 1920x1080 | compact | no control is clipped | PASS | nothing clipped |
| 1920x1080 | compact | the page raised no script error | PASS | no error |
| 2560x1440 | workspace | no unintended horizontal overflow | PASS | scrollWidth 2560 against clientWidth 2560 |
| 2560x1440 | workspace | the emergency stop is rendered | PASS | found |
| 2560x1440 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 2560x1440 | workspace | the command input is reachable | PASS | visible |
| 2560x1440 | workspace | no control is clipped | PASS | nothing clipped |
| 2560x1440 | workspace | the page raised no script error | PASS | no error |
| 2560x1440 | compact | no unintended horizontal overflow | PASS | scrollWidth 2560 against clientWidth 2560 |
| 2560x1440 | compact | the emergency stop is rendered | PASS | found |
| 2560x1440 | compact | the emergency stop is inside the viewport | PASS | inside |
| 2560x1440 | compact | the command input is reachable | PASS | visible |
| 2560x1440 | compact | no control is clipped | PASS | nothing clipped |
| 2560x1440 | compact | the page raised no script error | PASS | no error |
| 390x844 | workspace | no unintended horizontal overflow | PASS | scrollWidth 390 against clientWidth 390 |
| 390x844 | workspace | the emergency stop is rendered | PASS | found |
| 390x844 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 390x844 | workspace | the command input is reachable | PASS | visible |
| 390x844 | workspace | no control is clipped | PASS | nothing clipped |
| 390x844 | workspace | the page raised no script error | PASS | no error |
| 390x844 | compact | no unintended horizontal overflow | PASS | scrollWidth 390 against clientWidth 390 |
| 390x844 | compact | the emergency stop is rendered | PASS | found |
| 390x844 | compact | the emergency stop is inside the viewport | PASS | inside |
| 390x844 | compact | the command input is reachable | PASS | visible |
| 390x844 | compact | no control is clipped | PASS | nothing clipped |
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
