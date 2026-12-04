# JARVIS M-CORE 2.0 | Phase 1 development report

**Date:** 2026-12-04
**Host:** Windows 10 Pro 22H2 (build 19045), x64
**Project root:** `%USERPROFILE%\Documents\MiniMax\JARVIS M-CORE 2.0\jarvis-mcore-2`
**Data root:** `%LOCALAPPDATA%\JarvisMCore2`
**Provider:** `mock` (deterministic rule-based planner, no AI inference)
**Phase reached:** Phase 1 core deliverables complete; Phase 2 not started.
**Repository:** `mihran94/JARVIS-MCORE-2` (public). `main` is the published baseline frozen at
`72af824`; `dev/master-development` carries the CTRL-01 and DEV-SELF-01 work. No development
branch has been merged into `main`.

No installer or EXE was built. The existing JARVIS project was not read for reuse,
modified, or referenced at runtime.

Paths in this report use `%USERPROFILE%` and `%LOCALAPPDATA%` rather than the account name
so the document can be published without disclosing the owner's Windows username.

---

## 1. Actual hardware configuration

Measured on this PC, not assumed.

| Component | Actual value |
|---|---|
| Machine | Dell Precision 7510, motherboard 0M91XC A00 |
| CPU | Intel Core i7-6820HQ @ 2.70 GHz, **4 physical cores / 8 logical** |
| RAM | 32 GB (2 × 16 GB SK Hynix HMA82GS6MFR8N-TF, 2133 MT/s); 31.9 GiB usable |
| GPU | NVIDIA Quadro M1000M, **2 GiB VRAM**, driver 30.0.15.1363 (NVML reports 513.63) |
| GPU (integrated) | Intel HD Graphics 530, 1 GiB |
| Storage | Samsung PM961 NVMe 256 GB + Intel SSDSC2KF512H6 SATA 512 GB |
| Volumes | C: 475.1 GB total / **261.3 GB free**; E: 234.4 GB free; D: 4 GB system reserved |
| OS | **Windows 10 Pro**, 10.0.19045 — *not* Windows 11 |

### Profile selection

Automatic selection returned **lite**.

```
below Hybrid: physical cores 4 < 8; RAM 31.9 GiB < 32 GiB
```

This PC is **below the blueprint's recommended development workstation** (Windows 11 Pro,
8 cores, 32 GB, 1 TB NVMe, 16 GB VRAM) and below the Hybrid profile. Two independent
criteria fail: physical core count, and usable RAM sitting 0.1 GiB under the 32 GiB
threshold. The 2 GiB VRAM also rules out meaningful local inference. This is a
cloud-first Lite machine.

### Development toolchain found installed

| Tool | Version | Notes |
|---|---|---|
| Python | 3.12.4 x64 | matches the blueprint candidate |
| Node.js | v26.13.0 | available for the React HUD |
| Git | 2.56.0.windows.4 | used for the published repository |
| pytest | 9.2.0 | already installed |
| psutil | 7.2.2 | already installed |
| FastAPI / uvicorn / pydantic / websockets / httpx | 0.162.0 / 0.54.0 / 2.14.2 / 17.4 / 0.28.1 | already installed |
| ruff | 0.17.4 | already installed |
| Java 17, .NET 8 | present | unused |

**Missing:** uv, Docker, FFmpeg, PowerShell 7, CMake, Rust, Go, 7-Zip. None is required
for Phase 1.

**No Python or system package was installed by me.** Every Python dependency Phase 1
needs was already present on this PC.

**183 npm packages were installed** in `apps/hud`, and only after the owner's explicit
approval of `npm install`. That is the one install this session performed. The resolved
tree is 180 package directories on disk and 231 `node_modules/` entries in
`apps/hud/package-lock.json` (lockfile v3, 113,414 bytes), which is the authoritative
record. Nothing else was downloaded, and no system software, browser, driver or model was
installed.

### Shadowing check

