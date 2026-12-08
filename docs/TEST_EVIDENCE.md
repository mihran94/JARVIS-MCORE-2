# Test evidence | Phase 1

## Session 2026-12-07: the owner-mediated Dot handoff

**Repository:** `mihran94/JARVIS-MCORE-2`, branch `codex/mark-lvii-native-integration`, work
uncommitted in the working tree.
**Host:** the owner's Windows PC (Windows 10 19045 x64, Python 3.12, `Romance Standard
Time`).

### What was measured

| Check | Result | Evidence |
|---|---|---|
| The link rules | **PASS** | 20 tests in `tests/unit/test_dot_destination.py`: only `https`, only `chatgpt.com` or `chat.openai.com`, only the standard port, no credentials, no query, no fragment, exactly one `/c/<id>` conversation, and a refusal code for every rejection. A rejected link is never rewritten |
| The flow makes no connection to the chat service | **PASS** | `tests/security/test_dot_collaboration.py` installs a socket guard and proves that the whole flow opens no non-loopback connection. The package contains no HTTP client for the chat service at all |
| The draft is sanitised and names what it left out | **PASS** | A credential shape, an absolute Windows path and an absolute POSIX path are removed, the removals are listed in `redactions`, and the excluded fields are named: mission goal, checkpoint titles, details, notes, output, prompts and file paths |
| The draft is never sent | **PASS** | `sent`, `dispatched` and `approval_granted` are false, and `fetched`, `parsed` and `page_read` are false |
| A pasted credential is refused and never echoed | **PASS** | The reply does not appear in the response at all, so the credential cannot be copied on into a worktree, a log or a report |
| An injection or an out-of-scope patch is rejected | **PASS** | The review reports the reasons and applies nothing |
| The exact diff is shown, including the new files | **PASS** | The reviewed change adds `docs/added.md` and the diff shows it. `git diff` alone would have hidden it, which is why `devstudio/gitcmd.untracked_files` now uses `git status --porcelain -uall` |
| The proposed tests are proposed, never run | **PASS** | `auto_run` is false on the review and on every proposed test |
| The approval is bound to the exact diff | **PASS** | A different hash is refused with `dot_run_hash_mismatch`; a run without an owner approval is refused with `dot_run_not_approved` |
| A timeout is not retried and not replayed | **PASS** | `retried` and `replayed` are false in the outcome, and the open step records `attempts: 1` |
| Emergency stop cancels | **PASS** | Every step refuses with `emergency_stop_active` while the stop is active |
| The sandbox refuses an unverified run | **PASS** | The run returns `executed: false`, `isolation_ok: false`, `exit_code: 1` and *"execution refused: verified OS-level filesystem, process and network isolation is unavailable"*. The refusal is reported as a refusal |
| The fallback plan follows the owner's own configuration | **PASS** | 12 tests in `tests/unit/test_dot_fallback_status.py`: an enabled provider with a stored credential is configured, a provider the owner did not enable is not, a zero spending cap blocks the local readiness, an unseen quota stays `unknown`, a credential is only ever seen as *present*, and an unknown provider is not configured |
| A paid provider needs its own permission | **PASS** | `fallback_paid_permission_required` without the permission, and the approval succeeds with it. **This was a defect in this delivery and was fixed**: the permission was applied inside the plan instead of at approval time, so a paid alternative could never be approved |
| The fallback plan can approve a configured alternative | **PASS** | `fallback_not_usable` for an unconfigured provider, and a recorded approval with `applied: false` and `requires_restart: true` for a configured one. **This was a defect in this delivery and was fixed**: the plan did not read the owner's configuration at all, so every alternative was unusable |
| A reported limit stops the run | **PASS** | `stopped: true`, `limit_reported: true` and `quota_unknown: true`. Nothing is retried elsewhere |
| The API routes behave like the service | **PASS** | 12 tests in `tests/integration/test_dot_api.py`: 401 without a session, 403 without the CSRF header, 422 for an unknown field, a draft that was never sent, one link handed over and never read, a credential refused without being echoed, and a plan that keeps an unknown quota unknown |
| The CLI drives the whole flow | **PASS** | `tests/integration/test_dot_handoff.py`: preview, open, reply, run, fallback and approve, each through `python -m jarvis` |
| The repository lint | **PASS** | `python -m ruff check src tests scripts` - exit 0 |
| The repository secret scan | **PASS** | `python scripts/secret_scan.py` - clean. **This was a defect in this delivery and was fixed**: the synthetic key in the Dot security test was 32 characters long and tripped the repository's own high-signal `sk-` pattern. The fixture now uses 24 characters, which the self-development scanner still detects and the repository scanner does not |
| The live chat, a real reply and a real provider switch | **NOT RUN** | The flow was exercised with fixtures and a stub browser opener. No chat was opened, no reply was received, no vendor was contacted |
| A reviewed change actually running in the sandbox | **NOT RUN** | The default isolation backend is the unverified one, so the run is refused. This is the pre-existing gate, not a defect of this work: `docs/KNOWN_ISSUES.md`, issue 27 |
| A supported private authenticated integration | **NOT RUN, and none exists** | The documented Conversations API manages only conversations the API created, and the consumer internal endpoint would be scraping. See `docs/DOT_PRIVATE_INTEGRATION.md` |

### The demonstration

```bat
python scripts/dot_demo.py        -> exit 0
```

The demo builds a throwaway repository in a temporary directory, uses a stub opener
instead of a browser, and shows the five steps of the flow:

1. the sanitised draft, with `sent: false`, `dispatched: false` and the excluded fields;
2. the one link handed to the owner's browser - `attempts: 1`, `page_read: false`,
   `sent: false` - with the stub recording exactly one URL;
3. the pasted reply reviewed as untrusted advice: the exact diff of `docs/added.md`, the
   changed files, a **proposed** test with `auto_run: false`, the branch, the base commit
   and the rollback plan;
4. the owner-approved run, **refused** by the sandbox with `executed: false` and
   `isolation_ok: false`;
5. the fallback plan, with the exact destination and the exact sanitised request for
   every alternative, `limit_reported: true`, `stopped: true` and `quota_unknown: true`.

It opens no browser, contacts no provider, spends nothing and listens on nothing.

### The commands

```bat
python -m ruff check src tests scripts
python -m pytest -q tests/unit/test_dot_destination.py tests/unit/test_dot_fallback_status.py \
    tests/security/test_dot_collaboration.py tests/integration/test_dot_api.py \
    tests/integration/test_dot_handoff.py
