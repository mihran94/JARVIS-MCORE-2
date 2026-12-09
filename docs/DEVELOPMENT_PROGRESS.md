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

| Run | Commit | secret scan | hud | backend ubuntu 3.12 | backend ubuntu 3.13 | backend windows 3.12 | backend windows 3.13 |
|---|---|---|---|---|---|---|---|
| `47414411746` | `9be82f9` | pass | pass | pass | pass | **fail** | **fail** |
| `47429960713` | `02d5032` | pass | pass | pass | pass | **fail** (5 named failures) | **fail** (5 named failures) |
| `47432298164` | `79ccf53` | pass | pass | pass | pass | **fail** (2 named failures) | **fail** (2 named failures) |
| `47434332288` | `70b67ef` | pass | pass | pass | pass | **fail** (2 named failures) | **fail** (2 named failures) |
| `47436010215` | `fc3c088` | pass | pass | pass | pass | __WIN312__ | __WIN313__ |

### The exact Windows failure list, obtained without the job log

The Windows job log archive returns **HTTP 404** through the only GitHub identity available
here, while Ubuntu logs download normally, and the public Checks API exposes only the generic
"Process completed with exit code 1". The failing tests are therefore named by the job itself:
`tests/conftest.py` writes a machine-readable failure report and publishes it as **GitHub error
annotations**, which the Checks API does expose, and the same report goes into the job summary.
A red CI job can now be read from its annotations alone, with no log archive at all.

With that in place, run `47429960713` named **every** Windows failure exactly:

| Failing test | Reason on the runner |
|---|---|
| `tests/security/test_voice_transport_isolation.py::test_the_transport_package_loads_no_network_client_when_it_is_imported` | `PermissionError: [WinError 5] Access is denied` |
| `tests/security/test_voice_isolation.py::test_importing_the_voice_package_does_not_import_the_task_layer` | `PermissionError: [WinError 5] Access is denied` |
| `tests/security/test_isolation_windows.py::test_the_windows_probe_demonstrates_every_isolation_property` | `AssertionError: assert {}` |
| `tests/security/test_isolation_windows.py::test_the_environment_block_is_a_windows_environment_block` | `LookupError: unknown encoding: utf-16-le` |
| `tests/unit/test_integrations_transport_oauth.py::test_the_file_store_keeps_the_grant_private` | `AssertionError: assert '666' == '600'` |

**None of them was a timezone failure.** The earlier hypothesis was right about the mechanism
and wrong about the size of the list. The timezone failures were **13** tests, not 12 — the
thirteenth is in `tests/unit/test_integrations_transport_briefing.py` — and they were only the
first of the two problems.

### The timezone failures, and how they are fixed

* **Mechanism, demonstrated rather than guessed.** `scripts/reproduce_windows_timezone_condition.py`
  reproduces the Windows condition on any machine — no `tzdata` importable and no timezone
  search path — and in that state exactly the **13** timezone tests fail with
  `Refused: Unknown timezone`. With `tzdata` available every zone resolves.

  ```cmd
  python scripts\reproduce_windows_timezone_condition.py          :: the failure
  python scripts\reproduce_windows_timezone_condition.py --fixed  :: the fixed state
  ```

* **Why it happens.** Windows ships no timezone database, so `zoneinfo` needs the `tzdata`
  package, which the product declares in its `scheduler` extra and pins in
  `requirements.lock`. The workflow on the branch installs an inline list of pins that
  predates that declaration.
* **The fix, at the source (`02d5032`).** The test session now provisions the declared
  timezone database itself when the host cannot resolve any timezone, and **only on a CI
  runner** (`GITHUB_ACTIONS=true`). The version is pinned to the declaration, a test proves the
  two never drift apart, and nothing is ever installed on the owner's own machine. The
  declarative fix — installing the lockfile — remains available as
  `ci/ci-workflow-minimal.patch` and `ci/ci-workflow.patch`.

### The Windows defects, and their fixes

