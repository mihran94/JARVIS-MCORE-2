# Acceptance matrix | Master Blueprint v1.2 + Complete Execution Roadmap v1.3

**Date:** 2026-12-04. **Branch:** `dev/master-development`. **Commit:** see `docs/DEVELOPMENT_PROGRESS.md`.

States used here, and only these:

| State | Meaning |
|---|---|
| **VERIFIED** | Implemented **and** exercised by a passing test or a recorded run, on the platform named in the evidence. |
| **PARTIAL** | The engine exists and is tested, but a named part of the blueprint's acceptance condition is not met. The row says which. |
| **BLOCKED** | Cannot be progressed from this environment; the blocker is named and the owner action is stated. |
| **NOT TESTED** | Implemented but never exercised — typically a live path that no credential, device or owner action has reached. |

A mock, fixture or simulator pass is never a live integration. A skip is never a pass.

## Requirements

| ID | Capability | State | Evidence / what is missing |
|---|---|---|---|
| CORE-01 | Task orchestration | **VERIFIED** | Typed records, bounded steps, durable state. `tests/integration/test_orchestrator.py` |
| CORE-02 | Persistent queue and recovery | **VERIFIED** | QUEUED survives restart; in-flight becomes `NEEDS_RECONCILIATION` and is never re-dispatched. A real process killed with SIGKILL mid-effect is proved by `tests/integration/test_crash_recovery.py` |
| SEC-01 | Owner-controlled policy | **VERIFIED** | R0 allow, R1/R2 exact single-use approval, R3 denied. `tests/unit/test_policy.py`, `tests/security/test_asi_regressions.py` |
| SEC-02 | Emergency stop | **VERIFIED** | Blocks dispatch immediately, cancels eligible work, releases held input, reports in-flight. Proven from the HUD in `tests/e2e/test_hud_e2e.py`; 25 tasks cancelled in 58 ms in `tests/integration/test_performance.py` |
| FILE-01 | File workspace | **VERIFIED** | Fresh file, byte-verified read-back, checksum, exact path; traversal, overwrite and reparse points refused. `tests/security/test_workspace_escape.py` |
| UI-01 | M-CORE HUD | **PARTIAL** | The HUD is connected to the real backend and the evidence is measured rather than asserted: 56 unit and component tests, a layout review of **70 checks** over 5 viewports in 2 modes against the **real JARVIS server**, and an interaction review of **19 checks** against the same real server covering approval, denial, emergency stop in both modes, resume, cancel, restart recovery and Tamil/Tanglish/English/French content. **Missing:** the owner has not reviewed the real UI on their own screen, Windows display scaling at 100/125/150/200 % is **NOT RUN**, and the screens were rendered in a Linux browser, not in a Windows browser |
| UX-01 | Design system, compact corner and Mission Workspace | **PARTIAL** | One token inventory (`apps/hud/src/design/tokens.ts` with `tokens.css`), the stylesheet diffed against it by a test and 15 colour pairs measured against their WCAG 2.2 AA target by two independent implementations. The compact corner has an owner-selectable placement that is remembered and always re-derived from the current work area; the workspace and the corner share one task and session state. **Missing:** Windows display scaling, the owner's own screen review, and a Windows browser |
| UX-02 | Accurate states, approvals, interruption and recovery | **PARTIAL** | Verified against the real backend: an R1 action is offered for exact approval, the approval is accepted, bound to its action hash and consumed once, the approved action runs and is verified, a denial produces no effect, the emergency stop is reachable in both modes and refuses new work, execution resumes, and the durable state and the audit chain survive a backend restart. An approval request that has expired is refused by the HUD instead of being offered as a dead button, and a denial still works. **Missing:** stop speaking and interrupt, because no voice provider is configured - the controls say so instead of pretending |
| INT-01 | A natural goal becomes a typed plan | **NOT TESTED** | The deterministic mock planner produces typed plans and the whole approve/run/verify path is proven against it. **Missing:** no authorised provider, so no real inference, no paraphrase suite and no held-out evaluation |
| MIS-01 | Durable mission checkpoints and a safe resume | **PARTIAL** | The task, its plan version, its actions, its approvals and its audit trail survive a restart of the real backend, and the chain reports no break. **Missing:** an uncertain-effect reconciliation for a real external effect, and no restart while an action is dispatched |
| **VOI-01** | Live multilingual voice | **PARTIAL** | The credential entry path exists and is tested, `docs/LIVE_PROVIDER_SETUP.md` states the supported options and the cost-cap decision, and `docs/LANGUAGE_POLICY.md` sets the reply-language rules with Gemini Live as the primary provider. The decision logic is measured on a 120-utterance text corpus: **99.2 %** reply-language accuracy and **99.2 %** voice-to-task intent accuracy, 0 failures. **Missing:** no provider, no cap and no authorisation, so no live session, no real speech, no barge-in and no live latency | Voice architecture + transports exist and are fixture-tested (282 tests): 5 provider adapters, recorded selection, streaming, wake word, VAD, barge-in, mute that provably stops capture, device recovery, echo/noise modes, four-language detection, context, voice-to-task planning, resilience, spend caps, Gemini Live transport, microphone backend. **Missing:** no credential, no authorisation flag and no transport wired, so no live session; the real `websockets` client and `sounddevice` are absent here; Tamil/Tanglish/French acceptance needs the owner's speech |
| **WIN-01** | Windows operator | **PARTIAL** | Real system statistics; the control engine exists. **Missing:** an owner-observed live desktop workflow, additionally blocked by `mfc140u.dll` (see `docs/CTRL01_MFC140U_DIAGNOSIS.md`) |
| **CTRL-01** | Universal app and browser control | **PARTIAL** | Typed tools, scoped sessions, exclusive lease, target/process/window/DPI/focus/freshness verification, owner takeover, emergency release; **plus** the restricted command broker, verified downloads, Chrome/Edge/Firefox engine selection and an evidence-backed compatibility matrix (126 new tests). **Missing:** an owner-observed mouse-and-keyboard workflow and one authorised real browser submission; `EXERCISED_APPS` is empty so no application is reported `supported` |
| **BROW-01** | Authorized browser task | **PARTIAL** | Playwright DOM adapter, origin allow-list, engine selection. **Missing:** one real site workflow with explicit approval |
| **MEM-01** | Owner memory | **PARTIAL** | Short/long-term, preference, episodic, task and workflow memory; document KB with deterministic retrieval; review/correct/delete/export with index-entry removal; quarantine + provenance. **Connected to the planner** through trusted preferences only. **Missing:** free-text facts and documents are retrievable but not injected into a plan |
| **MCP-01** | Tool integration | **PARTIAL** | Trusted host: allow-list, owner enablement, JSON-RPC over stdio proved against a real subprocess server, schema validation, credential-argument refusal, R3 denial, a decision object per call. **Missing:** the registry starts empty, so no third-party server has been accepted |
| **PA-01** | Personal assistant | **PARTIAL** | Durable scheduler with at-most-once delivery across restart, alarms/reminders/notifications/appointment/deadline/departure kinds, morning briefing; real Google OAuth (PKCE, loopback, minimum scopes, `gmail.compose` only) and Calendar/Tasks/Drive/Gmail/weather/news transports. **Missing:** no Google account, OAuth grant or feed has ever been contacted; departure reminders report `unavailable` |
| **DEV-01** | Developer studio | **PARTIAL** | Isolated non-`main` branch, tests through the fail-closed sandbox, secret scan, dependency/licence delta, rollback plan; never merges, pushes or activates. **Missing:** no authorised provider, so no real change has been prepared from a real AI response |
| **DEV-SELF-01** | Autonomous self-development | **PARTIAL** | Gap detection cross-checked against the filesystem, prompt minimisation, provider adapters, response sanitisation, isolated worktree, bounded retry, review bundle, value-based gap selection, independent reviewer. **Missing:** one authorised real AI request. The Windows AppContainer backend now demonstrates every isolation property on a disposable hosted Windows runner, so generated code runs inside the sandbox there |
| **CRE-01** | Creative studio | **PARTIAL** | Prompt engine, script/storyboard, consistency, camera/lighting/composition, image/video/voice/music/SFX transports, subtitles, thumbnails, artifact verification, copyright checks, and a **real verified FFmpeg `.mp4`** (encoded and probed here). **Missing:** no live generation provider; cost figures are placeholders |
| **YT-01** | YouTube workflow | **PARTIAL** | Durable ten-stage workflow to owner approval, quality verification, single-use publish token, private-only visibility, read-only analytics, official Data API transport. **Missing:** no upload transport credential and no authorised API token, so no upload and no analytics |
| **OFF-01** | Offline fallback | **PARTIAL** | Hardware detection with honest `Unavailable` facts, Lite/Hybrid/Ultra budgets, offline command registry, loopback-only local model adapter. **Missing:** no local model runtime here; Windows audio enumeration cannot run on Linux |
| **MOB-01** | Phone companion | **PARTIAL** | Pairing, short-lived credentials, durable revocation, scoped approvals, remote task status, and a 9-route API surface with HMAC-signed single-use state changes and a loopback-only bind policy. **Missing:** no device has been paired; no packaging; bind authorisation has no UI entry point |
| **EXT-01** | Business, smart home, market research | **PARTIAL** | Office assistant, financial research, clearly labelled paper-trading simulation, multi-agent orchestration behind one gateway with agent requests routed into the typed broker. **Missing:** no live broker path exists at all (by design); smart-home control is deliberately not implemented |

