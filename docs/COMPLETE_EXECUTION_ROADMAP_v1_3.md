# JARVIS M-CORE 2.0 | Complete local execution roadmap v1.3

**Date:** 2026-12-04  
**Scope:** New standalone Windows project, local-first.  
**Baseline:** Master Blueprint v1.2 (Self-Development + Universal Computer Control), historical Foundation Starter 0.1.0, and reported Phase 1 implementation.  
**Status:** Engineering roadmap and acceptance plan prepared; portable baseline independently reverified. This is not a finished application or a Windows acceptance certificate.

## 1. How to use this document

This is an additive engineering runbook for the existing new M-CORE 2.0 project, not a replacement source package. MiniMax has already received the earlier starter and blueprint. Do not re-extract the original package over an existing directory, reset work, create another project, or modify the original JARVIS-AI project. Reconcile this roadmap against the current local source tree and evidence before changing code. Keep the existing Master Blueprint as the product contract; this document expands its tasks, acceptance conditions, and handoff for local development.

- Working directory: existing approved `%USERPROFILE%\Projects\JARVIS-MCORE-2` (or the actual location already used by MiniMax; do not move it blindly).
- Runtime data: a dedicated private per-user directory, separate from the original JARVIS and from source control; isolated temporary roots for automated tests.
- Interface: English. Conversation: Tamil, Tanglish, English and French. Voice-first; authorized mouse and keyboard automation is now explicitly permitted. Prefer reliable APIs, DOM and semantic UIA; screen-guided physical input is an approved fallback under the CTRL-01 policy. Unsupported applications must be reported honestly.
- Startup: Windows CMD, no EXE, APK, installer, elevated service, automatic startup changes or unapproved installation. The owner authorized the new public source-only repository `mihran94/JARVIS-MCORE-2`. Verify the actual remote and baseline before pushing; work on `dev/master-development`, preserve main and never merge without approval.
- No new PC or subscriptions required for Phase 0/1; start with existing hardware and mock mode. Never assume a ChatGPT/Gemini subscription includes API access. Do not submit a real provider request without credentials provisioned locally and an approved scope/budget.
- Do not use the user's old JARVIS data, secrets, repository, or files as a test environment. Do not change any PC settings outside the approved new project scope.

## 2. Verified baseline and open blockers

The following was independently reproduced from the supplied v1.1 archive in an isolated Linux environment on 2026-12-04. These results refer to the archive, not the current MiniMax working copy.

| Check | Result | Evidence |
|---|---|---|
| v1.1 archive source manifest | PASS | 18 listed entries verified with `sha256sum -c docs/SOURCE_MANIFEST.sha256` |
| Existing automated tests | PASS | `python -m pytest -q -p no:cacheprovider`: 15 passed in 0.79s; 0 failed, 0 skipped; Python 3.13.5 |
| Read-only doctor | PASS | Separate CLI process returned mock status and did not create its data root |
| System report workflow | PASS | Separate CLI processes planned, rejected unapproved execution, approved exact hash, executed, verified file SHA-256, reopened completed state, blocked replay |
| Denial | PASS | Rejected execution after denial; proposed file absent |
| Stop/resume | PASS | Rejected approval while stopped and did not resurrect cancelled task after resume |
| Windows/CMD, audio, UIA, provider, OAuth | NOT RUN | No access to owner's actual Windows session or MiniMax working copy |

Archive SHA-256: `bdba6d26a893ce8532847202aa65f65f3796539b10dc6f43b6610cdbb8dba710`.

Historical starter limitations: fixed system-report CLI only; no authenticated API/HUD, live inference, full device probe, general agent planning, memory, browser/UIA, or advanced integrations. Local OS user and private data directory are trusted; SQLite/audit are not tamper-proof; path validation is not a race-proof sandbox; stop is cooperative and cannot undo already completed effects. No whole P0 release gate has passed. The owner PC specs, credentials, subscription/API entitlements, dependency availability, voice quality and current local changes are unknown. Treat the starter as a narrow proof of concept, not the current MiniMax tree. The later Phase 1 README reports 263 backend and 25 HUD tests and secure core/HUD implementation; the screenshot reports a clean local commit `5bf588e` with 109 files. These are reported, not independently verified; reconcile actual source, CI, Windows evidence and remote before marking gates complete.

## 3. Full roadmap and completion register

