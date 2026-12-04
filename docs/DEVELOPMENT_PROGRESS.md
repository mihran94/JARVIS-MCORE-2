# Development progress

**Date:** 2026-12-04
**Project:** `%USERPROFILE%\Documents\MiniMax\JARVIS M-CORE 2.0\jarvis-mcore-2`
**Repository:** `mihran94/JARVIS-MCORE-2` (public)
**Branches:** `main` is the published baseline; `dev/master-development` carries the work.
**No merge to `main` has been performed.**

## Phase status against Master Blueprint v1.2

| Phase | Blueprint deliverables | State | Evidence |
|---|---|---|---|
| 0 | Local preflight and foundation | **Complete** | `docs/DEV_REPORT.md` records the actual hardware, the starter baseline and the Windows drive-root fix |
| 1 | Safe core and HUD | **Complete** | Backend suite, HUD suite, live browser verification |
| 2 | Live voice | **Engine complete, live blocked** | `src/jarvis/voice/` with 200 tests; no authorised credential and no transport, so no real provider round trip |
| 3 | Windows operator and browser agent | **Partial** | CTRL-01 engine tested; live desktop and browser acceptance outstanding and additionally blocked by `mfc140u.dll` |
| 4 | Memory, MCP, personal assistant | **Engines complete, integrations disabled** | `src/jarvis/memory/`, `mcp/`, `scheduler/`, `integrations/` with 186 tests; every external integration is disabled and no live service was contacted |
| 5 | Developer, creative, self-development | **Partial → engines complete** | DEV-SELF-01, creative studio and YouTube studio exist and are tested; no live provider, no upload transport |
| 6 | Mobile, offline, extensions | **Engines complete** | Hardware profiles, offline registry, mobile pairing, agent gateway, office assistant and paper-trading simulation, all tested |
| 7 | Security, reliability, release | **Partial** | Supply-chain gates, verified isolation backend, backup/restore/retention and crash recovery are in place; soak and owner acceptance outstanding |
| 8 | GitHub source sync and CI | **Complete and extended** | SHA-pinned actions, history secret scan, SBOM check, licence/vulnerability audit, real browser end-to-end job |

## What was built in this session

### P0 — foundation and security hardening

* **Python dependency lockfile.** `requirements.lock` is a universal, hash-pinned resolution of
  the `metrics`, `api`, `test` and `lint` extras. `requirements-dev.lock` adds the `e2e` and
  `audit` extras for the developer-only jobs. CI installs with `--require-hashes`.
* **SBOM.** `scripts/generate_sbom.py` emits a deterministic CycloneDX 1.5 document from the
  lockfile; `docs/SBOM.cdx.json` is committed and CI fails when it is stale.
* **Secret scanning of source *and* history.** `scripts/secret_scan.py` scans the working tree
  and every line ever added in any commit, reports a masked preview only, and honours an inline
  allowlist marker for deliberate fixtures. The current tree and the whole history are clean.
* **Dependency security and licence checks.** `scripts/dependency_audit.py` classifies every
  locked package's licence as allowed / review / denied and runs `pip-audit`. A scan that did
  not run fails the gate rather than reporting clean.
* **Verified OS isolation backend.** `src/jarvis/selfdev/isolation.py` adds a Linux backend that
  runs untrusted generated code inside new user, mount, PID and network namespaces and
  `pivot_root`s into a minimal tmpfs. It **proves** the isolation at run time with a probe that
  must fail to reach the network, fail to write outside the worktree, fail to see the host
  repository, run as PID 1 and show applied resource limits and a scrubbed environment. The
  default backend is still the null one, so the shipped behaviour remains "refuse". Windows keeps
  refusing, because a job object cannot isolate the filesystem or the network.