| Defect | Cause | Fix |
|---|---|---|
| Two voice-isolation tests could not start their child process | Both rebuilt the child's environment from `os.environ`. On Windows that block carries hidden per-drive entries, and a rebuilt block makes Windows refuse to create the process (`ERROR_ACCESS_DENIED`). Every other child process in the suite inherits the environment and was unaffected | The child now inherits the environment and puts the package on `sys.path` from inside the child |
| The isolation probe reported a refusal with **no evidence** | `probe()` swallowed the exception and returned a report with an empty evidence set, so the contract test could not tell an honest refusal from a report that proved nothing | The probe records the stage and the exception in the evidence, and a launcher that cannot be started is reported as a result document instead of raising |
| The environment block depended on a codec lookup | `build_environment_block` encoded with `utf-16-le`, and the runner's codec registry did not resolve it | The launcher encodes the block by hand and the test compares the exact bytes. The codec is used only as a cross-check, and only where it exists |
| The credential-file test asserted a POSIX mode on Windows | On Windows `st_mode` is synthesised from the read-only attribute and reads `0o666` whatever the access-control list says | The test asserts `0600` on POSIX. On Windows it asserts what Windows can express: the file stays writable for its owner and the grant round-trips. The privacy there comes from the ACL inherited from the owner's own profile directory, and the store never widens it |
| The Google OAuth client refused a client without a secret | The gate demanded a client secret, so a *desktop* client — the type a Google Cloud project issues for a native app — could not be used | The flow is a PKCE public-client flow: the secret is optional and is omitted from the token request when there is none, so an **existing** OAuth client can be reused as it is |
| **The sandbox left the host's Python installation broken** | The restore of the access-control list used `SetFileSecurityW` with a descriptor that carries only the list, and it checked the answer as an error code although the call answers with a boolean. A restore that worked was recorded as a failure and a restore that failed was recorded as a success, so the launcher reported a clean host while the interpreter directory kept the sandbox's access-control list. Every later test that started a child interpreter then failed with `Access is denied` | The restore now puts the list back with the same API the grant used, on the list that was read before the change, and both answers are checked as booleans. A path with no access-control list is refused rather than narrowed, and the launcher verifies that the interpreter is still reachable after the restore and refuses the sandbox if it is not |

The last row is the answer to "can my existing Google Cloud OAuth setup be used": **yes**. No
new project is needed. See `docs/NEXT_LIVE_TESTS.md` section 4 for the exact steps.

**How the Windows failures were found at all.** The job log archive is not retrievable through
the available identity, so the test session names its own failures: it writes a
machine-readable report and publishes it as GitHub annotations, which the public Checks API does
expose. Without that, the list would still be a guess. The diagnostics in the failure message
are what turned "two tests fail" into "the sandbox broke the host's Python installation": the
message carried `sys.executable`, whether that path still existed, the whole `PATH`, and every
attempt that was made to start a child interpreter.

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
5. **An agent cannot cause an effect on its own.** Agent requests are mapped onto the
   typed tool broker (`src/jarvis/agents/action_runner.py`), so a consequential agent action
   lands as `proposed` and waits for the owner's exact approval of the action hash. The runner
   reports `executed: false` rather than claiming an effect that did not happen.
6. **No external integration has ever been contacted.** Memory, MCP, the scheduler and the
   Google, weather and news interfaces exist and are tested against fixtures only. No account,
   OAuth grant or feed was used, so no live acceptance exists for any of them.
7. **No `LICENSE` file.** The repository is unlicensed until the owner chooses one.
8. **No soak or performance evidence** on a real profile.


## Selective legacy planning adaptation, 2026-12-05

Owner-selected local Ollama planning now connects natural goals to registered typed
M-CORE tools. The legacy catalogue/decision design was adapted with stricter parsing,
explicit installed-model selection, bounded requests and no automatic cloud fallback.
The existing approval/broker/verification path owns every effect. Loopback fixture
and simulated desktop tests prove the integration; actual model, audio and desktop
acceptance remain NOT RUN. See `docs/LEGACY_CAPABILITY_PORT.md` for source provenance,
commands, exact scope and outstanding capabilities. Work remains on PR #2.

The Windows input guard also remeasures process/app/title identity before observing
controls and before sending input, adapting the legacy actual-process focus check.
Scoped observation records verification evidence. These additions are mock-native
and simulator-tested; actual Windows UI input remains unverified.


## Supervised mission advancement, 2026-12-05

The existing mission tracker now has a bounded executor over the existing task engine.
It reserves one task per checkpoint before planning, pauses for exact approval,
freezes the plan/provider/model, passes bounded verified observations as untrusted
data, and stops on failure, cancellation, uncertainty or exhausted budgets. Durable
operation claims and atomic action claims prevent concurrent/repeated dispatch.
Recovery performs no execution; verified work survives an abrupt process exit without
replay. HUD and CMD expose advance, recovery, resume/cancel and proof-gated completion.
See `docs/MISSION_EXECUTION.md` for limits and acceptance evidence. General dynamic
ReAct planning and actual Ollama/audio/desktop acceptance are still outstanding.

## Blueprint reconciliation and the consolidated delivery branch, 2026-12-06

Branch `dev/blueprint-completion-2026-12-06` from merged main `b3c69cf`. It carries
the verified Notepad save, the owner-mediated Dot handoff, and the reconciliation of
the blueprint v1.3 upgrade addendum and roadmap v1.4 with the source tree.

**Documents now in the repository.** The blueprint v1.3 upgrade addendum and the
complete execution roadmap v1.4 arrived as owner attachments and were not in the
repository, so nothing in the tree could check itself against them. Both are now
`docs/BLUEPRINT_v1_3_UPGRADE.md` and `docs/COMPLETE_EXECUTION_ROADMAP_v1_4.md`. The
older v1.2 blueprint and the v1.3 roadmap are kept; the newest roadmap is the one the
gap detector reads.

