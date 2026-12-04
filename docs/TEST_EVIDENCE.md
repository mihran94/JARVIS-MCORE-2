# Test evidence | Phase 1

**Date:** 2026-12-04
**Host:** Windows 10 Pro 22H2 (build 19045), x64
**Python:** 3.12.4
**Profile:** lite
**Provider:** mock (no AI inference)
**Repository:** `mihran94/JARVIS-MCORE-2` (public), branches `main` and
`dev/master-development` carrying the same commit.

## Commands and exit codes

```
python -m ruff check src tests scripts   -> All checks passed!   exit 0
python -m pytest -q                      -> 337 passed           exit 0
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
| `tests/security` | 146 |
| **Backend total** | **337 passed, 0 failed, 0 skipped** |
| `apps/hud` vitest | **25 passed, 0 failed** |

Counts measured with `python -m pytest --collect-only -q <dir>`.

## Starter baseline

| Run | Result |
|---|---|
| Starter as shipped | 1 passed, 1 skipped, 2 failed, 11 errors |
| After the `checked_directory` fix | 14 passed, 1 skipped |
| Phase 1 suite | 262 passed |
| Phase 1 suite plus CTRL-01 and DEV-SELF-01 | **337 passed** |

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

| Element | scrollHeight | clientHeight | overflow-y | Result |
|---|---|---|---|---|
| `.panel.left` | 698 | 609 | auto | scrolls |
| `.panel.center` | 1251 | 609 | auto | scrolls |
| `.panel.right` | 1599 | 609 | auto | scrolls |
| `.grid` | 631 | 631 | hidden | not clipping |
| document | 720 | 720 | — | no page scroll, no horizontal overflow |

Panels clipped by a hidden overflow: **0**.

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

  The base commit of that worktree was the published baseline, whose HUD test predates the
  fix that skips when the HUD has not been built, so the sandbox run reported that one
  failure. The worktree base is the repository's HEAD, so this is expected for a change that
  is not yet committed; the recorded result is reported as it was observed.

  The requirement the mock provider selected is a roadmap bookkeeping task (F0-01). The mock
  generates a placeholder module that records the requirement it was made for. It
  demonstrates the machinery end to end; it does not implement a product capability.

## Continuous integration

`.github/workflows/ci.yml` has three jobs, all `contents: read`:

| Job | What it runs |
|---|---|
| `secret scan` | A dependency-free high-signal credential grep over the checked-out tree. `tests/unit/test_redaction.py` and `docs/legacy` are excluded because they deliberately contain synthetic fixtures. |
| `backend` | Matrix of `windows-latest` and `ubuntu-latest` × Python 3.12 and 3.13. Installs the pinned extras, builds the HUD so `test_hud_is_served` runs instead of skipping, then lints, tests and runs `scripts/doctor.py`. |
| `hud` | `npm ci` from the lockfile, then typecheck, vitest and `vite build`. Uploads `apps/hud/dist` as an artifact. |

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
  proven against the deterministic simulator and against the real UI Automation and
  Playwright code paths. An actual desktop acceptance run is outstanding.
- **No authorised real browser submission.** The DOM adapter and the origin allow-list are
  implemented and tested; a real submission still needs owner approval.
- No real microphone, camera or screen-upload path exists.
- No hosted CI run has been recorded for the commits on `dev/master-development` in this
  revision; the CI results for the pushed SHA are reported in the session summary.
- No performance benchmark, soak test or language-accuracy test. Those are Phase 2 and 7.
- The blueprint's Tamil/Tanglish/French language targets are untested; the mock planner
  recognises a few French keywords and no Tamil script.
- The blueprint's Tamil/Tanglish/French language targets are untested; the mock planner
  recognises a few French keywords and no Tamil script.