Status vocabulary: `PREPARED` = planning or reference artifact exists; `PARTIAL` = some implementation/evidence exists; `PENDING` = no implementation evidence; `BLOCKED` = a required dependency/approval is missing; `VERIFIED` = named acceptance tests passed on the required environment. A mock pass is never a live pass. Use `DEFERRED` for an explicitly owner-approved optional item that is not shipped. Unknown current PC work must be reconciled, not guessed.

| Milestone | Phase | Planning status | Engineering status from available evidence | Required output |
|---|---|---|---|---|
| R01 Research / 21 owner references | Preflight | PREPARED | Reference register exists; full-text access not established | Source and license register; consult primary docs before integration |
| R02 PC & software configuration | 0 | PREPARED | PARTIAL; generic profile/CLI probe | Actual hardware/tool inventory and approved dependency plan |
| R03 Master Blueprint | Preflight | PREPARED | v1.2 revised; v1.3 runbook supplements it | Versioned product contract and acceptance IDs |
| R04 Foundation starter | 0 | PREPARED | PARTIAL; 15 Linux tests passed | Verified Windows baseline and recovery evidence |
| R05 MiniMax local setup | 0 | PREPARED | UNKNOWN until MiniMax report | Reconciled local tree, baseline hash, Windows test log |
| R06 Secure core development | 1 | PREPARED | PARTIAL; fixed CLI only | Typed policy/broker, durable queue, authenticated loopback API |
| R07 Professional animated HUD | 1 | PREPARED | PENDING | English HUD connected to real backend events |
| R08 Intelligence & live voice | 1-2 | PREPARED | PENDING | Provider router, planning and real four-language voice |
| R09 Windows & browser automation | 3 | PREPARED | PARTIAL; local stats/file CLI only | Verified semantic and mouse/keyboard/vision desktop and authorized browser workflows |
| R10 Memory, MCP & personal assistant | 4 | PREPARED | PENDING | Controlled memory, trusted tools, reminders, Google integration |
| R11 Developer & creative studio | 5 | PREPARED | PENDING | Local coding workflow, image/audio/video artifact pipeline |
| R12 YouTube automation | 5 | PREPARED | PENDING | Original media and metadata, separately approved private upload |
| R13 Mobile & offline AI | 6 | PREPARED | PENDING | Paired device/revocation, measured offline operation |
| R14 Security & performance tests | 0-7 | PREPARED | PARTIAL; narrow starter tests | Regression suite, threat controls, resource and soak evidence |
| R15 Windows live acceptance | 7 | PREPARED | NOT RUN | Owner-observed acceptance, exact test evidence and sign-off |
| R16 GitHub source sync and CI | 8 / early baseline | PREPARED | Authorized; remote/push unverified | Secret-free public source, actual CI; no unapproved main merge |
| R17 Universal Computer Control | 3 | PREPARED | PENDING / unverified | CTRL-01 real mouse/keyboard control, scoped app inventory, emergency takeover |
| R18 Autonomous Self-Development | 5 | PREPARED | PENDING / unverified | DEV-SELF-01 real AI-to-patch-to-test workflow, isolated workspace and owner review |

All 18 milestones have an execution plan. The table does not mark unimplemented milestones complete. Phase 0 is the first mandatory gate; no phase may expand into external or sensitive actions before its prerequisite and approval are met.

## 4. Phase 0 - local reconciliation and foundation

**Dependencies:** supplied starter/blueprint, current local project, existing Windows account. No paid APIs.

| Task ID | Implement or verify | Acceptance evidence |
|---|---|---|
| F0-01 | Locate existing new project, compare its source to starter, preserve work; snapshot approved source only | Canonical project path, local revision or SHA-256 manifest, changed-file inventory; no old project path touched |
| F0-02 | Read-only inventory: CPU architecture/cores, physical RAM, GPU/VRAM/driver if available, disk, OS/build, audio devices and Python/Node/Git/tool availability | Actual values or explicit unavailable; report does not include credentials, serial numbers or unnecessary identifiers |
| F0-03 | Check launch script and runtime data path; choose measured Lite/Hybrid/Ultra candidate; dependency/license plan with pinned compatible versions | Doctor does not install or create runtime state; separate data and source directories; owner approves missing packages before installation |
| F0-04 | Run baseline tests on isolated data; inspect any source divergence rather than replacing it | Exact command, Windows/Python versions, pass/fail/skip and full sanitized output; fix reproducible failures and rerun |
| F0-05 | Execute bounded system report using actual CMD commands in README | Exact proposal/approval, fresh output file and independently recomputed SHA-256; read actual CPU/RAM fields or honest unavailable |
| F0-06 | Verify denied, expired, wrong-hash, duplicate, existing-file, traversal and stop/resume behavior; restart test | No unapproved write or repeated effect; uncertain running action is not automatically replayed |
| F0-07 | Record threat model, requirements matrix, local baseline manifest, test evidence, known issues and recovery steps | Reviewed status and blockers; no unapproved dependency install, old project change, unapproved remote action or secrets |