* **Database backup, restore and retention.** `src/jarvis/storage/backup.py` takes a consistent
  `VACUUM INTO` snapshot with a manifest (SHA-256, size, schema version, counts, audit-chain
  verdict), verifies before restoring, refuses to overwrite without `force`, refuses a symlink
  target, removes stale WAL sidecars, and prunes by count and age without ever deleting the
  newest backup. Wired into the CLI as `backup`, `backups`, `verify-backup`, `restore` and
  `prune-backups`.
* **Crash recovery.** `tests/integration/test_crash_recovery.py` kills a real child process with
  SIGKILL while an effect is in flight and proves the task is reconciled, the claimed action is
  refused as `already_claimed`, no result is invented, the effect is not applied twice and the
  audit chain survives.
* **CI.** Actions are pinned to immutable SHAs. New jobs: history secret scan, supply chain,
  and a real-browser end-to-end job.
* **Playwright end-to-end suite.** `tests/e2e/test_hud_e2e.py` starts a real server, opens the
  one-time bootstrap URL in a real browser and asserts real backend state, the fixed action-row
  visibility, emergency-stop reachability at three viewports, a full task round trip and the
  stop behaviour.

### Phase 2 — intelligence and live voice

`src/jarvis/voice/`: provider adapters for Gemini Live (first candidate), OpenAI, MiniMax, Groq
and an optional local provider; recorded intelligent selection; typed streaming input and
output; the "Hey Jarvis" wake word; VAD with hangover; a conversation state machine with
barge-in; a mute that provably stops capture; device selection and recovery; echo and noise
modes; Tamil / Tanglish / English / French detection; bounded redacted context; voice-to-task
planning that never executes; timeout, reconnect and recorded fallback; and per-provider spend
ceilings. No network client exists anywhere in the package.

### Phase 5 — creative studio and YouTube studio

`src/jarvis/creative/` and `src/jarvis/youtube/`: prompt engine, script and storyboard,
character and scene consistency, camera / lighting / composition settings, image, video,
voiceover, music and sound-effect adapters, FFmpeg argv building with no shell, subtitles,
thumbnails, artifact verification, copyright checks, and a durable ten-stage YouTube workflow
that cannot publish without a separate single-use owner token.

### Phase 6 — offline AI, mobile and multi-agent

`src/jarvis/hardware/`, `offline/`, `mobile/`, `agents/`, `office/`, `markets/`: hardware
detection with honest `Unavailable` facts, Lite / Hybrid / Ultra budgets, an offline command
registry, a loopback-only local model adapter, three-step device pairing with durable
revocation, bounded multi-agent orchestration behind one permission gateway, read-only office
helpers, and a clearly labelled paper-trading simulation with no live broker path.

### Phase 4 — personal intelligence, memory and MCP

`src/jarvis/memory/`: short and long-term, preference, episodic, task and workflow memory; a
chunked document knowledge base with deterministic local retrieval; owner review, correction,
deletion and export with proven index-entry removal; a quarantine and provenance path for
untrusted content, with tests proving that an injected instruction cannot become active
behaviour; and bounded, redacted prompt context.

`src/jarvis/mcp/`: a trusted host with an allow-list, owner enablement, JSON-RPC over stdio
proved against a real subprocess server, schema validation, credential-argument refusal, R3
denial and a decision object for every call. The registry starts empty, so nothing is trusted.

`src/jarvis/scheduler/` and `src/jarvis/integrations/`: a durable scheduler with at-most-once
delivery proved across a restart, and typed Google, weather and news interfaces that are
disabled by default. Gmail may create drafts only; there is no send path anywhere.

### HUD

* The Computer control action row is **fixed**: it now lives outside the panel's scroll area, so
  its sticky offset resolves against the page and it stays visible at 1280x720 without
  scrolling and never sits behind the command bar. Proven by the end-to-end suite.
* A new **Delivered phases** panel renders the live capability reports for voice, creative,
  YouTube, hardware, offline, mobile, agents, office and markets.

## Verification

