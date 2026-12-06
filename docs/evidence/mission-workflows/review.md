# Mission and workflow HUD review

Date 2026-12-05. Base revision 68033ae07de8d03d2bb6f5cfdd6cf091cde59362 with the mission/workflow changes in this commit. Screenshots were captured from the real loopback backend using the deterministic mock planner, synthetic data and a single-use owner session.

## Behavior

- Create a mission with ordered checkpoints, read its recorded progress and keep completion disabled while checkpoints are pending.
- Propose a workflow, review its steps and additions/removals, approve the displayed revision, inspect history and publish revised steps for a new review.
- Reject proposals, enable/disable workflows and require a separate confirmation before deleting the workflow and its history.
- Refuse stale approvals, revisions, rejection and deletion. Refuse an approval when the revision changes between the read and update.
- Clear stale mutation controls after failed requests and disconnects. Refresh reads the current backend state.
- Measure the command bar height so pinned control actions stay above it.

## Validation

| Check | Result |
|---|---|
| Frontend typecheck and production build | PASS |
| HUD unit/component suite | 68 passed |
| Mission, workflow lifecycle and review-revision backend tests | 23 passed |
| Real server/browser end-to-end suite | 7 passed |
| Repository Ruff check and diff whitespace check | PASS |
| Full local backend suite | 2115 passed, 5 skipped, 7 failed |

The seven local failures are Linux namespace and Developer Studio tests. The namespace bootstrap was denied permission to remount its sandbox filesystem read-only on this executor. The executor refused sandbox execution. Required Windows/Linux hosted CI is recorded in PR #2 after this commit is pushed.

The end-to-end runner previously used select with a buffered text stream and could leave the bootstrap URL unread in Python's buffer. A reader thread and queue now drain server output and collect the URL with a deadline. Process cleanup waits for both the server and reader.

The first browser run found a control-row overlap with the command bar at 1280 by 720. After measuring the footer height, all seven browser tests passed. The browser was Chromium 158 running on Linux, launched through Playwright 1.65.2. The standard Playwright browser download returned HTTP 403, so a temporary Chromium binary from the npm package @sparticuz/chromium was used on this executor.

The screenshots show the panel at a 1280 by 720 browser viewport. The panel has intentional internal scrolling. They use synthetic missions and workflows and reflect the backend's stopped state left by the emergency-stop test.

![Mission panel](missions-panel.png)

![Workflow review panel](workflows-panel.png)

## Rendered asset hashes

| Asset | SHA-256 |
|---|---|
| index-Db7AJW5l.css | 2d4d441f2d260e7574d11231323d174b86d7b70dc652d6892b4b30c843047743 |
| index-YRlv5tZ9.js | 71fedd374e6ef186319d72509f703297eff74a549ef3ff15d0fab79274263468 |

Reproduce the browser test with a built HUD, Playwright and a Chromium executable by setting JARVIS_E2E=1 and optionally JARVIS_E2E_CHROMIUM. Set JARVIS_REVIEW_DIR to capture these panel images.

## Remaining acceptance

Actual Windows display scaling, real microphone/speaker behavior, installed Ollama models on the owner's PC and live provider sessions still require access to that PC and its configured services. Cloud spending remains zero. This change uses the existing local task and workflow APIs.