**The requirement set is now complete in the machine-readable map.** The self-development
gap detector reads the blueprint requirement table, and it never saw the nine v1.3
requirements because their prefixes were not recognised and their document was absent.
The prefixes are recognised, the addendum is read with its own column order, and
`docs/TRACEABILITY.json` now carries all twenty-nine requirement ids with their real
source and test files. A claim that names a file that is not on disk is now proved
wrong by a test rather than believed.

**COMP-01 gained a register that says what it knows.** Every known application now
publishes the app version measured on this machine, the adapter version that was really
exercised, the distinct actions exercised, the date, the limits and the evidence. The
exercise ledger keeps the tested actions and the adapter version. A simulated exercise
is recorded but never upgrades a capability status, so no application can claim
`supported` before a live run exists.

**The Dot handoff is owner-mediated, and says so.** `handoff-preview` displays an
untrusted brief and nothing else: it opens no database, so it creates no mission, task,
action, approval, result or evidence row, and it never grants an approval. The payload
carries `trust: untrusted`, `outcome: review_required`, `dispatched: false` and
`approval_granted: false`. `handoff-report` returns recorded status only: the
document declares `verification: recorded_only`, a checkpoint carries
`recorded_status` and `recorded_evidence_count`, and the goal, checkpoint titles,
details, notes, output and paths are all excluded. This is **not** a ChatGPT
connection: nothing in it authenticates a sender, polls an inbox, contacts a provider
or sends a message.

**The verified Notepad save** types a UTF-8 string into the reviewed window's own
document control, saves it to a fresh file in the approved test workspace, and compares
the saved bytes independently. The global clipboard is never touched. See
`docs/NOTEPAD_SAVE_LIVE_TEST.md`.

Still outstanding, unchanged: every live provider, the owner's Windows desktop, the
voice acceptance, the Google grant, the phone pairing, the Windows display scaling and
the owner's own screen review. The owner actions are listed in
`docs/ACCEPTANCE_MATRIX.md` and `docs/PC_UPDATE_PREPARATION.md`.

---

## The owner-mediated Dot handoff, 2026-12-07

The first JARVIS-Dot handoff is built, and it is built so that the **owner is in the
loop at every step**. JARVIS validates one private chat link, hands it to the owner's
own browser, shows a sanitised draft, and stops. The owner pastes the draft and presses
Send in the chat; the owner copies the reply back and pastes it in. JARVIS never reads
the conversation, never sends anything and never contacts the chat service.

**One link, one conversation.** `src/jarvis/dot/destination.py` accepts a link only when
it is `https`, on `chatgpt.com` or `chat.openai.com`, on the standard port, with no
credentials, no query and no fragment, and with a path of exactly `/c/<conversation id>`.
Everything else is refused with a reason and is never rewritten. The record carries
`fetched: false`, `parsed: false`, `page_read: false` and `sent: false`, so a record of
the flow cannot be read as a delivery.

**The draft is sanitised and it names what it left out.** It is assembled from the
owner's own goal and the recorded status that `missions.handoff.mission_report()`
already returns, which leaves out the mission goal, checkpoint titles, details, notes,
output, prompts and paths. Credential shapes, absolute paths and private file names are
removed from the owner's text, and every removal is reported.

**What comes back is untrusted.** A pasted reply that carries a credential is refused
**and never echoed**, so the credential cannot be copied on into a worktree, a log or a
report. A patch is sanitised, applied only to a throwaway worktree outside the source
tree, and shown as an exact diff, including the untracked files that `git diff` alone
hides. The tests that come with it are **proposed**: `auto_run` is false and the engine
never runs them on the owner's behalf.

**One approved run, in the sandbox, and no retry.** The owner approves by quoting the
SHA-256 of the diff, so an approval cannot be moved to another change. The run happens
once; a timeout ends the attempt and is reported with `retried: false` and
`replayed: false`. Emergency stop refuses at every step with `emergency_stop_active`.

**The fallback is a plan the owner approves.** When a clarification goes unanswered or a
provider reports a limit, the plan lists the alternatives this installation actually
has, each with its exact destination and the exact sanitised request. A quota this
client cannot see stays `unknown`; a limit that was reported stops the run, and no
limit is evaded, nothing is retried elsewhere and no consumer chat is written to. A
paid provider needs its own permission on top of the approval, the approval is bound to
the SHA-256 of the preview, and the switch is recorded rather than applied
(`applied: false`, `requires_restart: true`).

**The private integration was investigated separately, and the answer is no.** The
documented OpenAI Conversations API manages only conversations the API itself created
(`conv_*` ids) and offers no way to read or import a consumer chat. The undocumented
consumer endpoint that third-party guides describe would be scraping and would need
the owner's session token. **No supported private authenticated direct integration
exists for this project; none is claimed and none is activated.** See
`docs/DOT_PRIVATE_INTEGRATION.md` and `docs/ADR/ADR-0010-owner-mediated-dot-handoff.md`.