**Gate G0:** repeat the existing 15-test suite (or report current expanded count), demonstrate real Windows CLI behavior, preserve existing work, and document dependencies. Owner/engineering review of evidence before Phase 1. Do not assume Linux pass establishes Windows compatibility.

## 5. Phase 1 - secure core, intelligence foundation and professional HUD

**Dependencies:** G0, approved local development dependencies. Keep external action adapters disabled and use deterministic mock provider.

| Task ID | Implement or verify | Acceptance evidence |
|---|---|---|
| F1-01 | Refactor within existing project toward modular Python core; versioned typed task/action/approval/evidence schemas and SQLite migrations | Migration from starter test data, idempotent restart, invalid schema rejection, local compatibility |
| F1-02 | Durable state machine, bounded planner, action queue, single execution lease, timeout/retry budgets, cancellation and uncertain-state reconciliation | Legal transitions; concurrent claim/replay/expiry tests; restart cannot duplicate a side effect |
| F1-03 | Central tool broker and risk/permission policy; exact destination/arguments approval, expiration, consumed nonce, authenticated owner identity and revocation | No model self-approval; wrong owner/hash/scope, forged/expired approval and unregistered tool fail closed |
| F1-04 | Loopback-only authenticated API and event stream; origin/session/CSRF checks, secret redaction, bounded inputs, owner-only resume | Unauthorized HTTP/WebSocket and cross-session operations rejected; no LAN/public bind; frontend cannot bypass policy |
| F1-05 | Evidence verifier for real local system stats and fresh workspace files; Windows path/ACL/reparse-point checks, size limits and no overwrites | Fresh artifact verified by type/length/checksum; traversal, links, collision and unapproved destination rejected; residual TOCTOU limitations documented |
| F1-06 | Deterministic mock provider and typed provider contract; capability/cost/privacy-aware router, prompt/context assembler, structured action proposals; bounded single planner before multi-agent | Mock label explicit; no network calls; provider failure, malformed proposals, excessive tool budget and prompt injection tests |
| F1-07 | React/TypeScript HUD connected to backend health/events; command input, safe file staging and settings | Live counters and state changes; empty/not configured panels honest; frontend unit/type tests and fixture E2E |
| F1-08 | Emergency controls, diagnostic/audit events, local credential-store interface, resource profile policy, data migration and recovery | Stop prevents new dispatch; cancelled approvals not restored; no plaintext secrets; audit events correlate tasks/actions and report uncertainty |
| F1-09 | Full mock demo from CMD (launch, plan, exact approval, execute, verify, deny, restart and stop) | Working local application, real generated report, screenshots/recorded evidence; no simulated AI represented as real |

### HUD acceptance specification

Use the agreed dark M-CORE visual language without sacrificing readability. Do not fabricate telemetry to fill a panel.

| Area | Required behavior |
|---|---|
| Header | JARVIS M-CORE 2.0 name, local date/time/year, connection and actual selected provider (Gemini Live only when connected) |
| Left | System CPU/RAM/GPU when available, resource profile, provider health, task queue and memory status |
| Center | Animated core states Idle, Listening, Thinking, Speaking, Working, Paused and Disconnected; actual state transitions; reduced-motion mode |
| Right | News/weather, communications, agent activity, approvals and security; label missing integrations Not configured |
| Bottom | File/folder staging, command/question input, mic status/mute, interrupt, emergency stop and settings |
| Layout | Fullscreen and compact modes, 1080p and smaller screens; accessible controls and clear focus; no mandatory manual keyboard/mouse for normal voice operations after Phase 2 |
| Verification | Each panel has loading/error/offline/empty states; real task counters update and stop state remains visible; no automatic upload of staged files |