| Check | Command | Result |
|---|---|---|
| Lint | `python -m ruff check src tests scripts` | exit 0 |
| Backend tests | `python -m pytest -q` | **1250 passed**, 3 failed, 0 skipped |
| HUD typecheck | `npm run typecheck` | exit 0 |
| HUD tests | `npm run test` | 25 passed |
| HUD build | `npm run build` | exit 0 |
| End-to-end | `JARVIS_E2E=1 python -m pytest -q tests/e2e` | 6 passed |
| Secret scan | `python scripts/secret_scan.py --root .` | clean (tree and history) |
| SBOM | `python scripts/generate_sbom.py --check` | current |
| Dependency audit | `python scripts/dependency_audit.py` | no denied licence, no known vulnerability |

Two cross-platform defects were found by the Windows CI legs and fixed: the office reader
kept a stray carriage return from a CRLF document, and the secret scan could not read the
history of a shallow checkout. A third finding is a dependency gap rather than a defect:
Windows has no system timezone database, so `tzdata` was added to the pinned set.

The three backend failures are `test_doctor_writes_nothing`, `test_doctor_reports_each_dependency`
and `test_doctor_no_write`. They fail **only** because this build machine runs Python 3.11 and the
doctor requires 3.12; they are not source defects and they pass on the CI matrix (3.12 and 3.13).

## Round 2 — integration and completion work

### Memory is connected to the planner

`MemoryService.preferences()` returns only the owner's **active, trusted** preference items, and
the orchestrator passes them to the planner inside `PlanRequest`. The deterministic planner honours
a `report_format` preference through a fixed allowlist (`.json`, `.md`, `.txt`), so a stored
preference really changes the planned destination.

What is deliberately excluded:

* an untrusted or quarantined item — for example a preference ingested from a web page — can
  never reach the planner;
* a preference value outside the allowlist is ignored rather than trusted;
* a memory failure never breaks planning;
* the audit records **how many** preferences were consulted, never their content.

Coverage: `tests/integration/test_memory_planner.py` (15 tests), including owner scoping.

### Agent requests reach the typed tool broker

`src/jarvis/agents/action_runner.py` turns an approved agent request into a normal typed action,
so the policy gateway, the single-use approval service, the broker and the audit log all still
apply. `GatewayRequest` now carries `typed_args`, and the gateway reports `executed: false` when
the executor only queued work, so the audit trail cannot claim an effect that did not happen.

A consequential agent action therefore stops at `proposed` and waits for the owner's exact
approval of the broker action hash. An agent can never cause an effect on the strength of its own
gateway approval.

Coverage: `tests/security/test_agents_broker.py` (9 tests), plus the existing gateway suite.

### Performance and bounded-growth tests

`tests/integration/test_performance.py` asserts generous ceilings that only a real regression
could cross, and prints the measured values:

| Check | Measured on the build machine |
|---|---|
| 2000 policy evaluations | 0.011 s |
| Audit verification, 120 → 600 entries | 0.003 s → 0.011 s (linear) |
| Dispatch, before and after 60 more tasks | 120 ms → 107 ms (no growth) |
| Memory retrieval over 60 items | 20.7 ms |
| Full task round trip | 568 ms |
| Emergency stop cancelling 25 tasks | 58 ms |

## CI status on the published commits

| Job | Result |
|---|---|
| secret scan | **pass** |
| hud (typecheck, test, build) | **pass** |
| backend (ubuntu-latest, py3.12) | **pass** |
| backend (ubuntu-latest, py3.13) | **pass** |
| backend (windows-latest, py3.12) | Lint **pass**, Test **fail** |
| backend (windows-latest, py3.13) | Lint **pass**, Test **fail** |

### What is known, and what is not

* **Known from the job steps** (readable): on Windows the `Lint` step succeeds and the `Test`
  step fails. Ubuntu and the HUD are green.