## Foundation and security (roadmap Phase 0/7 items)

| Item | State | Evidence |
|---|---|---|
| Python dependency lockfile | **VERIFIED** | `requirements.lock` + `requirements-dev.lock`, installed with `--require-hashes`; the build machine installs from it successfully |
| SBOM | **VERIFIED** | `docs/SBOM.cdx.json`, deterministic, `--check` passes (28 components) |
| Secret scan of tree **and** history | **VERIFIED** | `scripts/secret_scan.py`: 447 files scanned, 0 findings in the tree and in every line ever added |
| Dependency security and licence checks | **VERIFIED** | `scripts/dependency_audit.py`: no denied licence; `pip-audit` found no known vulnerability in the pinned set |
| Immutable CI action pinning | **BLOCKED** | Prepared and verified in `ci/ci.yml` + `ci/ci-workflow.patch`; the connected GitHub identity has no `workflows` scope (`403 Resource not accessible by integration`). **Owner action:** apply the patch or grant `Workflows: write` |
| Database backup, restore and retention | **VERIFIED** | `src/jarvis/storage/backup.py`, CLI-wired, 21 tests |
| Crash recovery | **VERIFIED** | Real SIGKILL recovery test |
| Playwright HUD end-to-end | **VERIFIED** | 6 tests against a real server and browser |
| HUD layout review against the real backend | **VERIFIED** | `scripts/hud_ui_review.py`: 70 checks over 5 viewports in 2 modes, 0 failures. It covers overflow, clipping, the emergency stop, the command input, script errors and **elements that escape their panel**. `docs/evidence/ui-review/ui-review.md` |
| HUD interaction review against the real backend | **VERIFIED** | `scripts/hud_interaction_review.py`: 19 checks covering approval, denial, emergency stop in both modes, resume, cancel, restart recovery and multilingual content, 0 failures. `docs/evidence/ui-review/interaction-review.md` |
| HUD disconnect and reconnect | **VERIFIED** | While the backend is unreachable the HUD reports the state as disconnected and shows no invented measurement; when the backend returns, the safety-net poll restores the real values. `apps/hud/src/__tests__/App.test.tsx` |
| Long multilingual content | **VERIFIED** | A Tamil, Tanglish, French and Arabic goal of several hundred characters renders whole in the queue, and a 30-task queue renders every entry. Component tests plus a real-browser measurement in `scripts/hud_interaction_review.py` |
| Guided local credential entry | **VERIFIED** | `jarvis credential set <provider>` reads the value with echo disabled, refuses an empty one and an unknown provider, and writes it to an owner-private file with mode 0600; `status` reports booleans and creates nothing, and no output ever contains the value. 8 store tests and 3 CLI tests |
| Owner Windows acceptance steps | **PREPARED** | `docs/WINDOWS_ACCEPTANCE_STEPS.md` is an ordered runbook: HUD display scaling first, then the microphone, then scoped desktop control, then one browser workflow. Each step names its exact command, its pass condition and what to send back. The checks themselves are **NOT RUN**: they need the owner's own screen, audio hardware and applications |
| Reply-language policy | **VERIFIED** | `src/jarvis/voice/policy.py`: Tamil for Tamil, Tanglish and mixed speech, the owner's language otherwise, per turn, with the conversation context only for short utterances, names and technical vocabulary, and a clarification when uncertain recognition meets a consequential action. 19 policy tests. The HUD labels stay in English | 15 colour pairs measured against their WCAG 2.2 AA target by two independent implementations (`apps/hud/src/design/tokens.ts`, `tests/security/test_hud_design_tokens.py`) |
| OWASP agentic regression coverage | **VERIFIED** | `tests/security/test_asi_regressions.py` plus the new refusal suites |
| OS isolation for generated code | **VERIFIED** | The Linux backend proves filesystem, network, process, credential and resource isolation at run time. The Windows AppContainer backend now **demonstrates every property on a real disposable Windows runner** (`windows-latest`, Python 3.12 and 3.13): the probe reports filesystem, network, process, credential and resource isolation, an allowlisted `python -m pytest` run exits zero inside the sandbox, and the result file it wrote is read back by the owner. The sandbox is built inside the container's own package folder, so no access-control list the host owns is ever rewritten; the contract still holds, because verified implies every property demonstrated and anything else is a reason, the evidence and a refusal. Run `47503785999` |
| Windows CI | **VERIFIED** | Both hosted Windows legs are green: **1997 passed, 24 skipped, 0 failed** on Python 3.12 and on Python 3.13. The Ubuntu legs, the HUD job and the secret scan are green too. Run `47503785999` |