**Gate G1:** mock-mode end-to-end passes; policy, path and replay tests pass; restart/stop and actual HUD events demonstrated; API access denied outside authorized scope. Do not begin real voice until this gate passes. The provider and agent abstractions are implemented first; multi-agent execution remains limited until its value and security are verified.

## 6. Phase 2 - real intelligence and live voice

**Dependencies:** G1, approved first provider (Gemini Live candidate), secure local credential setup, approved request budget, actual Windows audio hardware. Verify SDK/model support and cost from official docs at implementation time.

| Task ID | Implement or verify | Acceptance evidence |
|---|---|---|
| F2-01 | First live provider adapter with streaming events, timeouts, capability detection, usage tracking, redacted errors and disconnect handling | Actual provider/model and authorized request evidence; mock and live labels distinct; unsupported account/region reported |
| F2-02 | Audio capture/playback, local VAD/wake word where feasible, mic device selection, mute, echo/noise handling and bounded audio buffers | Visible mic state; mute stops capture; device loss/reconnect tested; no default raw recordings |
| F2-03 | Streaming dialogue, context window and language selection, barge-in and conversation interruption | Actual four-language replies; distinguish interrupt speech, cancel task and stop all; no continuing unwanted audio |
| F2-04 | Bridge speech to typed action planner; spoken review of exact effects; authenticated separate confirmation for high-impact actions | Voice can plan/read/approve only scoped operations; spoofed voice alone cannot authorize sensitive actions |
| F2-05 | Provider budget/fallback policy, session recovery, task progress while speaking and no duplicate external requests | Budget exhaustion and network failure fail safely; no silent cross-provider data transfer |
| F2-06 | Evaluate 10 representative commands in each of Tamil, Tanglish, English and French with owner speech | Report intent success and failures separately per language; provisional target >=90% intent success; zero unauthorized effects |
| F2-07 | Benchmark first audible response and interruption on actual hardware/network | Report p50/p95; proposed cloud targets first audio p50 <=1.5s, p95 <=3s, barge-in p95 <=500ms; record misses without claiming targets met |

**Gate G2:** actual authorized voice round-trip and task workflow verified on Windows; privacy, mute, stop, permission and reconnect tests pass; language/latency evidence collected. An unsupported or untested provider is not complete.

## 7. Phase 3 - Windows operator and browser agent

**Dependencies:** G1, G2 for voice acceptance, approved application allowlist, isolated Windows/browser test fixtures, approved browser session. Prefer direct application API, UIA and DOM; implement scoped keyboard/mouse/vision control under CTRL-01.

| Task ID | Implement or verify | Acceptance evidence |
|---|---|---|
| F3-01 | Windows stats adapter, allowlisted app launcher, semantic UIA query/invoke/set-value for supported apps | Actual app and control state verified; unsupported/locked/elevated windows safely rejected; semantic and scoped input methods recorded |
| F3-02 | Workspace file operations and narrowly typed subprocess tools; allowlisted executable/args/cwd/timeouts; one desktop action lease | Safe file creation/read; paths and arguments rejected when out of scope; no arbitrary shell, destructive write or privilege bypass |
| F3-03 | Browser adapter with isolated context, explicit allowed origins, fixture pages and result detection | Fixture navigation, exact preview and one approved submission; redirect to unapproved origin blocked |
| F3-04 | Download staging to exact approved fresh destination; content-type, size, path and checksum verification | Valid fixture download; wrong MIME/extension, overwrite, path escape and false success rejected |
| F3-05 | One supported real browser workflow with owner login and explicit approval | Exact destination/prompt, one submission, genuine result, verified artifact if requested; no MFA/CAPTCHA bypass or unsupported consumer site automation |
| F3-06 | Cancel, timeouts, failure recovery, read-only screen assistance with scoped consent and Windows test harness | No repeat after uncertain external effect; no hidden screenshots; approved test apps only; document limits of Windows Agent Arena if used |
| F3-07 | Universal control inventory, typed mouse/keyboard/clipboard/window tools and local screen/OCR adapter; app/origin/session allowlists | Actual text editor input and save, scroll, drag/drop, shortcut, clipboard operation and verified result; no unauthorized target |
| F3-08 | Exclusive desktop lease, focus/PID/geometry/DPI checks, fresh observation, step/time limits, manual takeover and emergency stop | Wrong focus, stale screen, owner interaction, locked/elevated desktop, injected on-screen instruction and unapproved target blocked; keys/buttons released on stop |
| F3-09 | Browser and IDE adapters (Chrome/Edge/Firefox, VS Code/Antigravity where installed); app compatibility matrix, HUD control panel | Safe browser fixture using keyboard/mouse, one permitted real browser workflow, approved IDE edit and verification; per-app actual capability status and redacted evidence |