* **Not known:** the exact list of failing Windows tests for the current head. The Windows job
  log archive returns **HTTP 404** through the only GitHub identity available here, while
  Ubuntu logs download normally. The last Windows log that could be read (run `4a6f493`, one
  commit earlier) showed **12 failures, all `Refused: Unknown timezone`**, with 1289 passing.

  **What the owner should check in the Actions UI**, because it cannot be read from here:

  | Test | What it proves | Risk on a hosted runner |
  |---|---|---|
  | `test_the_windows_probe_demonstrates_every_isolation_property` | The real AppContainer, Job Object and probe demonstrate every isolation property | May fail: the AppContainer token may not traverse to a Python install outside `C:\Program Files` |
  | `test_the_windows_backend_runs_an_allowlisted_command_inside_the_sandbox` | An allowlisted command really runs inside the sandbox | May fail: `AssignProcessToJobObject` fails when the runner's process is already in a job that forbids nesting |
  | `test_the_windows_backend_refuses_when_its_probe_fails` | A failing probe leaves the backend unverified and the executor refuses | Should pass: it asserts the fail-closed contract |

  All three are written to assert the **contract** — verified implies every property was
  demonstrated, otherwise a reason and a refusal — so a runner that cannot demonstrate isolation
  stays honest rather than falsely green. To run them locally on Windows:

  ```cmd
  python -m pytest -q tests/security/test_isolation_windows.py -rs
  ```
* **Demonstrated mechanism, not a guess:** `scripts/reproduce_windows_timezone_condition.py`
  reproduces the Windows condition on any machine — no `tzdata` importable and no timezone
  search path — and in that state exactly the **12 scheduler tests fail** with
  `Refused: Unknown timezone`. With `tzdata` available every zone resolves. Run it twice:

  ```cmd
  python scripts\reproduce_windows_timezone_condition.py          :: the failure
  python scripts\reproduce_windows_timezone_condition.py --fixed  :: the fixed state
  ```

* **Why it happens:** the workflow currently on the branch installs a hard-coded list of pins
  that predates `tzdata`. Windows has no system timezone database, so `zoneinfo` needs that
  package. `tzdata` is pinned in `requirements.lock` and in `pyproject.toml`.
* **The fix:** install the pinned dependencies. `ci/ci-workflow-minimal.patch` adds
  `tzdata==2026.6` to the existing inline install; `ci/ci-workflow.patch` replaces the inline
  list with `pip install --require-hashes -r requirements.lock`.
* **Why it is not applied here:** writing `.github/workflows/*` is refused
  (`403 Resource not accessible by integration`), and `workflow_dispatch` is refused for the
  same reason. The tests were deliberately **not** weakened or skipped to make the job green.

Two genuine cross-platform defects were found by the Windows legs and are fixed: the office
reader kept a stray carriage return from a CRLF document, and the secret scan could not read the
history of a shallow checkout. A third, found on Ubuntu, was FastAPI's optional OpenTelemetry
hook breaking every request when a freshly resolved SDK changed its `get_logger` signature.

## Honest gaps

1. **No live provider anywhere.** No credential, entitlement or budget has been authorised, so
   every remote voice, creative and self-development adapter reports `not_authorised`. A mock or
   fixture pass does not establish a live integration.
2. **No owner-observed live desktop workflow.** Still blocked by the owner's authorisation and by
   the missing `mfc140u.dll` runtime; see `docs/CTRL01_MFC140U_DIAGNOSIS.md`.
3. **No authorised real browser submission.**
4. **Generated-code execution is still refused by default.** The verified backend exists and is
   proved on Linux, but it must be selected explicitly, and Windows cannot be verified at all.
5. **Agent side effects are not wired to the broker.** An agent request carries no typed
   arguments, so the mapping onto a broker action is not yet reviewed; the gateway records and
   refuses instead of executing.
6. **No external integration has ever been contacted.** Memory, MCP, the scheduler and the
   Google, weather and news interfaces exist and are tested against fixtures only. No account,
   OAuth grant or feed was used, so no live acceptance exists for any of them.
7. **No `LICENSE` file.** The repository is unlicensed until the owner chooses one.
8. **No soak or performance evidence** on a real profile.