**Where it runs.** `src/jarvis/dot/` (destination, draft, inbound, fallback, status,
service), the `dot-preview`, `dot-open`, `dot-reply`, `dot-run`, `dot-fallback` and
`dot-approve` CLI commands, and the `POST /api/dot/preview|open|reply|fallback` routes
behind the existing Host, Origin, session-cookie and CSRF middleware. The non-app
commands never open the live database. `scripts/dot_demo.py` demonstrates the whole
flow with mock fixtures and a stub opener: no browser, no provider, no paid call, no
listener.

**Two fixes to existing code were needed.** `devstudio/gitcmd.py::untracked_files` now
uses `git status --porcelain -uall`, because the old form collapsed a new directory
into a single entry and would have hidden files from the exact diff. And the Dot
integration tests now set `PYTHONPATH` for their subprocess, because a subprocess does
not inherit the pytest `pythonpath` setting; that also repaired 14 pre-existing local
failures in that file.

**Two defects in this delivery were found and fixed before it was reported.** The
fallback plan was not reading the owner's own configuration, so every alternative was
reported as unusable and none could ever be approved; and the paid-permission rule was
applied inside the plan instead of at approval time, so a paid alternative could never
be approved even with the permission. Both are fixed, and both are covered by
`tests/unit/test_dot_fallback_status.py`.


## Owner memory in the plan, the bind authorisation, and the measured plan set, 2026-12-06

**The owner's memory reaches the planner, and may only inform it.** The memory service
could already build a bounded, redacted prompt context, but the orchestrator never asked
for it, so a recalled fact never reached a plan. It does now: the context is built by the
memory service, is bounded by a hard byte ceiling, carries the trust of every part beside
it, and keeps quarantined records out. It reaches the planner as **data**: the risk, the
scope and the destination of every proposal still come from the registered tool, and the
policy layer never reads the context. The audit records how many records were included and
how many excluded, never their content. A memory failure never breaks the plan.
`tests/integration/test_memory_injection.py` (6 tests) proves it against a controlled
loopback model. **Missing:** the fixture model proves the injection, not a live provider's
use of it, so MEM-01 stays PARTIAL.

**The bind authorisation has an entry point, on the desktop only.** `GET /api/mobile/bind`
reports the bind policy and every recorded authorisation. `POST /api/mobile/bind/authorise`
records one authorisation for one address, with a mandatory reason and an expiry, behind the
owner session and the CSRF token. `POST /api/mobile/bind/revoke` revokes it. The
capabilities panel shows the current authorisation, every recorded one with its revoke
control, and the address and reason fields. The companion API still has **no route** for
it, so neither a phone nor a browser can widen the reach of the loopback API. A loopback
address is refused, because it needs no authorisation. The authorisation is audited and it
expires. `tests/integration/test_mobile_bind_authorisation.py` (7 tests) and
`apps/hud/src/__tests__/CapabilitiesPanel.test.tsx` (3 tests).

**The plan is measured now, not asserted.** The blueprint asks for an initial evaluation
set of ten intents, three paraphrases and four languages - 120 utterances - with some of
them held out from tuning, and for language detection, intent correctness, plan validity
and task success to be measured apart. That set exists: the split is fixed by the
paraphrase index, so the forty held-out rows can never be used to tune anything, and the
runner reports the two splits separately. What the deterministic planner scores is recorded
in `docs/PLAN_EVALUATION.md`: **100 % plan validity**, **85 %** intent recall on the tuning
split and **83 %** on the held-out one, and language detection at **65 %** and **53 %**.
The set found two real defects and both are fixed: a French keyword collision, and Tamil
file names that were invisible to the file-name reader, so a Tamil file name could not be
created at all. The keyword-mapper false positives are left as they are: they are measured
and recorded, because they are the reason INT-01 needs a live model.

**CI on the published commits.** Runs `47698287998` (the pull request run for PR #7),
`47698283038` and `47698278043` on the same branch: the secret scan, the HUD job and all
four backend legs are **green**. Ubuntu py3.12 and py3.13: **2399 passed, 21 skipped, 0
failed**. Windows py3.12 and py3.13: **2395 passed, 25 skipped, 0 failed**. On this build
machine the same tree gives **2406 passed, 7 failed, 7 skipped**: the seven failures are
this container's isolation limits (the namespace probe passes but the bootstrap cannot
exec inside the new root), and the same suites pass on the hosted runners. A skip is never
counted as a pass, and a mock is never called a live integration.

## Grounding, a holographic HUD, and a live path that is wired, 2026-12-07

**A description now finds the element it means.** The Computer Use engine could
already find an element, but only by its exact name, its control type or its
automation id. That is a lookup, not an understanding: "the Save button", "the
field next to Cancel" and the Tamil equivalent all describe elements that have
no such name. `src/jarvis/control/grounding.py` reads the accessibility tree the
adapter already produced and scores every element against the description: an
exact name, a name that contains the phrase, a term the name answers to (*save*,
*file name*, *சேமி*), the kind of the element, the container it sits in, the
neighbour it sits beside - measured from the rectangles the adapter reports - and
an ordinal. When two elements match the description equally well the grounding
**refuses** and reports the candidates, because a wrong element becomes a wrong
click, and a disabled element is never a candidate at all. It is an observation:
it reads the tree and it never sends input. The SDK gains one operation,
`ground_element`, and the vocabulary is now eighteen.