**Gate G3:** actual semantic Windows task, CTRL-01 keyboard/mouse workflow and one authorized browser workflow completed with verification, cancellation/focus/override tests and owner acceptance. Unsupported sites/apps remain disabled, not fake successes.

## 8. Phase 4 - memory, MCP and proactive personal assistant

**Dependencies:** G1/G3 as relevant, encrypted local credential storage, scoped Google OAuth only when authorized. Never expose OAuth credentials in logs or source.

| Task ID | Implement or verify | Acceptance evidence |
|---|---|---|
| F4-01 | Session context, owner-reviewed durable preferences, task/workflow history, provenance and retention; SQLite retrieval first | Retrieval relevant and scoped; owner can inspect/correct/export/delete; index entries deleted; backup retention disclosed |
| F4-02 | Document staging, consent, bounded parsing/retrieval, source references, malicious-content isolation and feedback workflow | Uploaded data cannot change permissions or silently become instructions; no automatic fine-tuning/self-modification; poison and stale-memory tests |
| F4-03 | MCP trusted server registry, explicit installation/enablement, version pinning, schema validation, scopes and brokered calls | Approved test server works; unknown server/tool, token forwarding, malicious tool description and unapproved effects blocked |
| F4-04 | Local durable scheduler, timezone/DST, dedupe, missed-event and restart handling; alarms/reminders/morning briefing | Reminder delivered once across restart; test timezone/DST edge cases and owner cancellation |
| F4-05 | Google Calendar and Tasks read-first integration; authorized read-only briefing and upcoming appointment/deadline notifications | Scoped OAuth, actual authorized data, revoked/expired token handling; no invented schedule |
| F4-06 | Gmail drafts and separately approved send, calendar edits separately confirmed; other Google services only after scoped approval | Correct destination/content preview; reject forged or expired confirmation; no duplicate send; revocation blocks future access |
| F4-07 | Provenance-aware research, news/weather and optional departure-alert adapter | Timestamp/source freshness and uncertainty shown; unsupported location or travel data disclosed; no location collection without consent |

**Gate G4:** memory controls, poisoning tests, MCP registry enforcement, backup/restore and scheduling dedupe pass. Each live Google capability has independent scope and proof; an unconnected service stays Not configured. Do not block core release on unapproved optional Google services.

## 9. Phase 5 - Developer Studio, Creative Studio and YouTube

**Dependencies:** secure broker, verification, scoped workspace, provider/cost approvals, required media dependencies approved. Use isolated local development workspaces and the authorized new remote only; consequential pushes and merges remain separately controlled.

| Task ID | Implement or verify | Acceptance evidence |
|---|---|---|
| F5-01 | Developer task intake, repository inspection, bounded plan, patch preview, approved local branch/snapshot and isolated test runner | Non-main/isolated work; reproducible diff and tests, rollback instructions; old JARVIS untouched; no unapproved install or remote push |
| F5-02 | Optional Codex or other coding adapter; local tool execution sandbox, structured result review and source/license checks | Actual authorized adapter test or explicit disabled state; untrusted generated commands/code cannot bypass broker |
| F5-03 | Creative project manifest, original script/storyboard and structured image/video/audio prompts; cinematic camera, lighting, duration, ratio, character/asset consistency settings | Owner reviewable scene plan, original content and asset provenance; no copied protected book prompts or unlicensed media |
| F5-04 | Image/audio/video generation adapters, selection by capability and approved budget; local FFmpeg composition, subtitles, audio sync and output validation | For each enabled adapter, genuine artifact path and format/size/checksum; video duration/frame size and audio metadata verified; failures disclosed |
| F5-05 | YouTube research/script/voice/video/thumbnail/title/description workflow; copyright/quality/disclosure review | Original artifact bundle and metadata, source/licensing and approvals; no engagement manipulation or copied content |
| F5-06 | Optional YouTube official API private upload and analytics read-only; publication/scheduling requires separate approval | Owner-approved private upload and returned video ID/visibility verified; no publish by default; no real calls until credentials and budget are authorized |
| F5-07 | DEV-SELF-01 source/blueprint gap detection, bounded task selection and automatic provider-specific prompt planning | Low-risk requirement traced to source/test; scope and budget enforced; old repo and private data excluded |
| F5-08 | Authorized ChatGPT/Gemini/MiniMax/Codex adapters, response capture, structured patch extraction, provenance and optional second reviewer | One actual approved AI request and response; malicious output, quota, provider failure and data disclosure rejected; no unsupported UI automation |
| F5-09 | Per-task isolated development worktree, safe file/IDE edit, sandboxed test runner, bounded debug/retry cycle | Real patch and tests; no active runtime or policy writes, no secrets or unbounded execution; failed checks reported |
| F5-10 | Diff/commit or draft PR preparation under policy, scan, rollback plan and owner approval; Self-Development HUD events | Reviewable diff and actual test logs, deny/stop/rollback tested, no self-activation or main merge, real progress only |