python scripts/dot_demo.py
```

### The environment on this host

The backend suite must be run with the project's own virtual environment,
`jarvis-mcore-2\.venv\Scripts\python.exe`. It carries the pinned `test` extra, including
`tzdata==2026.6`, which Windows has no system copy of. The system interpreter does not
have it, and running the suite there produces fourteen timezone failures that are an
artefact of the wrong interpreter rather than a defect in the code. The repository's own
launcher (`run_jarvis.cmd`) already prefers `.venv\Scripts\python.exe` when it is
present, and the README names the pinned `test` dependencies.

The two file-symlink tests were made independent of that host setup upstream in
`e96cc7a`: they now skip explicitly on Windows privilege 1314 and on unsupported
filesystems, while the metadata-driven refusal-before-IO regressions still run.

* **`python -m pytest -q` with the project `.venv`: 2570 passed, 36 skipped, 0 failed**
  in 386.41s on the merged tree at `1a3893e`.
* The Dot subset with the same interpreter: **94 passed** in 60.85s.

---

## Session 2026-12-05: the Windows sandbox diagnosis and the HUD design system

**Repository:** `mihran94/JARVIS-MCORE-2`, branch `dev/windows-job-limit-abi`, PR #2.
**Host:** Linux build box (Debian 12, Python 3.11 - the project pins 3.12, so the CI matrix
is the authority for the backend suite) and the hosted GitHub Windows runners.

### What was measured

| Check | Result | Evidence |
|---|---|---|
| Windows sandbox probe diagnosis | **MEASURED** | The probe child exits with `3221225781` = `0xC0000135` `STATUS_DLL_NOT_FOUND`: the AppContainer identity cannot load the Python installation, so it dies before it can report anything. Run `47483859471`, job `145560832413` |
| Why the container cannot read the interpreter | **MEASURED** | The launcher now measures the host and publishes it: the interpreter file has 4 access-control entries, its directory 5 and the worktree 3, and **none of them grants anything to ALL APPLICATION PACKAGES or to the container identity**, although each grants read and execute to somebody. A child **can** be created with the worktree as its working directory, so the failure is about reading the interpreter's libraries, not about reaching the directory. Run `47501196483`, job `145615379237` |
| The sandbox that needs no host access-control change | **IMPLEMENTED** | The sandbox is built inside the container's own package folder: the interpreter and the worktree are copied in, the child runs there, and the results are copied back. The probe now **verifies** on the hosted Windows runner. Run `47501983124`, job `145617845866` |
| The sandboxed command and the NUL device | **MEASURED** | The allowlisted command started inside the sandbox and ran pytest from the copied runtime, then failed because pytest's output capture cannot open `nul`: the sandbox does not expose that device. The command now runs with `-s`, which turns capture off and changes nothing else |
| Probe exit status, stdout and stderr in the report | **PASS** | `tests/security/test_isolation_windows.py`: the report carries the child exit code, its output and its standard error |
| Job membership measured while the child is alive | **PASS** | The membership used to be asked after the child exited, where the answer is always no, so process isolation could never be demonstrated |
| Resource-limit checks are no longer false positives | **PASS** | A child that died while starting no longer counts as stopped by the CPU limit or killed on close |
| The launcher changes no host access-control list | **PASS** | `test_the_launcher_does_not_change_the_host_access_control_lists`; proven on a disposable runner by `tests/security/test_windows_launcher_timeout.py` |
| HUD design tokens | **PASS** | `apps/hud/src/design/tokens.ts`; 15 colour pairs measured against their WCAG target, the stylesheet compared against the inventory by `tests/security/test_hud_design_tokens.py` |
| HUD unit and component tests | **PASS** | 132 tests: `npm run test`. The eight new ones cover an expired approval request being refused, a denial still working, no invented telemetry while disconnected, recovery when the backend returns, and long multilingual content in a 30-task queue. The ones this slice adds cover the view-mode toggle, the shared overlay frame and the view mode's own storage contract |
| HUD typecheck and build | **PASS** | `npm run typecheck`, `npm run build` |
| HUD UI review sheet | **PARTIAL** | 70 checks over 5 viewports in 2 modes against the **real backend**: **66 passed, 4 failed**. The corner view is now driven through the toggle and passes all 35 of its checks; the 4 failures are the same `span.core-orbit` overhang in the workspace view, unchanged by this slice: `docs/evidence/ui-review/ui-review.md` |
| The shared overlay frame | **PASS** | 24 gates in `tests/security/test_hud_overlay_frame.py` and `test_hud_design_tokens.py`: one frame class worn by every pop-up, the three parts switched individually, the frame painted above the content and transparent to clicks, and a palette the owner chooses reaching the frame |
| The view-mode toggle | **PASS** | HUD vitest: the assistant moves between the workspace and the corner as two alternative views, the choice is kept on this PC, a value left behind by the retired build cannot move it, and the emergency stop stays reachable in both views |
| Guided local credential entry | **PASS** | `jarvis credential set <provider>` reads with echo disabled, refuses an empty value and an unknown provider, writes an owner-private file with mode 0600 and never prints the value; `status` reports booleans and creates nothing. 8 store tests and 3 CLI tests |
| The reply-language policy | **PASS** | 19 tests: Tamil, Tanglish and mixed Tamil-English are answered in Tamil; English and French are answered in their own language; a mid-conversation switch is followed; a short utterance, a name and a technical term follow the conversation; an uncertain read of a consequential action asks for confirmation |
| The voice language measurement | **MEASURED** | 120 utterances (10 intents x 3 paraphrases x 4 languages): reply-language accuracy **99.2 %**, voice-to-task intent accuracy **99.2 %**. The corpus is typed, not spoken: `docs/evidence/voice-language-report.md` lists what is **NOT RUN** (real speech, mixing on audio, mid-conversation change on audio, barge-in, live latency) |
| The deterministic planner in the four acceptance languages | **PASS** | The system statistics, the system report and the file creation are now recognised in Tamil, Tanglish, English and French, with the Tamil verb-final and Tanglish word orders handled |
| The provider settings | **PASS** | 9 backend tests: the view is masked, a stored credential is never answered back and never reaches the audit log, the file is mode 0600, the switch and the cap are remembered, an unknown provider and an empty change are refused, and the remote providers are marked billable |
| The HUD provider panel | **PASS** | 5 HUD tests: the masked status is shown, the credential field is a password field with autocomplete off, the credential goes to the loopback API and the field is cleared, a negative cap is refused, and the primary provider is first |
| What a live request costs | **VERIFIED FROM THE VENDORS' PAGES** | Google: Live audio $3.00 per 1M input tokens (about $0.005 per minute) and $12.00 per 1M output tokens (about $0.018 per minute) on the paid tier, with a free tier whose Live rate limits are not published and whose content is used to improve Google's products. OpenAI: realtime audio $32.00 and $64.00 per 1M tokens, $0.05 per minute for gpt-live, and the free tier is listed as not supported. MiniMax: $60 to $100 per 1M characters and $0.38 per hour of recognition, with no free quota. **A request can incur charges, so the live path stays blocked at a zero cap** |
| A layout defect the real backend exposed | **FIXED** | The resources list was `position: fixed` because the corner panel's CSS class collided with `metrics compact`, so it escaped its panel and floated over the panel below. The class is namespaced now and the review measures element escapes |
| HUD interaction review against the real backend | **PASS** | 23 checks, 0 failures: approval offered for an R1 action, the exact approval accepted and bound to its action hash, the approved action executed and verified, a denial producing no effect, the emergency stop in both modes refusing new work, resume, cancel, a backend restart with the durable state and the audit chain intact, and Tamil/Tanglish/English/French content rendered in the queue and in the corner view: `docs/evidence/ui-review/interaction-review.md` |
| Windows scaling at 100/125/150/200 % | **NOT RUN** | Needs the owner's own screen; browser emulation is labelled as such in the review sheet |
| A verified Windows isolation | **NOT RUN** | Blocked: the container cannot reach the interpreter, and the launcher must not change the host's access-control lists |

### The CI runs for this work

| Run | Result |
|---|---|
| [PR run 47484931442](https://github.com/mihran94/JARVIS-MCORE-2/actions/runs/47484931442) | HUD, Ubuntu 3.12, Ubuntu 3.13 and the secret scan **green**. Windows 3.12 and 3.13: **1 failed, 1996 passed, 24 skipped** each - the single failure is `test_the_windows_backend_runs_an_allowlisted_command_inside_the_sandbox`, which asserts a *verified* Windows isolation and cannot pass while the container cannot reach the interpreter |
| [PR run 47484817721](https://github.com/mihran94/JARVIS-MCORE-2/actions/runs/47484817721) | The same tree before the lint fix; the backend jobs failed on `ruff`, not on a test |
| [Push run 47483859471](https://github.com/mihran94/JARVIS-MCORE-2/actions/runs/47483859471) | The measurement run: it carries the probe child exit code `3221225781` and the evidence that produced the diagnosis |

Windows counts before this work, at `dd2426e`: 1984 passed, 1 failed, 24 skipped. The
twelve extra passes are the new probe-diagnostic and design-token tests.

### Commands

```
cd apps/hud && npm run typecheck            -> no errors
cd apps/hud && npm run test                 -> 48 passed
cd apps/hud && npm run build                -> built
python scripts/hud_ui_review.py --out docs/evidence/ui-review --chromium /usr/local/bin/chromium
                                               -> 60 passed, 0 failed, 60 checks