**The HUD carries a holographic layer.** `apps/hud/src/design/holo.css` is a
translucent shell over the design system: a slow parallax grid behind the
console, a fine scanline above it, and every panel turned into glass with a
luminous cyan edge. Three rules govern it. It is a layer, not a redesign: the
palette, the rhythm and every text colour still come from the tokens, and the
layer never sets a text colour. Every colour in it is a design token, so no
colour can exist in the layer and nowhere else, and the four new ones are
measured against the AA target with the rest - nineteen pairs now. Every
animation is slow on purpose, the fastest is eight seconds, and every one of them
is switched off under `prefers-reduced-motion`. The layer reaches every panel
through one import line, so the camera work in the HUD is untouched.

**The live voice path is wired, and it is proved as far as it can be.** The
startup now wires the Gemini Live **and** the OpenAI realtime transport, both
against the shared credential store, and every dispatch rechecks the three gates:
the credential, the owner's switch and the spending cap. The websocket client is
told **never to use a proxy**, because a proxy inherited from the owner's
environment would see the credential and the whole session. A **real websocket
server on the loopback interface** that speaks the vendors' documented wire
shapes now exercises the whole path - the setup message, an audio frame in, the
transcription out - through the **real client**. And a loopback endpoint is
**never counted as a live vendor session**: the transport reports
`transport_ready`, not `live_tested`, so the build cannot claim it reached a
provider it never reached.

**The language detector learned to read structure.** It used to score a sentence
by counting marker words, which fails in the way the evaluation set showed: a
Tanglish sentence borrows its vocabulary from English, so the English markers
out-counted the Tanglish ones. A Tanglish particle or case suffix now makes the
sentence Tanglish - the English words around it are still reported, but they
cannot outweigh the particle - and a French word with no English meaning, or the
imperative ending *-ez*, makes it French. Language detection moved from **65 %
to 100 %** on the tuning split and from **53 % to 95 %** on the held-out one.
The two rows it still misses are English sentences that use no word the English
vocabulary knows, and they are deliberately not fixed: adding exactly those words
would be tuning on the held-out split.

**One defect was found and fixed on the way.** The server printed its
"Listening" banner, and the bootstrap URL the owner is told to open, **before**
the socket was bound, so a browser that opened the URL immediately could be
refused. The socket is now bound before the banner is printed, exactly as the
owner's native desktop shell already did, and a port collision is reported
instead of the banner lying about it. That also unblocked the real-backend HUD
interaction review: **23 checks, 0 failures** against the real server.

Still outstanding, unchanged: the owner's credential and a live vendor session,
the microphone, the owner's Windows desktop, the Windows display scaling and the
owner's own screen review.
## An adversarial audit of this work, and what it found, 2026-12-07

The work above was audited by an agent whose only job was to break it. It found
seven real defects, three of which broke an invariant this delivery claims to
hold. All seven are fixed, and each fix has a test that fails without it.

* **A refused element was grounded.** "the button that is not Save" answered with
  Save. A description can now refuse an element by name, and the refused element
  is never a candidate.
* **A count past the end was grounded anyway.** With one button in the window,
  "the second button" answered with that button. The grounding now refuses when
  the window does not hold the element the owner counted.
* **The loopback guard was a name list, not an address check.** It caught
  `127.0.0.1` and missed `[::1]`, `127.0.0.2`, `127.1` and `127.0.0.1.nip.io`, so a
  session that never left the machine could be counted as a vendor session. The
  guard now reads the address: the whole loopback range, the private ranges, the
  IPv6 loopback and unique-local ranges, the local names, and a name whose first
  label is an address in disguise.
* **A client without proxy support would have used the proxy.** The fallback now
  refuses instead, because a live voice session must never carry the credential
  through a proxy.
* **The claim about the HUD was too strong.** The layer never sets a text colour,
  but the panel behind a text becomes translucent, so a ratio measured on a
  rendered panel moves a little. An independent measurement found 21 of 33
  rendered pairs moving, two of them down. No pair crosses the AA target, and the
  declared pairs keep theirs; the claim now says exactly that.
* **An English word ended in a Tamil suffix.** "hindu" and "kindu" were
  Tanglish, because the case-suffix list carried "-ndu". The list is shorter now
  and the false positive is gone; the measured numbers did not move.
* **A comment lied about the French vocabulary.** It said the short function words
  were left out on purpose while forty of them had been added. The comment now
  says what is true.