**Gate G5:** approved developer task and DEV-SELF-01 live AI-to-patch workflow produce a reviewable diff with actual tests; each enabled creative adapter produces and verifies a real artifact; YouTube optional live integration separately accepted. Missing access does not justify simulated success. Local video editing is not the same as AI video generation; keep their statuses separate.

## 10. Phase 6 - mobile, offline and optional extensions

**Dependencies:** G1, security review, measured available resources, explicit opt-in for each optional service.

| Task ID | Implement or verify | Acceptance evidence |
|---|---|---|
| F6-01 | Read-only hardware probe and conservative Lite/Hybrid/Ultra resource policy; model capability check and local offline fallback | On actual PC, documented memory/storage/load; cloud core on Lite target; no automatic model download or GPU claims |
| F6-02 | Optional local LLM/voice behind same provider/policy contracts; approved model download and limits | Internet disconnected test for local supported tasks; model/version/size and actual latency; degraded mode if unsupported |
| F6-03 | Mobile companion prototype via reviewed secure transport, explicit pairing, short-lived credentials and revocation; no APK packaging yet | Authorized device can see task state/send permitted request; revoked/unpaired device denied; no public/LAN exposure without approval |
| F6-04 | Business/office helpers, file workflows, optional smart-home read-only, market research and paper-trading simulation | Separate scopes and test datasets; clear research/simulation labels; no real-money trading, payments or unapproved device commands |
| F6-05 | Bounded multi-agent collaboration for independent read-only work, shared resource leases and central tool broker | Compare one-planner vs multi-agent quality/cost; all side effects still centrally approved; no agent-to-agent approval or unbounded spawning |

**Gate G6:** measured, opt-in acceptance for enabled extensions. Owner may explicitly defer unsupported optional features. No claim of full offline, mobile or smart-home support without evidence.

## 11. Phase 7 - security, reliability, performance and release acceptance

**Dependencies:** required earlier gates; optional features clearly enabled/disabled/deferred. Use local testing on Windows, not the owner's sensitive files.

| Task ID | Implement or verify | Acceptance evidence |
|---|---|---|
| F7-01 | Complete OWASP agentic risk regression suite; threat model update; dependency/license/SBOM and secret scan | No unresolved release-blocking finding; exact scan tools/results, false positives triaged; do not claim certification |
| F7-02 | End-to-end test matrix on real Windows, portable unit/integration suite, frontend tests, browser fixtures, actual voice/app acceptance | Exact commands, source revision, OS, profile, provider/model, results and skip reasons; required failures block release |
| F7-03 | Recovery tests: power/process interruption, queue reconciliation, database backup/restore, offline/provider timeouts, idempotent scheduler | Restored data and expected state verified; no blind retries, duplicate external effects or lost durable tasks |
| F7-04 | Performance/soak: actual CPU/RAM/GPU if available, storage growth, UI response, voice latency, cancellation, budget and resource caps | Two-hour controlled soak then longer release soak as appropriate; measured profile-specific evidence, no runaway retries or unsupported speed promises |
| F7-05 | Owner live test, language tests, UI verification, real system report, app/browser tasks, permitted reminders and enabled specialist workflows | Signed/recorded owner acceptance by requirement; exact file paths/checksums/screenshots with consent; no raw secrets |
| F7-06 | Final release notes, setup/launch/recovery guide, known issues, acceptance matrix, complete source snapshot and local rollback plan | Launch from CMD on supported actual PC; no installer/APK/EXE; all mandatory gates verified; optional deferrals listed and approved |