```

### The UI review was rendered against the real backend

Both review scripts start the **real** JARVIS server themselves, open the built HUD in a
real browser, and redeem the one-time owner URL, so the screens and the measurements come
from the real API and the real session. `--fixture` still serves a fixture API for a layout
check without a backend, and `--server-url` points either script at a JARVIS the owner
already runs. The sheet records the exact revision the HUD was built from and every
uncommitted change that was in the tree when it was captured.

The screenshots are committed as a self-contained SVG with the images embedded, because the
GitHub connector carries text only: a binary upload is UTF-8 encoded on the way in and
comes back changed. `scripts/hud_ui_review.py` regenerates the individual PNG files.

**Date:** 2026-12-04
**Host:** Windows 10 Pro 22H2 (build 19045), x64
**Python:** 3.12.4
**Profile:** lite
**Provider:** mock (no AI inference)
**Repository:** `mihran94/JARVIS-MCORE-2` (public). `main` is the published baseline frozen at
`72af824`; `dev/master-development` carries the CTRL-01 and DEV-SELF-01 work and is ahead of
it. No merge to `main` was performed.

## Commands and exit codes

```
python -m ruff check src tests scripts   -> All checks passed!   exit 0
python -m pytest -q                      -> 344 passed           exit 0
python scripts/doctor.py <probe>         -> ok=true              exit 0
cd apps/hud && npm run typecheck         -> no errors            exit 0
cd apps/hud && npm run test              -> 25 passed            exit 0
cd apps/hud && npm run build             -> built in ~1.1 s      exit 0
```

## Suite breakdown

| Suite | Tests |
|---|---|
| `tests/unit` | 117 |
| `tests/integration` | 71 |
| `tests/security` | 156 |
| **Backend total** | **344 passed, 0 failed, 0 skipped** |
| `apps/hud` vitest | **25 passed, 0 failed** |

Counts measured with `python -m pytest --collect-only -q <dir>`.

## Starter baseline

| Run | Commit | Result |
|---|---|---|
| Starter as shipped | — | 1 passed, 1 skipped, 2 failed, 11 errors |
| After the `checked_directory` fix | — | 14 passed, 1 skipped |
| Phase 1 suite | `72af824` | 263 passed |
| Phase 1 plus CTRL-01 and DEV-SELF-01 | `af508f0` | 337 collected: **336 passed, 1 skipped** with no built HUD, **337 passed, 0 skipped** with it |
| Plus the identity, capability-honesty and HUD fixes | `97a4503` → `a9a4184` | **344 passed** |

The last row adds 7 regression tests over `af508f0`, covering the canonical application-id
agreement, the blocklist stem comparison, the credential-application rule and the HUD
chip filter. 344 − 337 = 7.

The single starter skip was `test_symlink_directory`: directory symlink creation needs
Administrator rights or Developer Mode, neither enabled here. Phase 1 replaces it with a
directory junction (`mklink /J`), which needs no elevated privilege and sets the same
`FILE_ATTRIBUTE_REPARSE_POINT` bit. The control is exercised, not skipped.

## Warnings

Two third-party warnings remain, neither from this code:

- `StarletteDeprecationWarning` — starlette's `TestClient` prefers `httpx2`.
- `FutureWarning` from the deprecated `pynvml` shim — suppressed inside the GPU probe and
  around the availability check, so it does not appear at startup.

npm reported one deprecation during install (`whatwg-encoding`, a transitive jsdom
dependency) and noted that esbuild's postinstall needed explicit approval. Both were
handled; neither affects the build.

## Live run on this PC

Driven through the real React HUD against the real `run_jarvis.cmd serve` process, not a
test client.

| Check | Observed |
|---|---|
| Bootstrap | HTTP 303 → 200, session cookie set |
| Connection pill | `Backend: online (live)` — WebSocket handshake works in a real browser |
| Provider pill | `Provider: mock (no AI inference)` |
| CPU | 49.1 % of 8 logical |
| RAM | 50.2 % of 31.9 GiB |
| Disk | 255.4 GiB free of 475.1 GiB |
| GPU | Quadro M1000M (2.0 GiB) |
| Profile | `lite` — `below Hybrid: physical cores 4 < 8; RAM 31.9 GiB < 32 GiB` |
| Blueprint §12 task | `Jarvis, check my PC and create a system report…` → SUCCEEDED, evidence `file pass: 981 bytes read back and byte-identical (sha256 5b55c64a…)` |
| React HUD task | `create a file named react-check with content "built with vite"` → approved by exact hash → SUCCEEDED; `react-check.txt` is 15 bytes containing exactly `built with vite` |
| Independent CLI read | 2 tasks SUCCEEDED, 3 actions, 2 approvals, 3 evidence, 27 audit events |
| Audit | `intact (27 checked)` |
| Console | 0 warnings, 0 errors |

### Real-server auth checks

```
GET  /health                     -> 200
GET  /api/status                 -> 401
GET  /api/system                 -> 401
POST /api/tasks                  -> 401
GET  /api/openapi.json           -> 401
GET  /                           -> 200
GET  /assets/index-*.js          -> 200
GET  /health  Host: evil.example -> 403 host_not_allowed
GET  /health  Origin: evil       -> 403 origin_not_allowed
```

### Layout measurement

Measured at **1280×720 CSS px** (1600×900 device px) in the app's panel browser. A
1920×1080 viewport was not available and is not claimed.

**Current build (post-CTRL-01, with the Computer Control and Self-Development panels
added).** The page now has real content below the fold, so it scrolls vertically; the
three original panels are shorter and no longer scroll internally.

| Element | scrollHeight | clientHeight | overflow-y | Result |
|---|---|---|---|---|
| `.panel.left` | 395 | 395 | auto | fits, no internal scroll |
| `.panel.center` | 395 | 395 | auto | fits, no internal scroll |
| `.panel.right` | 395 | 395 | auto | fits, no internal scroll |
| `.grid` | 418 | 418 | hidden | not clipping |
| `.grid-extra` | 431 | 431 | visible | not clipping |
| computer control panel | 569 | 418 | auto | scrolls internally |
| document | 937 | 720 | — | **page scrolls vertically** |
| document (horizontal) | scrollWidth 1265 | clientWidth 1265 | — | no horizontal overflow |

Panels clipped by a hidden overflow: **0**. No horizontal overflow
(scrollWidth 1265 = clientWidth 1265).

### Scroll behaviour of the two sticky elements

Measured by scrolling the live page through its whole range and re-reading
`getBoundingClientRect()` at each step. The two elements behave differently, and the
difference matters:

| Element | Position rule | Measured |
|---|---|---|
| `.bottombar` (command bar, height 50) | sticky against the **page** | pinned to the viewport bottom at **every** scroll position: 670 → 720 at scrollY 0, 40, 80, 120, 160, 200 and 217 |
| `.panel-actions` (Computer control action row, height 32) | sticky against the **panel's** scroll area | in normal flow: its rect is exactly `730 − scrollY` → `762 − scrollY` at every measured scroll position |

`.panel-actions` is a child of `section.panel.block`, which is `overflow-y: auto` with
`max-height: 420px`. A sticky element resolves against its nearest scrollport, so the row
resolves against the *panel*, not the page, and because there is always slack beneath it
inside the panel (569 content px in a 418 px scrollport) the sticky rule never engages.
The row therefore scrolls with the page and is **not** viewport-pinned.

Measured consequences at 1280×720:

| Page scrollY | `.panel-actions` rect | Fully inside the viewport? | Overlaps the command bar band (670 → 720)? |
|---|---|---|---|
| 0 | 730 → 762 | no (below the fold) | no, it is below the bar |
| 40 | 690 → 722 | no (bottom edge 2 px below the fold) | **yes** |
| 80 | 650 → 682 | yes | yes, by 12 px |
| 120 | 610 → 642 | yes | no |
| 160 | 570 → 602 | yes | no |
| 200 | 530 → 562 | yes | no |
| 217 (max) | 513 → 546 | yes | no |

So the action row is fully visible from about scrollY 42 onward and clear of the command
bar from about scrollY 92 onward. Between scrollY 10 and 92 it passes behind the command
bar, which is the normal behaviour of a sticky footer over scrolling content.

**What the earlier fix actually achieved.** The sticky command bar overlapped the action
row and clipped it. The fix removed the *permanent* clipping: the panel reserves room for
the page footer, so scrolling the row out from under the bar reveals it, and at maximum
scroll the row sits at 513 → 546 while the bar occupies 670 → 720. It did not make the row
viewport-pinned, and the documentation previously implied that it had. It is not.

The action row starts below the fold on first paint: the Computer control panel
(`section.panel.block`) begins 456 px down the page at this viewport, so 264 px of it is
visible above the fold and 156 px lies below it, and the action row itself sits at document
y 730 → 762. Reaching it requires scrolling. That is a usability limitation of the
1280×720 layout and is recorded in `docs/KNOWN_ISSUES.md`.

The table below described the **pre-CTRL-01 three-panel build** and is retained only to
show what changed. It is not the current layout.

| Element (pre-CTRL-01 build) | scrollHeight | clientHeight | overflow-y | Result |
|---|---|---|---|---|
| `.panel.left` | 698 | 609 | auto | scrolls |
| `.panel.center` | 1251 | 609 | auto | scrolls |
| `.panel.right` | 1599 | 609 | auto | scrolls |
| `.grid` | 631 | 631 | hidden | not clipping |
| document | 720 | 720 | — | no page scroll, no horizontal overflow |

The pre-CTRL-01 build was the one that reported "no page scroll". The current build
scrolls the document by 217 px because two new panels were added below the grid.

## Frontend tests

`apps/hud` has 25 vitest tests: 18 pure-derivation tests (`deriveCoreState`, formatters,
local-command matching, the "missing measurement is never a zero" rule) and 7 component
tests rendering `App` against a stubbed fetch. They assert real backend values are shown,
the mock provider is labelled as such, absent capabilities are labelled "not configured"
and disabled, and a missing session or unreachable backend produces the right notice.

There is no Playwright end-to-end test; the live browser verification above is the
equivalent evidence for this phase.

## CTRL-01 and DEV-SELF-01 evidence

- **Input safety:** `tests/security/test_control_safety.py` covers focus mismatch, stale
  observation, target, process, window-handle and DPI mismatch, out-of-scope application,
  out-of-scope operation category, an unapproved origin refused at the policy layer, an R2
  submission that a session can never grant, owner interference, emergency key release, the
  exclusive lease, the action budget, session expiry, observation scoping, and the CSRF,
  Origin and Host guards on every new POST route. A positive HTTP round trip starts and
  stops a control session.
- **Change isolation:** `tests/security/test_selfdev_isolation.py` covers path escape,
  absolute paths, forbidden policy, approval, audit, sandbox, config and auth targets,
  credential requests, instruction injection, arbitrary commands, too many files, the
  secret scan, the sandbox command allowlist, worktree isolation, credential scrubbing, the
  traceability cross-check, milestone exclusion, provider authorisation, and the refusal to
  activate or merge.
- **Live pipeline:** `SelfDevPipeline.run(provider_id='mock')` against this repository
  produced a real isolated worktree under `%LOCALAPPDATA%\JarvisMCore2\selfdev`, a prompt, a
  response, a sanitised patch applied by `git apply`, a sandboxed `python -m pytest -q` run
  inside the worktree, a diff, a secret scan and a rollback plan, with
  `activated: false` and `merged: false`.

  The base commit of that worktree was `af508f0`, the `dev/master-development` commit the
  worktree branched from. The sandboxed run finished with **exit 0** and one skip: the
  isolated worktree has no built HUD `dist/`, so `test_hud_is_served` skips there exactly
  as it does in a fresh checkout. Nothing failed. The CI backend job builds the HUD first,
  so that test runs there.

  The requirement the mock provider selected is a roadmap bookkeeping task (F0-01). The mock
  generates a placeholder module that records the requirement it was made for. It
  demonstrates the machinery end to end; it does not implement a product capability.

### Live control round trip (simulator-backed)

Driven against the real `run_jarvis.cmd serve` process over HTTP, with a real owner session
redeemed from a single-use bootstrap token and the real CSRF header. Only the simulator
adapter was exercised: enumerating the live desktop's window list would read unrelated
private content, which the blueprint forbids outside an approved control session.

```
GET  /health                              -> 200
GET  /api/status                          -> 401  (no session)
GET  /api/control/status                  -> 401  (no session)
GET  /api/selfdev/status                  -> 401  (no session)
POST /api/control/session                 -> 401  (no session)
GET  /health  Host: evil.example          -> 403  host_not_allowed
GET  /health  Origin: evil                -> 403  origin_not_allowed
GET  /auth/bootstrap                      -> 303 -> /   (session cookie set)
GET  /auth/bootstrap (replay)             -> 403  (token is single-use)
POST /api/control/session/stop (no CSRF)  -> 403  csrf_failed
GET  /api/control/status                  -> 200  adapters: browser, screen, simulator, windows
GET  /api/control/apps                    -> 200  85 applications
GET  /api/control/targets?adapter=simulator -> 200  1 target
POST /api/control/session                 -> 201  state=active, lease held
POST /api/control/actions (type_text)     -> 201  task QUEUED
POST /api/tasks/{id}/run                  -> 200  task SUCCEEDED
POST /api/control/session/stop            -> 200  state=stopped
POST /api/control/emergency-stop          -> 200  stopped=true
GET  /api/selfdev/status                  -> 200  6 providers, 5 not_authorised, 1 mock
GET  /api/selfdev/gaps                    -> 200  53 gaps (8 implemented, 3 partial, 42 unimplemented)
```

The authorisation is recorded in the audit chain, not asserted:

| Audit event | Detail |
|---|---|
| `policy_decision` | `allow`, reason `control_session_grant`, risk `R1`, tool `control.type_text` |
| `dispatch_started` | `allow`, reason `control_session_grant` |
| `dispatch_result` | `succeeded` |
| `task_finished` | `SUCCEEDED`, `tool_calls: 1` |

The action executed against the deterministic simulator. The simulator's own text buffer was
**not** read back independently, so this evidence is the audit chain and the task result, not
a claim about the typed characters.

### Inventory honesty and application-id agreement

Two defects were found and fixed by this session's live run, both of which would have made
CTRL-01 unusable in practice:

- **Capability status.** The inventory reported `supported` for Chrome, Edge, VS Code and
  Notepad purely from name matching, although none had been exercised. The blueprint requires
  "never report untested apps as working", so `supported` is now reserved for an application
  whose adapter was exercised against it on this machine, and the live inventory reports
  `not_tested` for every entry. `EXERCISED_APPS` is empty by design.
- **Application id.** The inventory published short canonical ids (`notepad`) while the
  Windows adapter derived an id from the process name (`notepadexe`). A session scoped from
  the HUD's approval chips could therefore never match a real window: every action was
  refused as `app_not_in_session_scope`. Both sides now resolve through one function, and a
  regression test scopes a session by the inventory's id and asserts the adapter's own target
  is accepted.

Two further identity defects were fixed at the same time: a substring match published
"Notepad++" as `notepad` and "Code::Blocks" as `vscode`, and the blocked-process list was
matched against a name that still carried its `.exe` suffix, so no operating-system surface
was ever blocked.

### HUD verification (live browser, 1280×720)

Both new panels were rendered in the app's panel browser against the live server and read
back from the DOM. **Both captures were taken with the page scrolled down**, because the
Computer control panel starts below the fold at 1280×720; see "Scroll behaviour of the two
sticky elements" above. Screenshots are saved under `docs/evidence/`:

| File | Shows |
|---|---|
| `docs/evidence/hud-control-chip-row-1280x720.png` | The page scrolled so the Computer control panel is in view: the reduced approval-chip row, the approval-category row and the action row |
| `docs/evidence/hud-control-and-selfdev-1280x720.png` | The panel scrolled further: the action row, the adapter list and the observable target, with the Self-development panel beside it |

Read back from the live DOM:

```
APPROVED APPLICATIONS
Google Antigravity not_tested   Google Chrome not_tested   Microsoft Edge not_tested
Notepad not_tested              Visual Studio Code not_tested
79 other installed programs have no reviewed adapter and cannot be scoped.