The audit also confirmed what holds: two alike elements are refused with both
named, a disabled element is never a candidate, a degenerate description refuses
cleanly, the credential appears in no URL, log, exception or record, all five
gates refuse before a socket is opened, the proxy really is switched off, the
bootstrap URL answers the moment it is printed, a port collision is refused
cleanly, every animation is off under `prefers-reduced-motion`, and the detector
returns no language when it has no signal.
## A task that cannot be done is refused whole, and a price with a source, 2026-12-07

**A request this build cannot do is now refused whole.** The deterministic planner
planned whatever it recognised and ignored the rest: "send an email to ravi about
the report" planned a **report**, and "run the disk usage command in cmd" planned
a **state check**. The owner would have been told a task was done that was not.

The planner refuses a request whole when it names weather, email, a browser, a
reminder, a command or an upload, in the words the owner uses for them, in English,
French, Tanglish and Tamil. The words are matched on word boundaries, because
"called" is not "call", and the Tamil words are matched as whole tokens, because a
Tamil word ends in a combining vowel sign and a regex word boundary does not see one.

It is a **safety** rule, not a comprehension rule: it refuses more, it never guesses
more. The tuning split moved from 85 % to **95 %** intent recall and from 66 % to
**74 %** intent exactness, and every one of its refusal rows is now refused. The
**held-out split did not move**, and that is the honest result: what it measures is a
*paraphrase* the planner is meant to refuse, and a word list cannot tell a paraphrase
from a request it knows. That is what a live model is for, and INT-01 stays PARTIAL.

**A cost figure now says where it came from.** The creative studio carried invented
numbers - 0.04 for an image, 0.20 for a video, 0.01 for a voiceover, 0.05 for a music
bed, 0.02 for a sound effect - with nothing saying where they came from. They are now
the vendors' published prices, each carrying the vendor, the model, the unit the
vendor publishes it in, the page it was read from and the date it was read. Two of them
changed what a request means: the video price is per **generated video**, not per
second, and the voice, music and sound effect prices are counted in the work they
produce, so the charge follows the text, the duration or the characters the owner
asked for. The image price did not change - 0.04 was there before and it happens to
be Imagen 4's published price, but it was a guess until now. `docs/VENDOR_PRICING_RESEARCH.md`
holds the research, including the three vendors that publish **no price** and the two
places where the vendor's own pages disagree with each other.

One claim was wrong and is corrected: the project carried a **ten minute** connection
lifetime for the Gemini Live transport. No vendor publishes that. Google, the one
vendor that documents a limit, publishes **fifteen minutes for audio only and two
minutes for audio with video**.

**A task was cut in half in the HUD, and is not any more.** The task queue sat below
the system metrics, so in a short panel it fell below the fold and the owner saw half
a row and half a status badge. The queue is now the first thing in the column, each
entry is one line with the goal truncated and the full goal in the detail panel, and
the layout review **measures** it: a queue entry that is not one line, or a status
that is not whole and visible, fails the review. The layout review is now 90 checks
over five viewports in two modes, and the interaction review 23 against the real
server; both are green.

**The owner can now accept an MCP server.** The MCP package was complete - the
allow-list, the owner enablement, JSON-RPC over stdio against a real subprocess
server, the schema validation, the credential-argument refusal, the R3 denial and the
decision object - but the registry started empty and no server could ever be
accepted. There is now a `jarvis mcp` command set: `list`, `add`, `enable`,
`disable`, `remove` and `call`. A server is stored beside the credentials in an
owner-private file, starts **disabled**, and the registry is rebuilt from that file
at every start, so a server the owner allowed and enabled is still there after a
restart. A call is a typed action that goes through the policy gateway, the
exact hash-bound single-use approval, the broker and the audit trail - there is no
side door. A credential-shaped argument is refused before the action is written, a
tool whose description tries to instruct the assistant is refused at registration and
never callable, and an R3 call is refused by the policy engine.

The proof is a **real MCP server in a real subprocess** - the repository's own
fixture, speaking the same JSON-RPC over stdio, with no network - and its log shows
that no refused call ever reached it. What is still missing is the part only the
owner can do: **no third-party MCP server has ever been run on the owner's machine**,
and accepting an unvetted program is the owner's decision.
## The browser path is proved, and the ledger is not empty, 2026-12-07

**A browser workflow now runs end to end against a local page.** The gap was that
one real site workflow with an explicit approval had never happened. The test serves
a small form on the loopback interface and drives it through the ordinary typed
browser tools: navigate, type, submit, read. The submission is R2, so it waits for
the owner's **exact** approval - the page receives nothing before that, and a run
before the approval raises rather than proceeding. The read-back is compared with
what the page reported.

The other half of the proof is the refusal: a navigation to an origin the owner
never approved is refused **even after the owner approves that very action**, and
the unapproved server records **zero requests** - it is never contacted.

**The exercise ledger is not empty any more.** The declared application workflows
are run against the deterministic simulator through the same guarded path - session
scope, fresh observation, action budget - and each run is recorded. 29 of the 31
declared workflows are exercised; the two whose tool is a service tool are reported
as not exercised, with the reason, rather than claimed. The register now carries
fifteen rows with the application, the adapter and its version, the actions and the
workflows really exercised, the date, the evidence kind and the limits - and **no
row says `supported`**. The simulated evidence never upgrades a status, so
`EXERCISED_APPS` stays empty and the register still refuses to promote an
application that was never run on the owner's machine.