The old project is installed as an editable package `jarvis-ai 0.1.1` pointing at a
directory under `%USERPROFILE%\Desktop\` that no longer exists on disk. Its top-level
package is `jarvis_ai`, **not** `jarvis`, so it cannot shadow this project. Verified: from
a neutral directory, `importlib.util.find_spec('jarvis')` returns `None`.

---

## 2. Starter verification: the 15 existing tests

The starter was extracted unmodified and its suite run before any change.

**Run 1 — as shipped:**

```
1 passed, 1 skipped, 2 failed, 11 errors
```

**Root cause (reproducible, Windows-specific).** `checked_directory()` called
`component.mkdir(mode=0o700)` on *every* ancestor of the data root. On Linux `/` already
exists, so `mkdir` raises `FileExistsError`, which was caught. On Windows a drive root
such as `C:\` also already exists, but `mkdir` raises `PermissionError: [WinError 5] Access
is denied` — not caught. Every `Store(...)` construction therefore failed, which is why 13
of 15 tests errored or failed and only `test_doctor_no_write` (which never builds a
`Store`) passed.

Fix — create an ancestor only when it is absent:

```python
if create and not component.exists():
    with contextlib.suppress(FileExistsError):
        component.mkdir(mode=0o700)
```

**Run 2 — after that one change:**

```
14 passed, 1 skipped
```

**Run 3 — Phase 1 suite (the starter API no longer exists):**

```
263 passed
```

The one remaining skip was `test_symlink_directory`: `Path.symlink_to` for a directory
needs Administrator rights or Developer Mode, neither enabled here. The Phase 1 suite
replaces the skip with a **directory junction** (`mklink /J`), which needs no elevated
privilege and sets the same `FILE_ATTRIBUTE_REPARSE_POINT` bit the control tests for. The
reparse-point control is therefore genuinely exercised on Windows rather than skipped.

The original starter test is preserved verbatim in
`docs/legacy/PHASE0A_STARTER_TEST.md`, and each of its 15 properties is re-established
against the Phase 1 core in `tests/security/test_foundation_regressions.py`.

---

## 3. What Phase 1 delivers

```
src/jarvis/
  core/        errors, clock, canonical hashing, ids, redaction, safe paths
  storage/     SQLite (WAL, savepoint-nested transactions), versioned migrations,
               repositories, row mapping
  policy/      risk table, pinned tool registry, decision engine
  approvals/   single-use, hash-bound, expiring approvals
  audit/       append-only log with a SHA-256 hash chain
  tasks/       typed records, bounded state machine, orchestrator
  providers/   adapter contract, deterministic mock planner, explicit router
  tools/       tool contract, exclusive-create-and-verify helper, three tools,
               central execution broker
  verification/ evidence producers
  diagnostics/ real system stats, non-destructive doctor
  api/         loopback FastAPI app, session auth, event hub
  config.py    safe defaults; refuses to start if an unimplemented feature is flagged on