APPROVED OPERATIONS   pointer  keyboard  text  clipboard  window
ADAPTERS  browser AVAILABLE | screen AVAILABLE | simulator AVAILABLE | windows UNAVAILABLE
   windows: window enumeration is available, but pywinauto could not be imported,
            so no keyboard or mouse input can be sent
OBSERVABLE TARGETS
[Simulated] Untitled - Notepad    FOREGROUND    notepad pid=4242 hwnd=65537 dpi=1
```

Only applications with a reviewed adapter are offered as approval chips. The remaining
installed programs are counted rather than listed, because a scope that names an application
with no adapter would authorise nothing.

The seeded simulator window is labelled `[Simulated]` in its title and reports
`capability_status: not_tested`. It proves the control path; it is **not** a substitute for
the outstanding owner-observed run against the real applications.

## Continuous integration

`.github/workflows/ci.yml` has three jobs, all `contents: read`:

| Job | What it runs |
|---|---|
| `secret scan` | A dependency-free high-signal credential grep over the checked-out tree. `tests/unit/test_redaction.py` and `docs/legacy` are excluded because they deliberately contain synthetic fixtures. |
| `backend` | Matrix of `windows-latest` and `ubuntu-latest` × Python 3.12 and 3.13. Installs the pinned extras, builds the HUD so `test_hud_is_served` runs instead of skipping, then lints, tests and runs `scripts/doctor.py`. |
| `hud` | `npm ci` from the lockfile, then typecheck, vitest and `vite build`. Uploads `apps/hud/dist` as an artifact. |

### Recorded runs

Every commit on `dev/master-development` **except `af508f0`** has a recorded green hosted
run. The runs recorded when this revision was written are:

| Run | Commit | Jobs | Conclusion |
|---|---|---|---|
| [47321533476](https://github.com/mihran94/JARVIS-MCORE-2/actions/runs/47321533476) | `a9a4184` | secret scan (4 s) · hud typecheck/test/build (14 s) · backend windows py3.12 (1 m 45 s) · backend ubuntu py3.12 (55 s) · backend windows py3.13 (1 m 37 s) · backend ubuntu py3.13 (1 m 2 s) | **all success** |
| [47320639853](https://github.com/mihran94/JARVIS-MCORE-2/actions/runs/47320639853) | `3f9266c` | six jobs | **all success** |
| [47320402220](https://github.com/mihran94/JARVIS-MCORE-2/actions/runs/47320402220) | `97a4503` | six jobs | **all success** |
| [47253708992](https://github.com/mihran94/JARVIS-MCORE-2/actions/runs/47253708992) | `72af824` | six jobs | **all success** (published `main` baseline) |

The run for the commit that carries this section is created by the push itself and cannot
be listed here in advance; the live index is the repository's Actions tab. Its conclusion
is reported with the branch state.

The backend job on each platform builds the HUD before running the tests, so
`test_hud_is_served` executes in CI instead of skipping as it does in a fresh checkout
or a self-development worktree. The ubuntu jobs are the ones that prove the
platform-agnostic assertions, which a Windows-only local run cannot.

#### `af508f0` has no recorded hosted run

The commit that introduced CTRL-01 and DEV-SELF-01 was pushed to `dev/master-development`
and is an ancestor of every commit in the table above, but it has **no** hosted CI run:

```
gh run list --commit af508f09ede16cf085772f5124b721819e9a63f9 --json databaseId,conclusion,headSha
-> []
```

No run anywhere in the repository's full run history carries that SHA, and the workflow
triggers on `push` to `dev/**`, so a run should have been created. The cause is not
established from the client side and is not guessed at here. What can be stated:

- The tree `af508f0` produced is exercised by the later runs, because `97a4503` and every
  commit after it contain that tree.
- The commit's own state **was** verified locally, in a detached worktree checked out at
  that exact commit. The HUD was built first, so the HUD-serving test executes rather
  than skips, which is what the CI backend job does:

  | Command (in the `af508f0` worktree) | Result | Exit |
  |---|---|---|
  | `python -m ruff check src tests scripts` | All checks passed! | 0 |
  | `python -m pytest -q` (no built HUD) | 336 passed, 1 skipped | 0 |
  | `python -m pytest -q` (HUD built) | **337 passed, 0 skipped** | 0 |
  | `npm run typecheck` | no errors | 0 |
  | `npm run test` | 25 passed | 0 |
  | `npm run build` | built in 1.21 s | 0 |

  The single skip is `tests/integration/test_api.py::test_hud_is_served`, which skips when
  `apps/hud/dist/index.html` is absent (`tests/integration/test_api.py:40`). Building the
  HUD removes the skip and the count becomes 337 with none skipped, which confirms the
  skip's identity.

  The HUD run used the workspace's installed `node_modules` through a directory junction.
  That is sound here because `git diff af508f0..HEAD -- apps/hud/package.json
  apps/hud/package-lock.json` is **empty**: the manifest and the lockfile are byte
  identical between that commit and HEAD, so the installed tree is the one
  `af508f0`'s own lockfile resolves.

This is recorded as a gap in **hosted** CI coverage, not as an unverified commit.

### What hosted CI caught that the local Windows run could not

The first three CI runs failed on both `ubuntu-latest` jobs and passed on both
`windows-latest` jobs. Cause: `test_system_reports_real_measurements` asserted
`body['os'] == 'Windows'`, so it failed on Linux with `assert 'Linux' == 'Windows'`.

A local run on Windows cannot verify the fix, because `'Windows'` remains inside the
accepted set. Only the ubuntu jobs prove the assertion is platform-agnostic, and they
pass since that change.

### Scope limit of the secret-scan job

The job greps the **checked-out tree**, not the Git history. A credential that existed
in an earlier commit and was later removed would not be caught by it.

The pre-publication scan was stronger in one respect: `5bf588e` was this repository's
first commit, so there was no prior history to miss and the whole tree was covered.
GitHub's own secret scanning is additionally enabled for public repositories.

## Not tested

- **No live AI provider.** No credential, entitlement or budget has been authorised, so
  every non-mock provider adapter reports `not_authorised`. The blueprint's DEV-SELF-01
  acceptance step "submit it to one authorised real AI provider" is **not** satisfied, and a
  mock pass does not establish it.
- **No owner-observed live desktop mouse and keyboard workflow.** The control engine is
  proven against the deterministic simulator. The UI Automation and Playwright code paths
  exist and are unit-tested, but they were **not** exercised live on this machine: the
  CTRL-01 Windows adapter cannot send input here because `import pywinauto` fails on a
  missing native dependency (`mfc140u.dll`, the Unicode MFC runtime, is not installed), and
  the Playwright browser was never launched against a real page. An actual desktop
  acceptance run is outstanding. Two separate blockers sit in front of it: the owner's
  authorisation, **and** that missing runtime. The Windows adapter reports itself
  `UNAVAILABLE` and says why.
- **No authorised real browser submission.** The DOM adapter and the origin allow-list are
  implemented and tested; a real submission still needs owner approval.
- No real microphone, camera or screen-upload path exists.
- **One branch commit has no hosted CI run.** `af508f0` (the CTRL-01 and DEV-SELF-01
  introduction) was pushed and is on the remote, but no run was created for it. Its content
  is covered by the later runs. See "Recorded runs" above.
- No performance benchmark, soak test or language-accuracy test. Those are Phase 2 and 7.
- The blueprint's Tamil/Tanglish/French language targets are untested; the mock planner
  recognises a few French keywords and no Tamil script.

---

# Session evidence — 2026-12-04, Phases 2/4/5/6 and the P0 foundation

Branch `dev/master-development`. Commits `5b80f56` (P0), `e073171` (voice), `09bc9fb`
(Phase 4), `aaa5360` (Phase 5), `3f21528` (Phase 6), `6aff618` (integration), `694bed6`
(CI fix), `bee9205` (docs).

## Commands and results on the build machine

| Check | Command | Result |
|---|---|---|
| Lint | `python -m ruff check src tests scripts` | exit 0 |
| Backend suite | `python -m pytest -q` | **1263 passed, 3 failed, 0 skipped** |
| HUD typecheck | `npm run typecheck` | exit 0 |
| HUD tests | `npm run test` | 25 passed |
| HUD build | `npm run build` | exit 0, 262 kB JS / 10.8 kB CSS |
| End-to-end | `JARVIS_E2E=1 python -m pytest -q tests/e2e` | **6 passed** |
| Secret scan | `python scripts/secret_scan.py --root .` | clean, tree **and** full history |
| SBOM | `python scripts/generate_sbom.py --check` | current, 27 components |
| Dependency audit | `python scripts/dependency_audit.py` | 25 allowed, 1 review (not installed here), 0 denied; `pip-audit` found no known vulnerability |

The three backend failures are `test_doctor_writes_nothing`,
`test_doctor_reports_each_dependency` and `test_doctor_no_write`. They fail **only** because
this build machine runs Python 3.11 and the doctor requires 3.12. They are not source defects.

## Per-area test counts

| Area | Tests |
|---|---|
| Phase 2 voice | 200 |
| Phase 4 memory, MCP, scheduler, integrations | 186 |
| Phase 5 creative and YouTube | 220 |
| Phase 6 hardware, offline, mobile, agents, office, markets | 201 |
| P0 added by this session (backup, supply chain, secret scan, isolation backend, crash recovery, phase API) | 100+ |
| HUD end-to-end (real server, real browser) | 6 |

## What the new tests actually prove

* **Isolation backend.** A real process runs inside new user, mount, PID and network
  namespaces with `pivot_root` into a minimal tmpfs. The probe must fail to reach a real
  loopback listener, fail to write outside the worktree, fail to see the host repository, run
  as PID 1, show applied resource limits and show a scrubbed environment. A sandboxed
  `pytest` run then proves the host repository is invisible and the network unreachable from
  inside, and a timeout proves the whole process group is killed.
* **Fail-closed by default.** With no backend configured the executor still refuses and
  starts no process. On a platform that forbids unprivileged user namespaces the backend
  reports itself unverified and the executor refuses; the tests that assert a *verified*
  sandbox skip with an explicit reason rather than pretending.
* **Crash recovery.** A child process is killed with SIGKILL while an effect is in flight.
  The task is reconciled, the claimed action is refused as `already_claimed`, no result is
  invented, the effect is not applied twice and the audit chain survives.
* **Backup and restore.** A tampered backup is reported and refused; a broken audit chain in
  a backup is refused; restore refuses to overwrite without `force`, refuses a symlink
  target and removes stale WAL sidecars; retention never deletes the newest backup.
* **End-to-end.** A real `jarvis serve` process, a real one-time bootstrap URL and a real
  browser: real backend state, the Computer control action row visible at 1280x720 without
  scrolling and clear of the command bar, emergency stop reachable at 1280x720, 1920x1080
  and 1024x768, a full task round trip to `SUCCEEDED`, and stop blocking new work.

## Not tested in this session

* No live provider of any kind; every remote adapter reports `not_authorised`.
* No Google, weather, news, YouTube, creative or broker integration was contacted.
* No real microphone, speaker, camera or desktop input.
* The isolation backend could not be verified on the hosted Ubuntu runner, which restricts
  unprivileged user namespaces; CI therefore proves the refusal path and the contract. The
  positive path is proven on the build machine.
* No soak, performance or language-accuracy measurement.

---

# Round 3 - safe core and HUD acceptance gates

**Branch:** `dev/master-development`. **Platform:** Linux build machine, Python 3.11.2
(the project targets 3.12; exactly three `doctor` checks fail here for that reason only).
**Commit:** see `docs/DEVELOPMENT_PROGRESS.md` for the current head.

## Gate evidence

| Gate | Command | Result |
|---|---|---|
| Lint | `python -m ruff check src tests scripts` | exit 0 |
| Backend suite | `python -m pytest -q` | **1983 passed, 3 failed, 3 skipped** |
| The 3 failures | `tests/integration/test_cli.py::test_doctor_writes_nothing`, `::test_doctor_reports_each_dependency`, `tests/security/test_foundation_regressions.py::test_doctor_no_write` | fail only because this machine runs Python 3.11 and the doctor requires 3.12 |
| HUD typecheck / test / build | `npm run typecheck`, `npm run test`, `npm run build` | exit 0, 25 passed |
| HUD end-to-end | `JARVIS_E2E=1 python -m pytest -q tests/e2e` | **6 passed** (real server, real browser) |
| Secret scan | `python scripts/secret_scan.py --root .` | clean; 447 files, tree **and** full history |
| SBOM | `python scripts/generate_sbom.py --check` | current, 28 components |
| Requirement reconciliation | `python scripts/reconcile_requirements.py --check` | current, 20 requirements |

## The specific acceptance behaviours

| Behaviour | Where it is proved |
|---|---|
| Task execution and result verification | `tests/integration/test_orchestrator.py`; the end-to-end round trip reaches `SUCCEEDED` through the real UI |
| Exact approvals | `tests/unit/test_policy.py`, `tests/security/test_asi_regressions.py`; a wrong action hash is refused in `tests/security/test_agents_broker.py` |
| Denial | a denied action leaves no file behind; the end-to-end stop test shows new work is refused |
| Emergency stop | `tests/integration/test_orchestrator.py`, `tests/security/test_control_safety.py` and `tests/e2e/test_hud_e2e.py`; 25 tasks cancelled in 58 ms in `tests/integration/test_performance.py` |
| Restart recovery | `tests/integration/test_durability.py`, and a **real SIGKILL** mid-effect in `tests/integration/test_crash_recovery.py`: reconciled, `already_claimed`, no re-execution, audit chain intact |
| Security regressions | `tests/security/test_asi_regressions.py` plus the refusal suites for control, self-development, isolation, mobile, agents, creative, YouTube, voice and integrations |
| HUD end-to-end | `tests/e2e/test_hud_e2e.py`: real backend state, the action row visible at 1280x720 without scrolling, emergency stop reachable at three viewports, a full task round trip, and stop blocking new work |

## CI

| Run | Commit | secret scan | hud | backend ubuntu 3.12 | backend ubuntu 3.13 | backend windows 3.12 | backend windows 3.13 |
|---|---|---|---|---|---|---|---|
| `47414411746` | `9be82f9` | pass | pass | pass | pass | **fail** | **fail** |
| `47429960713` | `02d5032` | pass | pass | pass | pass | **fail** (5 failures, each named) | **fail** (5 failures, each named) |
| `47432298164` | `79ccf53` | pass | pass | pass | pass | **fail** (2 failures, each named) | **fail** (2 failures, each named) |
| `47434332288` | `70b67ef` | pass | pass | pass | pass | **fail** (2 failures, each named) | **fail** (2 failures, each named) |
| `47436010215` | `fc3c088` | pass | pass | pass | pass | fail | fail |

**The failure list is now readable without the job log.** The Windows job log archive returns
HTTP 404 through the only available GitHub identity, so the test session itself names its
failures: `tests/conftest.py` writes a machine-readable report and publishes it as GitHub error
annotations, which the public Checks API exposes. A green job publishes the same counts as a
`notice`, and every skipped test with its reason. `scripts/ci_annotate_failures.py` does the same
from a report file, for a workflow that wants a separate step.
---

# Session evidence - 2026-12-05, the provider controls, the four roadmap items and MIS-01

Branch `dev/windows-job-limit-abi`. Everything below was measured on the build machine
(Linux, Python 3.11.2). The product targets 3.12, so exactly three `doctor` tests fail
here for that reason alone; they pass on CI's 3.12 and 3.13.

## Commands and results

| Check | Command | Result |
|---|---|---|
| Lint | `python -m ruff check src tests scripts` | exit 0 |
| Backend suite | `python -m pytest -q` | **2106 passed, 3 failed, 5 skipped** |
| The 3 failures | `tests/integration/test_cli.py::test_doctor_writes_nothing`, `::test_doctor_reports_each_dependency`, `tests/security/test_foundation_regressions.py::test_doctor_no_write` | fail only because this machine runs Python 3.11 and the doctor requires 3.12 |
| HUD typecheck / test / build | `npm run typecheck`, `npx vitest run`, `npm run build` | exit 0, **61 passed**, built |
| HUD layout review | `python scripts/hud_ui_review.py` | **70 checks, 4 failed** (the same `span.core-orbit` overhang in the workspace view; the corner view passes all 35 of its checks) |
| HUD interaction review | `python scripts/hud_interaction_review.py` | **23 checks, 0 failures** |
| Uncertain-effect evidence | `python scripts/uncertain_effect_report.py` | dispatch uncertain, ledger 1; after restart ledger 1; reconciled `already_applied`, ledger 1 |
| Secret scan | `python scripts/secret_scan.py --root .` | clean, 0 findings in the tree and in the history |
| SBOM | `python scripts/generate_sbom.py --check` | current, 28 components |
| Requirement reconciliation | `python scripts/reconcile_requirements.py --check` | current, 20 requirements |

## The new tests and what they prove

| Area | Tests | What is proved |
|---|---|---|
| Uncertain effect (MIS-01) | 5 | A submission whose response is lost is recorded as uncertain; a restart re-dispatches nothing; the sink ledger still holds **exactly one** entry; a receipt settles the action without repeating it; a restart **while the action was dispatched** (child killed with SIGKILL) behaves the same; a duplicate is reported as a duplicate |
| Missions (QUAL-01) | 9 | A mission survives a restart; the quality gate refuses completion while a checkpoint is open and names what is missing; a settled checkpoint is never moved again; a blocked mission is resumed and a failed one is not |
| Adapter contract (ADP-01) | 6 | Every live adapter answers one contract with a version; an unknown contract version is refused; two families may not claim the same id; an unauthorised adapter says so |
| Guided setup (SETUP-01) | 6 | Every step is measured on the running installation, carries a reason and a command, and the guide writes nothing and never spends |
| Workflow lifecycle (SKILL-01) | 8 | Propose, approve, version, review, disable, enable and delete; the version history is kept; an earlier approval never covers new steps |
| New API surface | 6 | Adapters, setup, missions and workflows over the real backend, with the CSRF header required on every write |
| Provider settings | 9 | The masked provider view, the owner switch, the spending cap and the credential path |

## One defect this session found and fixed

The voice package is restricted to a small allowlist of standard modules, and the new
provider-settings module broke it by importing `stat`, `json`, `tempfile`,
`contextlib` and `pathlib`. The atomic owner-private file write now lives in
`jarvis/core/json_file.py`, which the voice package may import, and the settings path is
passed as a string. The allowlist test is green again and the rule itself is unchanged.

## A second defect, found by a test that was already there

`tests/unit/test_backup.py::test_a_tampered_backup_is_reported_and_never_restored` began
to fail once the database grew. The cause was a real weakness rather than a flaky test:
`verify_backup` inspected the file **before** checking the checksum and returned early
when the tampered file was no longer a readable database, so a tampered backup could be
reported without the checksum finding. The checksum and the size are now checked first
and are never skipped, so a tampered backup is always reported as tampered.

## A third defect, found by CI on Windows

The first Windows run of this work failed one test:
tests/integration/test_provider_settings.py::test_a_credential_is_stored_and_never_answered_back
asserted that the credential file has mode 0o600. On Windows that is not a property the
platform provides: os.chmod only toggles the read-only attribute, so the mode reads 0o666
whatever the store asks for. The assertion claimed a protection Windows does not offer.

The test now asserts what each platform actually guarantees. On POSIX it still requires
owner-only mode bits. On Windows it requires that the file is not a symlink, that it sits
in the owner's data root, that the owner can still write it, and - reading the
access-control list with a fixed icacls argument vector - that the file grants nothing to
a broad principal (Everyone, Users, Authenticated Users) that its directory does not
already grant. When icacls is unavailable the test skips that part with an explicit reason
rather than pretending it was checked.

## Not tested in this session

* No live provider of any kind; every remote adapter reports `not_authorised` and the
  spending cap stays at zero.
* No vendor receipt: the uncertain-effect reconciliation is proven against a controlled
  local sink, not against a real external effect.
* No Google, weather, news, YouTube, creative or broker integration was contacted.
* No real microphone, speaker, camera or desktop input.
* No Windows display scaling run and no HUD review on the owner's own screen.

# Session evidence - 2026-12-06, the blueprint reconciliation, the verified Notepad save and the Dot handoff

**Branch:** `dev/blueprint-completion-2026-12-06`, base `b3c69cf` (merged main).
**Pull request:** #3. **Final commit:** `8dc415a0e7b8b7acfb91351491645cb11c603dce`
on the remote; the local tree is byte-identical (tree
`3ec9453b3fe84756c357d063831e59d65798f14b`).

## Commands and results

| Command | Result |
|---|---|
| `python -m pytest -q` (unit, integration, security) | **2306 passed, 7 failed, 5 skipped** in 224.28s |
| the same suite on the untouched base `b3c69cf` | 2239 passed, 7 failed, 6 skipped |
| `python -m ruff check src tests scripts` | clean |
| `npm test -- --run` in `apps/hud` | **80 passed**, 9 files |
| `JARVIS_E2E=1 python -m pytest -q tests/e2e` | **10 passed** against the real server, the real API and the built HUD |
| `python scripts/reconcile_requirements.py` | wrote the reconciliation for **29 requirements** |

The seven failures are identical on the untouched base: three in
`tests/unit/test_devstudio_studio.py` and four in
`tests/security/test_isolation_backend.py`. This executor denies read-only bind
remounts and user namespaces, which is the limitation the PR #2 description already
records. The delta against the base is the new tests only, and the one test that
changed from skip to pass is the HUD-serving test, because the HUD was built.

## The new tests and what they prove

**The verified Notepad save** (`tests/integration/test_control_notepad_save.py`, 21
cases; `tests/security/test_windows_notepad_save.py`, 4;
`tests/security/test_windows_notepad_dialog.py`, 5;
`tests/security/test_windows_clipboard.py`, 4): an unapproved save types nothing and
writes nothing; a window handle that does not match is refused; a window that is not
the foreground window is refused; the control emergency stop and the global emergency
stop both end the run; an existing destination is never overwritten and costs no
keystroke; saved bytes that do not match are reported and the file is left for
inspection; a file that appears immediately after the save is not reported as a
success; a file that appears before the commit is never overwritten; a file that
appears after the file name entry is refused; the focus lost between writing and
saving refuses the save; the clipboard survives a paste untouched; a clipboard that
cannot be preserved is refused without being modified; a failed clipboard write is
refused and the clipboard put back; a changed file name stops the save before
anything is committed; a Save control that cannot be bound refuses instead of
pressing Enter; a dialog that is not owned by the reviewed window is refused; and an
uncertain save is never replayed.

**The Dot handoff** (`tests/integration/test_dot_handoff.py`, 14 cases): the preview
returns the brief with `trust: untrusted` and never creates state, the refusals cover
an empty, oversized, non-UTF-8, duplicated, wrongly-versioned, extra-key, traversing,
lone-surrogate and blank-goal brief, the report omits the goal, the checkpoint title
and the detail, the report names `recorded_status` and `verification: recorded_only`,
a manually recorded verified checkpoint is still only recorded, and **the preview run
twice against a live data root leaves every state table unchanged**.

**The requirement coverage** (`tests/security/test_selfdev_requirement_coverage.py`, 12
cases): the addendum prefixes are recognised, the addendum is in the repository and is
read, every requirement of both documents is detected, the newest roadmap is the one
that is read, every traceability claim is true of the filesystem, every addendum
requirement is in the map with a note, and no addendum requirement is reported as an
unimplemented gap.

## Not tested in this session

* No live provider of any kind; every remote adapter reports `not_authorised` and the
  spending cap stays at zero.
* No Windows desktop. The document-control write, the Save As binding, the bound Save
  control and the overwrite guard are proven against controlled facts, not against a
  real Notepad.
* No vendor receipt, no Google, weather, news, YouTube, creative or broker call.
* No real microphone, speaker, camera or desktop input.
* No Windows display scaling run, no HUD review on the owner's own screen, and no
  Windows browser.
* The owner-mediated handoff was exercised only through the local CLI with synthetic
  briefs. There is no Dot, no shared report and no recipient.

## CI on the delivered commit

The pull-request run for the delivered head is
`47648402719` (`https://github.com/mihran94/JARVIS-MCORE-2/actions/runs/47648402719`).

| Job | Result |
|---|---|
| secret scan | success |
| backend (ubuntu-latest, py3.12) | **2299 passed, 19 skipped, 0 failed** in 137.87s |
| backend (ubuntu-latest, py3.13) | **2299 passed, 19 skipped, 0 failed** in 119.80s |
| backend (windows-latest, py3.12) | **2293 passed, 25 skipped, 0 failed** in 602.56s |
| backend (windows-latest, py3.13) | **2293 passed, 25 skipped, 0 failed** in 594.83s |
| hud (typecheck, test, build) | success |

Windows CI caught one real defect in this work, and it was fixed rather than
explained away: a compatibility assertion depended on the platform, because the
system Notepad is a known application on Windows and is not known on Linux, so the
evidence behind its row is spelled differently. The assertion now states the rule
that does not depend on the platform - a simulated exercise never upgrades a
capability status and the evidence is never a live exercise.

# Session evidence - 2026-12-08, the one-window HUD: the Arc Core, the ring gauges and the dock

Branch `feature/mark58-parity-audit` in the isolated working copy
`jarvis-mcore-2-mark58`. The live checkout was not touched.

## Commands and results

| Command | Result |
|---|---|
| `npm run typecheck` (HUD) | **PASS** - no errors |
| `npm run test` (HUD, vitest) | **PASS** - **174 passed**, 0 failed (132 before this slice; 42 new) |
| `npm run build` (HUD) | **PASS** - 64 modules, `dist/` written |
| `pytest -q -p no:randomly` (backend, project venv) | **PASS** - **2623 passed, 36 skipped, 0 failed** (2610 before this slice; 13 new gates) |
| `ruff check src tests scripts` | **PASS** - all checks passed |
| `python scripts/hud_ui_review.py --out docs/evidence/ui-review` | **PASS** - **95 passed, 0 failed, 95 checks** (66/4 of 70 before this slice) |
| `python scripts/hud_ui_review.py --out docs/evidence/ui-review-look --look-file ...` | **PASS** - **95 passed, 0 failed, 95 checks** |
| `python scripts/hud_interaction_review.py --out docs/evidence/ui-review` | **PASS** - **23 passed, 0 failed, 23 checks** |

Both UI sheets were captured against the **real** JARVIS backend, started by the
review script itself, with the owner session opened from the one-time URL. The
Mark 58 side of the comparison is read from the archive's source and README and
is labelled as such; the reference was never rendered, because PyQt6 is absent
and was not installed.

## The new tests and what they prove

**`apps/hud/src/__tests__/gauge.test.ts`** (8 cases): the dial is 27 segments
over 270°, starting at 225° so the mouth is open at the bottom; the segments
light up to the value (50 % lights 14 of 27); a missing reading lights nothing
and reads `N/A`; the dial turns amber at exactly 85 % and not at 84.9 %; a
reading is clamped into the dial; a point at 0° is east and north is up; and an
arc that falls in angle is drawn clockwise, the way the dial is read.

**`apps/hud/src/__tests__/dock.test.ts`** (6 cases): the dock is the six named
buttons in order; every button has a drawer and a title; the drawer rule
replaces the open drawer, closes the drawer that is pressed again, and never
names two drawers at once.

**`apps/hud/src/__tests__/RingGauge.test.tsx`** (8 cases): the component draws
27 segments, lights 14 of them at 50 %, shows the figure in the middle and the
label in the mouth, turns amber at 85 %, stays plain at 84 %, lights nothing and
says `N/A` without a reading, names its reading for a screen reader, and takes a
figure other than a percentage.

**`apps/hud/src/__tests__/ArcCore.test.tsx`** (7 cases): the core draws the
bearing scale with eight degree labels, the 60-part segmented ring, the radar
sweep, two tilted orbits and three broken rings; it draws two load arcs, CPU on
the left and memory on the right, with their figures standing inside them; a
machine that has not been read lights no arc at all; the name is written in the
gap and the state is written once, not twice; and the voice line is green while
it listens, amber while JARVIS speaks and idle otherwise.

**`apps/hud/src/__tests__/HudDock.test.tsx`** (12 cases): the dock is the six
round buttons with their words; pressing a button opens its drawer; pressing
the open button again closes it; one drawer is shown at a time; the drawer
stands inside the slot of the button that opened it; it wears the shared
overlay frame; it closes from its own close button and with Escape, and Escape
while the dock is closed does nothing; the open button says so through
`aria-expanded`; and a drawer with no content shows nothing.

**`tests/security/test_hud_arc_core.py`** (13 gates): the dial's numbers are
the documented ones and the amber threshold is 85 %; a gauge without a reading
lights nothing; the gauge wears its figure, its label, its hairline and its
glow; the core draws every part the reference names and exactly two load arcs;
the core has no timer, no random value and is fed the backend's CPU and memory
readings; the gauges are fed the backend too and an unread load stays empty;
the core's turning parts run only under `prefers-reduced-motion: no-preference`
and are stopped by both the reduced-motion media query and a still LOOK; the
dock is the six named buttons; the dock shows one drawer at a time; the drawer
opens upward over its button; the drawer wears the shared frame; and the
settings panel and the dock drawer are the window's only two pop-ups, so
opening one closes the other.

## What the sheet now measures that it did not before

The sheet measures the same seven rows per view as before - overflow, the
emergency stop rendered, the emergency stop inside the viewport, the command
input reachable, no control clipped, no element escaping its panel, and no
script error - at the same five viewports, and it now also **opens every dock
drawer and measures it**. Two things changed:

* **The four failures are gone.** The `span.core-orbit` overhang that used to
  fail at four of the five viewports was the small core lens in the workspace.
  The workspace now draws the Arc Core instead, and the review passes at
  **95 of 95** in both captures, the first clean sheet in this branch.
* **One real defect was found and fixed by the sheet.** The first capture of
  this slice failed five rows with `button: CONTROLS` clipped: the dock's
  widest word did not fit inside its button. The label was measured in the
  running browser (46.3 px of text in a 40 px content box), the button and the
  label were given real slack, and the capture was taken again.
* **A second real defect was found by the drawer checks.** A screenshot of a
  closed dock cannot show that a drawer opens upward over its button, stays
  on screen, leaves the command input clear, and never has two open at once, so
  the sheet now opens each of the six drawers and measures it - five more
  checks per viewport, 25 in all. At 390 px a drawer covered the command bar,
  which is where the **Emergency Stop** lives, so the stop could not be
  pressed while a drawer was open. The drawer is now fitted above the command
  bar, the stop is reachable again at every viewport, and the sheet says so in
  every row.

## Not tested in this session

* No live provider of any kind; every remote adapter reports `not_authorised`
  and the spending cap stays at zero.
* No real microphone, speaker, camera or desktop input. The voice line follows
  the **phase** the backend reports - green while listening, amber while
  speaking - because the backend sends no audio amplitude. A waveform is not
  invented to stand in for one.
* No Windows display scaling run, no HUD review on the owner's own screen, and
  no Windows browser.
* The reference was never rendered: PyQt6 is absent and was not installed, so
  the Mark 58 side of every comparison is read from its source and README.