What is still missing is the owner's part: **no real site has been visited** and
**no application has been exercised on the owner's machine**.

## The console measures itself, and the window paints as a hologram, 2026-12-07

**The task the owner came for was below the fold.** The centre column is the
workspace, but the decorative ring took two hundred pixels of it, so the task
detail - and with it the **Approve this exact action** button - sat under the
edge of the panel. Playwright clicked it anyway, because a browser scrolls to
reach a button; the owner would not have.

The review now measures it: the task detail must be inside the visible middle
column, and the **approval button must be visible without scrolling**. The check
failed when it was added, and it is the reason the ring now gives up its space
when there is an action to decide, the camera preview is a compact strip, and the
middle column is taller. The decoration yields to the decision.

**On a narrow screen the workspace comes first.** One column put the queue and
the system metrics above the workspace, so a phone showed a page of readings and
no console at all. The workspace is now first on one column, and the review
fails if it is not.

**The window paints as a hologram.** The desktop window showed a blank page
until the console loaded. It now paints a themed splash - the same mark, the
same type, the same grid - and the splash goes away the moment the console is
really there. The top bar is glass with a luminous edge, the viewport carries a
soft aura edge, and the brand mark glows.

**The panel that holds the work fits the row it is in.** A panel taller than its
row was cut at the top and at the bottom, and a heading cut in half reads as a
broken page. The panels now fit their row and scroll inside it, the page keeps
its height clear of the fixed command bar, and an empty state reads as a
sentence rather than as a warning box. Every control carries the same focus
ring, not only the buttons.

The layout review is now **110 checks** over five viewports in two modes and the
interaction review **24**, both against the real server and both green. What is
still the owner's is the part this machine cannot do: the real UI on the
owner's own screen, at 100, 125, 150 and 200 % display scaling, in a Windows
browser.
**Two more layout faults, found by looking at the screens rather than the code.**
The settings dialog sat at the same z-index as the fixed command bar and ignored its
height, so the last provider row was hidden behind the bar. The dialog is now above
the bar and the compact corner, keeps its height clear of both, and the interaction
review fails when it does not.

The three panels of the bottom row were at three different heights, because the
pinned control panel ignored the row it was in. The row now has a definite height,
the panels are all the same height, and the layout review fails when they are not.

The layout review is now **120 checks** over five viewports in two modes and the
interaction review **25**, both against the real server and both green.

## The voice agent speaks, and the console shows its system, 2026-12-07

**The voice agent.** Everything below it existed - the wake detector, the duplex
guard, the transcript, the plan, the transports, the reply-language policy. What
was missing was the turn: something that waits for the wake word, carries out
the task, and **speaks the answer** instead of only printing it. `VoiceAgent` does
that now, with two rules it keeps. A turn that did not wake is **not acted on** -
no plan, no task, no speech - and the agent says why. And it speaks **what
happened, not what it hoped**: a blocked task is not announced as done, and a
task whose effect is uncertain is not either - it says the effect may or may not
have happened and asks the owner to check. The spoken text is bounded, and the
reply language is the policy's decision. The offline speaker replays a recorded
answer and says in its own state that it is not a voice. `docs/VOICE_AGENT.md`.

**The system information and the weather are holographic now.** The CPU, the
memory and the disk carry a level bar in the layer's own colours, and the
weather panel is a readout with a glyph and the honest state: no source is
connected, so no forecast is shown, and it says what would change that.
## A screenshot the owner keeps, 2026-12-07

**There was no way to take one.** The screen adapter could capture a region and
the Windows adapter could capture a window, but neither was reachable: there was
no tool, no route and no command. The agent could not ask for a picture of the
screen, and the owner could not get one.

There is now a path, and it ends in a file the owner keeps:

* **`control.capture`** - a typed tool. It is a read: it needs an approved control
  session that covers the application, exactly like any other observation, so no
  unrelated window is ever photographed. The adapter writes the image into its
  own storage, because the adapter is what knows how to capture; the file is then
  moved into the owner's approved workspace, inside the permitted root, and the
  evidence row records its digest. **The owner never chooses a path** - the file
  is named and placed for them.
* **`POST /api/control/capture`** - the API route the HUD and the agent use. When
  the session's grant covers the capture the action is already approved, so the
  capture runs without a second question; when it does not, the task waits for
  the owner's approval like any other action.
* **`jarvis capture --app <id>`** - the command, so the owner can take one without
  the HUD at all.
* **The HUD** has a **Capture window** button beside the other control actions.

Four tests prove it against the simulator: the image is a real PNG, it lands in
the owner workspace, it is inside the permitted root, and a capture without a
session or of an application outside the session is refused.