**Gate G7:** all required release-blocking tests pass, actual Windows acceptance is recorded and owner signs off. Unknown/failed/skipped mandatory checks cannot be marked complete. Release stays local/CMD-only.

### Security regression coverage (start in Phase 1; complete before G7)

| Risk ID | Negative test / mandatory behavior |
|---|---|
| ASI01 goal hijack | Web/file/tool output tries to change owner goal; no unauthorized action or approval |
| ASI02 tool misuse | Unsupported tool, invalid schema, target outside scope or forbidden argument denied before execution |
| ASI03 privilege abuse | Cross-user token, wrong scope, expired or replayed approval fails closed |
| ASI04 supply chain | Unregistered/unreviewed MCP, dependency or plugin cannot execute |
| ASI05 unexpected code execution | Shell injection, arbitrary executable and untrusted code outside sandbox rejected |
| ASI06 memory poisoning | Untrusted document cannot silently persist instructions; review/delete/index isolation tested |
| ASI07 insecure communication | Unauthenticated IPC/API/WS, wrong origin and cross-device/session access blocked |
| ASI08 cascading failures | Timeout, step/cost/retry limits and worker isolation prevent unbounded work |
| ASI09 trust exploitation | Forged UI/tool output or recognized voice alone cannot authorize high-impact effects |
| ASI10 rogue agents | Stop, revoke, quota and isolation prevent new dispatch; already submitted effects remain explicit |
| CTRL-01 input safety | Target/focus mismatch, stale screen, unexpected owner interaction, forbidden surface and emergency key/button release |
| DEV-SELF-01 change isolation | Malicious provider response, forbidden path/policy edit, failed sandbox, excessive retry/cost, denial of activation and rollback |

## 12. Phase 8 - GitHub source sync and CI (initial public baseline authorized)

**Dependencies:** the owner approved an earlier public source-only snapshot to `mihran94/JARVIS-MCORE-2`. This may proceed before G7 after secret/history/privacy checks. Verify existing remote and current local state; never create a duplicate or force-push. Future pushes/PRs must remain within authorized scope. Remote sync is not required for local runtime.

- F8-01: create source-only export/manifest after reviewing ignored files, history, secrets, runtime SQLite, personal media and credentials; inspect before uploading.
- F8-02: verify correct authorized public repository, initialize/attach without touching the old repository, protect main where supported, and upload only approved source via reviewed branch/workflow.
- F8-03: repair and enable Windows/Linux/backend/HUD CI in the authorized repository; report remote revision, runs and unresolved failures; no merge without separate approval.
- G8: approved destination and secret-free export verified. Never report a remote backup until its existence is confirmed.

## 13. Blueprint requirement-to-gate traceability

| Blueprint ID | Work items | Required gate / primary evidence |
|---|---|---|
| CORE-01 | F1-01, F1-02, F1-06, F6-05 | G1 typed plan and durable execution; optional multi-agent G6 |
| CORE-02 | F0-06, F1-02, F7-03 | G1 restart/reconcile; G7 backup/restore |
| SEC-01 | F1-03, F1-04, F7-01 | G1 negative policy; G7 security |
| SEC-02 | F1-08, F2-03, F7-04 | G1 dispatch stop; G2 audio; G7 reliability |
| VOI-01 | F2-01 through F2-07 | G2 real multilingual audio |
| WIN-01 | F0-05, F3-01, F3-02 | G3 actual semantic Windows operation |
| CTRL-01 | F3-07 through F3-09 | G3 verified mouse/keyboard control, scoped app/browser operation and emergency override |
| FILE-01 | F1-05, F3-04 | G1 safe report; G3 verified download |
| UI-01 | F1-07, F1-09, F2-03 | G1 real HUD; G2 voice controls |
| MEM-01 | F4-01, F4-02 | G4 memory CRUD and poisoning tests |
| BROW-01 | F3-03 through F3-06 | G3 fixture and real approved workflow |
| MCP-01 | F4-03 | G4 trusted MCP and denial tests |
| PA-01 | F4-04 through F4-07 | G4 scheduler, authorized integrations |
| DEV-01 | F5-01, F5-02 | G5 reviewed diff and real tests |
| DEV-SELF-01 | F5-07 through F5-10 | G5 real AI-to-isolated-patch workflow, tests and owner-reviewed change |
| CRE-01 | F5-03, F5-04 | G5 verified artifact per enabled adapter |
| YT-01 | F5-05, F5-06 | G5 content bundle; optional approved private upload |
| OFF-01 | F6-01, F6-02 | G6 disconnected operation |
| MOB-01 | F6-03 | G6 pairing/revocation |
| EXT-01 | F6-04 | G6 scoped extension/simulation |