## Not tested anywhere

* Any live AI provider, in any modality.
* Any Google, weather, news, creative or YouTube network call.
* A real microphone, speaker, camera or desktop input device.
* A paired phone.
* Soak, performance and language-accuracy measurements on the owner's hardware.
* Windows display scaling at 100 %, 125 %, 150 % and 200 %. The browser emulation in the
  review sheet is labelled as emulation and is not the same thing.
* The HUD rendered in a Windows browser, on the owner's own screen.
* A Windows host that is **not** a disposable GitHub-hosted runner. The probe demonstrates
  every property there and refuses everywhere else, which is the designed behaviour.

## Owner-only actions, in roadmap order

1. **Authorise exactly one live provider and a monthly spending cap**, then enter the credential locally with `jarvis credential set <provider>`. The options and their setup are in `docs/LIVE_PROVIDER_SETUP.md`. Nothing is submitted to a provider until both the credential and the authorisation flag are present.
2. *(optional)* Review `ci/ci-workflow.patch` for the fuller hardened workflow. The current workflow explicitly installs `tzdata`; this alone does not establish that Windows CI passed.
3. Authorise exactly one AI/voice provider with a spending cap; the credential is entered locally, never in chat, source, a URL or a log.
4. Approve installing the Visual C++ redistributable **with the MFC component** from Microsoft, if live desktop control is wanted (`docs/CTRL01_MFC140U_DIAGNOSIS.md`).
5. Run the four-language voice acceptance, the scoped desktop workflow and one browser workflow.
6. Review the HUD on the owner's own Windows screen, at 100 %, 125 %, 150 % and 200 % scaling. The browser emulation in the review sheet is not the same evidence.
7. Configure Google Cloud OAuth, then approve a private YouTube upload separately.
8. Authorise the Windows PC update (`docs/PC_UPDATE_PREPARATION.md`).
9. Choose a `LICENSE`.