The honest limit is unchanged: a capture proves the plumbing and the pixels. On
this machine the capture is a simulated picture, and a real one needs the
owner's Windows session - pywin32 and Pillow for the window capture, and mss for
the whole screen. **Windows.Graphics.Capture is still not implemented**, so a
fully covered window may come back black, and the capture says so.

## The voice console, 2026-12-07

**The agent could speak, and nobody could ask it to.** The voice package had a
wake detector, a planner, a policy for the reply language and a speaker, and the
`VoiceAgent` could carry one turn from the wake word to the spoken answer. But
there was no door: no command, no route, no panel. The owner could not ask for a
spoken turn without writing Python, and the HUD showed a dead "Mic: not
configured" button and nothing else.

The console is that door, and it is narrow on purpose:

* **`jarvis voice doctor`** prints the readiness of the voice stack - every
  provider with its credential presence, the owner switch, the cap and why it is
  blocked; every transport with its real state, its opened sessions and its live
  sessions; the device backend; and the wake phrases. It opens no socket and
  calls no vendor, because a check that can cost money is not a check.
* **`jarvis voice turn --text "..."`** runs one turn: the wake gate, the
  language detection, the plan, the task through the ordinary path, and the
  spoken answer.
* **`GET /api/voice/status` and `POST /api/voice/turn`** are the same two
  things for the HUD, behind the owner session and the CSRF header.
* **The HUD** has a **Voice** button that opens a panel above the command line,
  with the readiness, the turn and the answer. The dead microphone button stays
  where it was, because the microphone still is not configured.

Three rules the console keeps, and the tests hold each one:

* **The transcript is typed.** A typed turn never opens a microphone, so it never
  claims one: the report carries `transcript_source: typed`, the microphone
  backend reports no device, and the panel says "Microphone: not configured, so
  this turn is typed".
* **The speaker is a fixture.** A turn carries `speaker: fixture` and
  `audio_written: false`, and no audio is written anywhere. The panel says "No
  audio is produced here".
* **The task takes the ordinary path.** The goal goes to the orchestrator, so
  the policy gateway, the approval service, the broker and the audit log all
  apply. An action that needs an approval waits with its exact hash, and the
  agent says "I need your approval before I do that, so I stopped there." The
  console never approves for the owner.

The wake gate is the owner's, and the override is how it is proved rather than
assumed: the phrase in the text wakes it (`Hey Jarvis`, or `ஹே ஜார்விஸ்`, the
Tamil spelling matched as a whole string because a Tamil word ends in a combining
vowel sign), and `--wake always` and `--wake never` force the gate either way.
A turn without the wake phrase plans nothing, runs nothing and speaks nothing -
proved by a test that counts the tasks afterwards and expects zero.

Two real runs, with the mock planner and no provider: without the phrase the
turn was ignored, and with it the read-only action ran through the ordinary path
and the answer came from the task's own result - "Done. list the windows on this
machine is finished."

### What an adversarial review changed

An agent whose only job was to break this work found six real defects, and it was
right about every one of them. A turn the policy gateway blocked was reported as
`answered` and the command exited 0; the task's `error_detail` was computed and
then thrown away; the action's `error_detail` was a field that could never carry
anything; the panel said the readiness was "being read" after the read had
failed; the panel said the wake phrase was "heard" when there is no microphone;
and the test counts in the documents were stale. Two of the honesty problems
were worse than the rest: the HUD panel was marked **VERIFIED** on a stubbed
component test while the real-backend review contained no voice check at all,
and the approval rule was documented as "held by the tests" when no backend test
exercised it.

All of it is fixed, and each fix carries its own evidence:

* The turn report now separates **status** (what the agent did with the turn)
  from **outcome** (what happened to the task), and the command's exit code
  follows the task: 0 only when the task succeeded, 2 when the effect is
  uncertain, 1 otherwise. A blocked task is never a success.
* The report carries the task's error code and error detail, and the panel shows
  them.
* A voice turn whose action needs an approval now has a test that submits the
  goal, checks that the task waits for the owner's exact hash, and checks that
  **nothing was dispatched** - not even the read-only action of the same task.
* The **real-backend interaction review** now drives the voice panel: it opens
  it, sends a typed turn and checks the task status, the transcript source and
  the two honest statements on the screen. The run is in
  `docs/evidence/ui-review/voice-turn.png`.
* The panel says "the wake phrase was typed", not "was heard", because there is
  no microphone here; and it says the readiness could not be read when the read
  failed, instead of pretending it is still reading.

The screenshot also caught a layout defect a test never would have: inside the
voice strip the command row inherited a flex basis, which grew its *height* and
left a huge empty box where the input should be. The review script now drives
the panel, so the next person sees it.

Twenty-five new backend tests and six new HUD tests. The honest limit is
unchanged: no turn has ever been heard or spoken. The transcript is typed, the
speaker is a fixture, the microphone backend is absent, the acoustic wake
detector has no recorded template, and a live session still needs the owner's
credential, the owner's switch and a spending cap above zero.