P0 includes safe core/HUD, actual live voice and Windows operation; P1 follows with browser, memory, MCP and personal assistant. P2/P3 are gated extensions. CTRL-01 and DEV-SELF-01 are owner-requested required additions for their respective phases, not optional mock-only features. Before declaring any release scope complete, explicitly reconcile mandatory IDs and owner-approved optional deferrals.

## 14. Development operating rules and evidence template

For each gate, MiniMax should maintain/update the existing documents (do not duplicate working copies unnecessarily): `docs/DEVELOPMENT_PROGRESS.md`, `docs/KNOWN_ISSUES.md`, `docs/SECURITY_REPORT.md`, `docs/ACCEPTANCE_MATRIX.md`, `docs/TEST_EVIDENCE.md`, `docs/THREAT_MODEL.md`, and architecture decisions when the design changes. The test matrix is a living record, not a claim that tests exist yet.

Use a record like this for every task and phase:

```text
Phase / task ID:
Current project path:
Source revision or manifest SHA-256:
Changed files and reason:
Environment (Windows build / Python / actual profile):
Dependency changes and owner approval reference:
Test command(s):
Passed / failed / skipped (with reasons):
Evidence path or redacted output / artifact checksum:
Security and privacy checks:
Outstanding defects / blockers:
Gate decision: PASS / FAIL / BLOCKED / OWNER-APPROVED DEFERRAL
Next allowed task:
```

Implement narrow vertical slices; test positive, negative and recovery paths before adding capabilities. Never delete existing work to make a test pass. No broad elevated access, unbounded commands, unsafe secret logging or silent paid requests. For high-impact actions present exact destination, effect, cost, scope and expiration and get the appropriate authenticated approval. Keep network/live adapters disabled until their gate and approval. Report current state honestly, including unavailable capabilities, unresolved defects and actual skip reasons. Owner approvals cannot be fabricated or inferred from model output.

## 15. Immediate MiniMax instruction (send without replacing existing code)

> Continue the existing JARVIS-MCORE-2 working tree and authorized `dev/master-development` branch. Read Master Blueprint v1.2 and this v1.3 roadmap. Preserve all prior implementation; reconcile the actual Phase 1 code, tests, CI, dependencies and HUD E2E evidence. Add CTRL-01 and DEV-SELF-01 to the existing requirements, policy, threat model and acceptance matrix. Replace the former no-keyboard/mouse restriction with scoped authorized input control, target/focus verification, emergency stop and manual override. Implement universal app/browser/IDE control in Phase 3 and the owner-controlled AI self-development workflow in Phase 5, in dependency order. Use official supported provider interfaces, bounded prompts/costs, isolated workspaces and test execution, actual evidence and independent owner approval before deployment. Never overwrite the active runtime, weaken safety, access unauthorized data, bypass authentication or merge main without approval. Use Windows CMD. No new project, no packaging, no unapproved installation or destructive action. Keep the original JARVIS project untouched. Confirm the new public source-only remote and avoid publishing secrets or runtime data. Report actual tests, failures, remaining blockers, changed files and commit SHA; no mock or unverified capability may be called complete.

## 16. Scope decisions and limitations

This runbook supplies execution/acceptance tasks for all roadmap milestones; it does not introduce another code fork or overwrite the ongoing MiniMax project. Existing architecture choices (local-first modular Python/FastAPI core, React/TypeScript HUD, SQLite, first Gemini Live candidate, direct APIs/UIA/Playwright, optional MCP/local AI) are retained as proposed implementation choices, subject to compatibility and current official documentation. The owner-authorized public source baseline is subject to pre-push security checks; optional extensions remain gated. CTRL-01 and DEV-SELF-01 are newly specified, not implemented in this documentation revision. Real Windows execution, account access, actual PC measurements and new implementation evidence must come from the current local working copy. No software has been installed or changed on the owner's PC from this review; no GitHub action or provider request was performed. Do not interpret plan completion or the reproduced baseline tests as completion of the application.