apps/hud/      React 19 + TypeScript + Vite HUD; backend serves the built dist/
config/        default.toml
scripts/       doctor.py
tests/         unit / integration / security
```

### Requirement status

| ID | Capability | Phase 1 state | Evidence |
|---|---|---|---|
| CORE-01 | Task orchestration | **Met** | Typed task, bounded steps, durable state, enforced limits |
| CORE-02 | Persistent queue and recovery | **Met** | Restart preserves QUEUED; in-flight becomes NEEDS_RECONCILIATION, never re-dispatched |
| SEC-01 | Owner-controlled policy | **Met** | R0 allow; R1/R2 exact single-use approval; R3 denied; 12 distinct denial reasons |
| SEC-02 | Emergency stop | **Met** | Immediate, cancels eligible work, reports in-flight; resume never resurrects |
| WIN-01 | Windows operator | **Partial** | Real CPU/RAM/disk/GPU read. Allowlisted app launch and semantic UIA are Phase 3 |
| FILE-01 | File workspace | **Met** | Fresh file, byte-verified read-back, checksum, traversal/overwrite/reparse rejected |
| UI-01 | M-CORE HUD | **Met** | Live backend state, approval preview, stop/resume, unavailable controls labelled |
| VOI-01 | Live multilingual voice | Not started | Phase 2 |
| MEM-01, BROW-01, MCP-01, PA-01 | | Not started | Phases 3–4; `/api/memory` returns 501 `not_configured` |
| DEV-01, CRE-01, YT-01, OFF-01, MOB-01, EXT-01 | | Not started | Phases 5–6 |

---

## 4. Test results

Commands run from the project root:

```
python -m ruff check src tests scripts      -> All checks passed!   (exit 0)
python -m pytest -q                         -> 344 passed           (exit 0)
python scripts/doctor.py <probe>            -> ok=true              (exit 0)
cd apps/hud && npm run typecheck            -> no errors            (exit 0)
cd apps/hud && npm run build                -> built in ~1.1 s      (exit 0)
cd apps/hud && npm run test                 -> 25 passed            (exit 0)
```

| Suite | Count |
|---|---|
| `tests/unit` | 117 |
| `tests/integration` | 71 |
| `tests/security` | 156 |
| **Backend total** | **344 passed, 0 failed, 0 skipped** |
| `apps/hud` vitest | **25 passed, 0 failed** |

Counts measured with `python -m pytest --collect-only -q <dir>`.

Two warnings remain, both third-party and unrelated to this code:
`StarletteDeprecationWarning` (starlette's TestClient prefers `httpx2`) and a `FutureWarning`
from the deprecated `pynvml` shim, which is suppressed inside the GPU probe.

### Security coverage

All 15 starter properties, plus OWASP ASI01–ASI10, each mapped to at least one regression
test. Notable ones:

- ASI01 — a goal containing injected instructions produces a BLOCKED task with no actions.
- ASI02 — an unregistered tool, a wrong destination, or mismatched declared effects is
  refused before invocation, even with a valid recomputed approval hash.
- ASI03 — a consumed approval cannot be consumed twice; an approval for one action cannot
  authorise another; an expired approval is refused.
- ASI05 — shell metacharacters are written as literal file content; no shell tool exists.
- ASI08 — tool-call budget, runtime budget, plan size and byte ceiling all stop a run.
- ASI09 — a forged approval row with the right action id but a wrong hash is refused.
- ASI10 — emergency stop blocks dispatch in the broker itself; risk cannot be understated.

---

## 5. Errors found and fixed

| # | Error | Severity | Fix |
|---|---|---|---|
| 1 | `checked_directory` called `mkdir` on existing ancestors; Windows drive root raises `PermissionError`, not `FileExistsError`. 13 of 15 starter tests failed. | Blocker | Create an ancestor only when absent |
| 2 | `actions` table had no `tool_version` column, so every insert failed at runtime | Blocker | Added to migration 1 and the repository |
| 3 | `VERIFYING -> BLOCKED` was illegal in the state machine, but an action refused at execution time legitimately produces it | High | Added `BLOCKED` to `VERIFYING`'s allowed targets |
| 4 | `assert_within` reported `target_outside_permitted_root` for reserved device names, because `os.path.abspath` maps `...\CON.txt` to the `\\.\CON` device namespace | Medium | Added `is_reserved_device_name()` and an explicit `reserved_device_name` denial reason |
| 5 | Mock planner captured a filler word as a file name (`file named ../../escape` → `named`) | Medium | Added a filler-word lookahead and a path-token rejection lookahead |
| 6 | HUD 5-second poll rebuilt the DOM unconditionally, so buttons went stale between inspect and click | Medium | Per-section change detection; an idle poll no longer touches the DOM |
| 7 | `.grid { overflow: hidden }` with `body { min-height: 100vh }` could clip tall panels | Medium | `body { height: 100vh }` so the middle row resolves; stacked layouts switch to page scrolling |
| 8 | `pynvml` deprecation warning leaked to stderr at startup | Low | Suppressed around both the availability probe and the import |
| 9 | Test helper `tamper_action` did not persist `estimated_cost`, so the paid-action test passed vacuously | Low | Added the column to the helper's UPDATE |
| 10 | HUD first paint claimed "Backend unreachable" before any fetch had been attempted | Low | Added a `loaded` flag; first paint reads "Connecting to the backend…" |
| 11 | Primary task actions (Approve/Deny/Run) were clipped at the centre panel's bottom edge and could not be clicked | Medium | Sticky action bar at the top of the task-detail panel |
| 12 | vitest 2 bundles its own vite 5, so `tsc` failed on incompatible `Plugin` types against vite 6 | Low | Bumped vitest to ^3.0.0 (resolved 3.2.7) |
| 13 | esbuild's postinstall was blocked by npm's install-script allowlist, so a build could not run | Low | Approved the esbuild install script |
| 14 | The capability inventory reported `supported` for Chrome, Edge, VS Code and Notepad from name matching alone, although none had ever been exercised. The blueprint requires that an untested application is never reported as working. | High | `supported` now requires an entry in `EXERCISED_APPS`, which is empty by design; everything else is `not_tested` or `limited` |
| 15 | The inventory published canonical ids (`notepad`) while the Windows adapter derived an id from the process name (`notepadexe`), so a session scoped from the HUD's approval chips never matched a real window — every action was refused as `app_not_in_session_scope` | Blocker | Both sides resolve through `canonical_app_id`; a regression test scopes a session by the inventory id and asserts the adapter's own target is accepted |
| 16 | Known applications were matched by display-name substring, so "Notepad++" was published as `notepad` and "Code::Blocks" as `vscode`, and the real program was silently dropped from the inventory | High | Match the whole executable name, with a whole-name display fallback; `display_slug` keeps distinguishing characters such as `+` |
| 17 | The blocked-process list was compared against a name that still carried its `.exe` suffix, so no operating-system or credential surface was ever blocked | High | The list holds bare stems and the comparison strips the suffix; the blocklist is asserted stem-only by a test |
| 18 | A credential application was classified as an ordinary program, because the credential-window pattern was only applied to window titles and not to the registry display name | High | The pattern is applied to the display name too, so a password manager is `blocked` |
| 19 | The Computer control panel offered all ~80 installed registry programs as approval chips, so the panel was dominated by applications that cannot be driven | Medium | Only applications with a reviewed adapter are offered as chips; the rest are counted in one line |
| 20 | The sticky command bar overlapped the Computer control panel's action row, clipping `Start scoped session / Stop session / List targets / Emergency stop` | Medium | The panel reserves room for the page footer, so the row is no longer *permanently* clipped and scrolling reveals it. It is **not** viewport-pinned: the panel is its own scroll container, so the row's sticky rule resolves against the panel, not the page. Measured in `docs/TEST_EVIDENCE.md` |
| 21 | The Windows adapter reported itself `AVAILABLE` while `import pywinauto` failed, because `win32ui.pyd` links against `mfc140u.dll` (the Unicode MFC runtime) and that runtime is not installed on this machine | High | Each dependency is probed separately; the adapter reports `UNAVAILABLE` and names the reason |

---

## 6. Live verification on this PC

Not only in tests. Driven through the real React HUD against the real server.

1. `run_jarvis.cmd serve` started; banner printed a one-time bootstrap URL.
2. Bootstrap redeemed in a browser: HTTP 303 → 200, session cookie set.
3. HUD showed real values: `Backend: online (live)`, `Provider: mock (no AI inference)`,
   CPU 49.1 % of 8 logical, RAM 50.2 % of 31.9 GiB, disk 255.4 GiB free of 475.1 GiB,
   GPU Quadro M1000M (2.0 GiB), profile `lite`.
4. Blueprint section 12 goal submitted and completed earlier in the session; its task and
   evidence survived two server restarts.
5. A second goal was submitted through the React HUD:
   `create a file named react-check with content "built with vite"`
   → planned 1 action needing approval → approved by exact action hash → run → **SUCCEEDED**.
6. `react-check.txt` verified on disk: 15 bytes, content exactly `built with vite`.
7. Independent CLI read: 2 tasks SUCCEEDED, 3 actions, 2 approvals, 3 evidence,
   27 audit events, chain `intact (27 checked)`.

### Layout measurement

Measured at **1280×720 CSS px** (1600×900 device px) in the app's panel browser. This is
not 1920×1080; that viewport was not available and is not claimed.

**Current build (post-CTRL-01, with the Computer Control and Self-Development panels
added).** The page now has content below the fold, so it scrolls vertically; the three
original panels are shorter and no longer scroll internally.

| Element | scrollHeight | clientHeight | overflow-y | Result |
|---|---|---|---|---|
| `.panel.left` | 395 | 395 | auto | fits, no internal scroll |
| `.panel.center` | 395 | 395 | auto | fits, no internal scroll |
| `.panel.right` | 395 | 395 | auto | fits, no internal scroll |
| `.grid` | 418 | 418 | hidden | not clipping |
| `.grid-extra` | 431 | 431 | visible | not clipping |
| computer control panel | 569 | 418 | auto | scrolls internally |
| document | 937 | 720 | — | **page scrolls vertically**, no horizontal overflow |

Panels clipped by a hidden overflow: **0**. Console: 0 warnings, 0 errors.

The table below describes the **pre-CTRL-01 three-panel build**, which is the state this
report originally described. It is retained to show what changed; it is not the current
layout.

| Element (pre-CTRL-01 build) | scrollHeight | clientHeight | overflow-y | Result |
|---|---|---|---|---|
| `.panel.left` | 698 | 609 | auto | **scrolls** |
| `.panel.center` | 1251 | 609 | auto | **scrolls** |
| `.panel.right` | 1599 | 609 | auto | **scrolls** |
| `.grid` | 631 | 631 | hidden | not clipping |
| document | 720 | 720 | — | no page scroll, **no horizontal overflow** |

### Real-server checks (not TestClient)

```
GET  /health                     -> 200
GET  /api/status                 -> 401   (no session)
GET  /api/system                 -> 401
POST /api/tasks                  -> 401
GET  /api/openapi.json           -> 401
GET  /                           -> 200   (HUD)
GET  /app.js, /styles.css        -> 200
GET  /health  Host: evil.example -> 403 host_not_allowed
GET  /health  Origin: evil       -> 403 origin_not_allowed
```

The WebSocket event stream works in a real browser: the pill reads
`Backend: online (live)`. In the test suite the cookie must be passed explicitly on the
handshake because this starlette `TestClient` does not forward its cookie jar to the
WebSocket transport; that is a harness limitation, confirmed by the live run.

---

## 7. Remaining tasks

### Blocking Phase 2 (needs owner approval)

1. **Authorise one live voice provider** and a spending cap, entered locally into the
   credential vault. No provider account, credential or budget is assumed.
2. **Choose a licence.** The repository has no `LICENSE` file, so it is unlicensed rather
   than open-source by default. This is the owner's decision and should be recorded here.
3. **Pin the CI actions to reviewed immutable SHAs** (or newer majors). `actions/checkout@v4`,
   `actions/setup-node@v4`, `actions/setup-python@v5` and `actions/upload-artifact@v4` still
   target Node 20 and are force-run on Node 24, which the run annotations report.

### Phase 1 gaps, honestly stated

3. The mock planner recognises only three intents (system statistics, a system report, a
   named text file). It is not an AI model and does not generalise. This is deliberate.
4. `WIN-01` is partial: app launch and semantic UIA are Phase 3.
5. Approval is per-action, with one exception: the blueprint's narrowly scoped *session*
   permission for R1 is implemented. A control session grants R1 only inside its declared
   application, origin and operation-category scope, and R2 consequences are never
   satisfiable by a grant.
6. The HUD renders the full `system.stats` output JSON inline, which makes the task-detail
   panel verbose. It is truthful and scrollable, but should be summarised.
7. Profile affects reporting only; per-profile concurrency limits are not yet differentiated.
8. `config/default.toml` is read at startup only; there is no reload.
9. No backup, restore or retention workflow yet (blueprint section 6).
10. Backend dependency versions are pinned in `pyproject.toml` extras but there is no
    generated Python lockfile. The HUD has a real lockfile: `apps/hud/package-lock.json`.
11. `.github/workflows/ci.yml` was rewritten and does run on GitHub: Windows and Linux on
    Python 3.12 and 3.13, plus the HUD job and the history-wide secret scan. The recorded
    runs are listed in `docs/TEST_EVIDENCE.md`. One branch commit, `af508f0` (the CTRL-01
    and DEV-SELF-01 introduction), has **no** hosted run; its tree is covered by the runs
    for the commits after it, and the gap is recorded rather than omitted.
12. The HUD has no Playwright end-to-end test; its coverage is 25 vitest unit/component
    tests plus the live browser verification recorded here.

### Later phases

13. Phase 2 voice: live provider, audio streaming, VAD, language detection, mute,
    barge-in, reconnect, task bridge. Tamil/Tanglish must be tested with real owner speech.
14. Phase 3 Windows + browser: allowlisted apps, semantic UIA, local browser fixture, one
    authorised real workflow. The CTRL-01 engine now performs the keyboard, mouse, clipboard
    and browser operations inside an owner-approved session; what is still outstanding is the
    owner-observed run against the real applications, not the capability itself.
15. Phase 4 memory + MCP + personal assistant.
16. Phases 5–7: developer/creative studio, optional expansion, release readiness.

---

## 8. Commands to reproduce

```bat
cd "%USERPROFILE%\Documents\MiniMax\JARVIS M-CORE 2.0\jarvis-mcore-2"

run_jarvis.cmd doctor
run_jarvis.cmd serve

python -m ruff check src tests scripts
python -m pytest -q
python scripts/doctor.py

cd apps/hud
npm run typecheck
npm run build
npm run test
```

The bootstrap URL printed by `serve` is **single-use** and expires in 10 minutes. Opening
`http://127.0.0.1:8765/` without a session shows only a "No owner session" notice; start
`serve` again to obtain a fresh URL.

If `apps/hud/dist` is missing, `/` returns HTTP 503 with the exact build command rather
than a blank page.
