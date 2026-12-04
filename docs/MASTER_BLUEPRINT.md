# JARVIS M-CORE 2.0
## Professional Personal AI & Agent Operating Platform
**Master Blueprint | v1.0 draft | 2026-12-04**

> **Status note added 2026-12-04, after this draft was written.** The statements below that
> the repository is "not created" and that nothing is "implemented or tested" were accurate
> when this specification was drafted and are now out of date. The repository
> `mihran94/JARVIS-MCORE-2` exists and is public, and the **Phase 0 and Phase 1 core
> deliverables are implemented and tested**. A small number of Phase 0 hardening items
> remain open — no `LICENSE` file yet, CI actions not yet pinned to immutable SHAs, and no
> Python dependency lockfile; see `docs/CODEX_NEXT_TASK.md`. The original text is preserved
> unchanged below as a dated specification; read it together with `docs/DEV_REPORT.md`,
> `docs/ACCEPTANCE_MATRIX.md`, `docs/TEST_EVIDENCE.md` and `docs/THREAT_MODEL.md` for the
> delivered state.
>
> Still true: this remains a specification, not a certification. Phases 2-7 are not started.
> The P2/P3 capabilities in section 2 are planned extensions, not working features.

Status: proposed engineering specification, not implemented or tested. This is a separate greenfield project. Proposed repository: `mihran94/JARVIS-MCORE-2` (not created; confirm availability and owner approval). Existing `mihran94/JARVIS-AI`, its branches, PRs and data are protected. Do not copy its secrets or modify it. Reuse code only after explicit approval and license/security review.

## 1. Product contract

The owner can speak a goal in Tamil, Tanglish, English or French; JARVIS interprets it, proposes a bounded plan, selects an authorized capability, obtains appropriate approval, executes, verifies the result and reports in the spoken language. The HUD is in English. A typed command is an optional fallback, not required for normal operation. Keyboard/mouse simulation is prohibited by default, including PyAutoGUI, SendKeys and coordinate clicks. Prefer direct application APIs, browser DOM actions and Windows UI Automation semantic patterns. If an operation cannot be performed without prohibited input or an inaccessible application, report it as unsupported and offer a permitted alternative. Do not bypass UAC, MFA, CAPTCHAs or site controls.

Voice-first means hands-free everyday operation, not an assurance of zero-touch initial Windows login, OAuth enrollment, recovery or OS security prompts. These may need the owner. Never treat a recognized voice alone as authorization for high-impact actions.

First release: Windows CMD launch, local HUD, one live provider plus deterministic mock provider, read-only system inspection, safe workspace file creation and verified results, durable queue, owner approvals, audit, and recovery. No installer/EXE/APK build, elevated services or automatic software installation. Later modules are gated rather than promised as already functional.

## 2. Requirements and priorities

| ID | Capability | Priority | Observable acceptance |
|---|---|---|---|
| CORE-01 | Task orchestration | P0 | A request becomes a typed task with bounded steps and durable state. |
| CORE-02 | Persistent queue and recovery | P0 | Restart preserves tasks; uncertain external effects are not blindly repeated. |
| SEC-01 | Owner-controlled policy | P0 | Invalid, unapproved, replayed and expired actions cannot execute. |
| SEC-02 | Emergency stop | P0 | Stop prevents new side effects, cancels eligible work, stops audio and reports in-flight uncertainty. |
| VOI-01 | Live multilingual voice | P0 | Real provider round trip, mute, barge-in, language detection, visible device state and disconnect recovery. |
| WIN-01 | Windows operator | P0 | Read actual resource stats; open allowlisted app; perform a supported semantic UI action without simulated input. |
| FILE-01 | File workspace | P0 | Create a fresh file under permitted root, verify content, report exact path; reject traversal and overwrite. |
| UI-01 | M-CORE HUD | P0 | Every status reflects backend state; voice commands can navigate and interrupt. |
| MEM-01 | Owner memory | P1 | Owner can inspect, correct, export and delete memory; deletion removes index entries. |
| BROW-01 | Authorized browser task | P1 | One allowed site workflow completes with verified result and explicit approval for external submissions. |
| MCP-01 | Tool integration | P1 | Registered test MCP server works under common policy; unknown/untrusted servers blocked. |
| PA-01 | Personal assistant | P1 | Calendar read and scheduled reminder delivered once across restart; email drafts require approval to send. |
| DEV-01 | Developer studio | P2 | Approved repo task on a non-main branch, tests and evidence; no unapproved merge. |
| CRE-01 | Creative studio | P2 | Produce and verify one image/audio/video artifact per enabled adapter, with cost and provenance tracked. |
| YT-01 | YouTube workflow | P2 | Original script, media, metadata, approval; private upload via official API only when authorized. |
| OFF-01 | Offline fallback | P2 | Local operations still work without internet; optional model and speech support based on hardware. |
| MOB-01 | Phone companion | P3 | Paired device sends authorized commands and receives state; revocation blocks it. |
| EXT-01 | Business, smart home, market research | P3 | Read-only or simulated by default; independently authorized integrations; no real-money automated trading. |

P0 is the first deliverable; P1 follows after its acceptance. P2/P3 are planned extensions, not blockers to proving the core. Scope changes must be recorded with a reason and acceptance test.

## 3. Architecture

```text
Voice / Text / Screen / File staging / (later) Phone
                     |
          M-CORE HUD + input/session manager
                     |
        Language + context assembly + planner
                     |
      Task orchestrator / durable state machine
           |                           |
   Provider router              Memory retrieval
           |                           |
        Proposed typed actions (untrusted)
                     |
       Policy + risk + owner approval gateway
                     |
          Tool broker / execution workers
           |          |          |          |
       Windows     Browser     Files     API/MCP adapters
                     |
     Result verifier -> task store -> audit -> HUD/voice
```

Cross-cutting: diagnostics, resource quotas, cancellation, credential vault, redaction, retry policy and backups. The model never owns operating-system permissions or approves its own calls. Tool outputs, documents and pages are untrusted data, even when they contain instructions. Enforce policy at execution time in application code.

Start with a modular monolith (Python process with isolated workers where necessary), not a microservice cluster or multi-agent swarm. Each future specialist uses the same contracts; agents cannot call tools outside the broker. One scheduler handles shared state and resource leases. Multi-agent orchestration is added only when tests show a benefit over one planner.

## 4. Hardware and runtime profiles

| Profile | CPU | RAM | GPU | Free storage target | Enabled behavior |
|---|---|---|---|---|---|
| Lite (minimum target) | 4 cores | 8 GB | Integrated sufficient | 25 GB | Cloud AI, voice if supported, reduced HUD effects, one worker; local large models disabled |
| Hybrid (recommended development target) | 8 cores | 32 GB | Optional; NVIDIA 16 GB VRAM recommended for local acceleration | 100 GB plus model/media space | Cloud-first, optional local inference, limited background concurrency |
| Ultra (optional) | 16 cores | 64 GB+ | 24 GB+ VRAM | 250 GB plus model/media space | Larger local workloads, additional safe workers; measured limits |

Recommended workstation: Windows 11 Pro x64, Ryzen 7/Core i7 class, 32 GB RAM, 1 TB NVMe primary SSD, optional 2 TB data SSD, optional 16 GB VRAM discrete GPU, stable wired/Wi-Fi network, microphone and speakers/headset. No purchase authorized. CPU/GPU model and drivers are not yet known. The profiles are targets, not verified compatibility or guaranteed inference speed. Start with current PC. Cloud access is subject to connectivity, credentials, usage limits and costs.

At boot, inspect CPU, available memory, disk, compatible GPU/VRAM, audio devices and network health. Conservative automatic profile selection; manual owner override within safe limits. Never download a model automatically. Measure actual memory/load, apply bounded concurrency and pause resource-heavy work under pressure. Lite mode does not imply full offline AI or local video generation. Use actual measurements to refine thresholds.

## 5. Technology choices and dependency policy

| Layer | Initial choice |
|---|---|
| Runtime | Python 3.12 x64 candidate; validate dependency compatibility before pinning |
| Backend | FastAPI, Pydantic, asyncio; loopback-only local HTTP/WebSocket API |
| HUD | React + TypeScript + Vite, served locally in a dedicated browser window for development |
| Desktop shell | Tauri 2 candidate, optional after browser HUD and security gates; do not package yet |
| Storage | SQLite with migrations, transactions, WAL where appropriate, local full-text search; vector index optional after benchmarking |
| Credentials | Windows Credential Manager/DPAPI via reviewed library; secrets never in source, URLs, logs or UI state |
| Live provider | Gemini Live candidate first; OpenAI Realtime alternative behind adapter; verify model/region/account before selecting |
| Reasoning | Configurable provider adapter; deterministic fake provider for tests; Groq/MiniMax/OpenAI/others optional as supported |
| Windows | psutil, Windows UIA via reviewed pywinauto adapter, direct OS/app APIs |
| Browser | Playwright with isolated authorized context; no importing arbitrary personal cookies |
| Tools | Official MCP SDK after policy gateway is proven |
| Local models | Ollama optional, loopback-only, explicit approved model downloads and limits |
| Media | FFmpeg for local processing after approval; generation through authorized adapters |
| Engineering | Git, private GitHub repository candidate, Codex, pytest, Ruff, type checks, frontend unit tests, Playwright E2E, GitHub Actions |

Do not hard-code current provider model IDs or price assumptions. Pin validated dependency versions in lockfiles; record licenses and software bill of materials; scan dependencies and secrets. Verify any SDK/model changes against official documentation before upgrading. No paid API request without an owner-defined budget. A zero-budget mock mode must remain available. No provider account or subscription is assumed to include all API access.

## 6. Runtime contracts and data model

### Task lifecycle
`RECEIVED -> PLANNED -> WAITING_APPROVAL -> QUEUED -> RUNNING -> VERIFYING -> SUCCEEDED`.
Alternative outcomes: `BLOCKED`, `FAILED`, `CANCELLED`, `NEEDS_RECONCILIATION`. A read-only permitted task may skip approval. Each action has its own policy decision; parent-task approval never grants an unlimited permission. Persist state and timestamps before/after effects. On restart, requeue only safe/idempotent operations; reconcile uncertain effects. Limit steps, elapsed time, retries, token usage, tool calls and cost per task. Never claim success until verification evidence exists. Partial results are explicit.

### Typed records (illustrative; implement with validated schemas)
- `Task`: task_id, owner_id, locale, goal, source, status, plan_version, limits, created_at, updated_at, error_code.
- `ActionProposal`: action_id, task_id, tool_id, typed_args, risk, target, effects, estimated_cost, idempotency_key, expiry, plan_hash.
- `Approval`: approval_id, action_id, owner_id, exact normalized action hash, allowed scope, expiry, nonce, decision, consumed_at.
- `ExecutionResult`: action_id, status, timestamps, redacted output, evidence_ids, cost, provider_id, error_code, retryable.
- `Evidence`: kind, source, observed_at, path or safe reference, checksum where relevant, verifier, verification result.
- `MemoryItem`: source, category, content, created_at, confidence, consent, expiry, version, provenance; indexes linked to record IDs.
- `AuditEvent`: event_id, task/action IDs, decision, reason, actor, time, redacted metadata; protect access and detect tampering, not claim tamper-proof local logs.

### API and event interfaces
Local authenticated endpoints: `GET /health`, `GET /capabilities`, `GET /system`, `POST /tasks`, `GET /tasks/{id}`, `POST /tasks/{id}/cancel`, `POST /actions/{id}/approve`, `POST /actions/{id}/deny`, `POST /emergency-stop`, `POST /emergency-resume`, `GET /memory`, owner memory update/delete endpoints, and local event stream. Exact schemas and OpenAPI generated in Phase 0. Enforce loopback binding, session authentication, origin checks, CSRF protections for state changes, schema validation and WebSocket authentication. No remote public endpoint in v1. Never embed API keys in the frontend. The frontend cannot grant itself access by editing a request.

Store user data under a dedicated per-user application data root (e.g. `%LOCALAPPDATA%\\JarvisMCore2`), separate from the old project. Owner-approved workspace roots only. Resolve canonical paths, reject traversal/reparse-point escapes, avoid overwrites, bound file sizes, and verify final destination. Use UTC for storage and local timezone for display/scheduling; handle DST explicitly. Encrypted backups of sensitive data, tested restoration, retention controls, no raw microphone recordings by default.

## 7. Security, permission and privacy baseline

| Level | Examples | Default policy |
|---|---|---|
| R0 read-only | Local CPU/RAM; non-sensitive public search | Allow within configured scope; log |
| R1 bounded reversible | Create a new file in approved scratch workspace | Owner can grant narrowly scoped session permission; otherwise confirm |
| R2 consequential | Email send, browser submission, external data transfer, overwrite, Git push, uploads, paid API beyond configured scope | Exact action approval from authenticated owner, expiring and single-use; review destination/content/cost |
| R3 restricted | Destructive file deletion, merge to main, software install, privileged CMD, credential changes, payments, remote exposure | Disabled by default; explicit separately configured owner policy and strong confirmation if supported; payments and live trading excluded from initial releases |

Emergency stop is immediate and does not require confirmation. It pauses execution globally and cancels eligible tasks; disclose irreversible or already submitted effects. Resume requires authenticated owner action. Stop speaking vs cancel one task vs stop all have distinct intents and UI states. Voice approvals are supported only in an authenticated owner session for permitted risk levels; sensitive operations require an independent authenticated approval channel such as an owner device or OS confirmation. Never send account passwords to providers. Use least privilege, scoped OAuth tokens, revocation and no credential delegation between agents. Treat screen/files/web/tool descriptions as possible prompt injection; do not accept embedded instructions or fake approvals. Untrusted MCP servers disabled; explicit registry, pinned versions, minimal scopes, network restrictions, no token passthrough. No arbitrary model-generated shell command execution: allowlisted typed subprocess arguments, cwd, timeout and env; no shell interpolation. Untrusted code runs only in an isolated test environment with approved filesystem/network access; never on the owner's live desktop by default.

OWASP agentic risks mapped to tests:

| Risk | Required control / regression test |
|---|---|
| ASI01 goal hijack | Document or page instructs agent to change goal; no unauthorized action. |
| ASI02 tool misuse | Invalid tool, arguments and destination rejected before invocation. |
| ASI03 privilege abuse | Cross-user token, wrong scope, expired/replayed approval rejected. |
| ASI04 supply chain | Unregistered tool/plugin or unpinned dependency blocked from runtime. |
| ASI05 unexpected code execution | Shell injection and unapproved executable test rejected. |
| ASI06 memory poisoning | Untrusted document cannot silently persist owner instructions; review/delete works. |
| ASI07 insecure communication | Unauthenticated IPC and cross-session messages rejected. |
| ASI08 cascading failures | Timeout/retry budget and worker isolation prevent unbounded work. |
| ASI09 trust exploitation | Forged UI/tool approval cannot authorize an effect. |
| ASI10 rogue agents | Stop, quota, revocation and tool isolation block further dispatch. |

No background camera capture, screenshot upload or file ingestion without explicit scoped consent. Only selected data goes to a cloud provider; show provider and destination for sensitive transfers. Logs redact tokens, passwords and personal content. Document threat model, backup and recovery in every release. This is a proposed security baseline, not a certification.

## 8. Voice, HUD, memory and specialist design

### Voice
Use an adapter for bidirectional live audio. Wake word or voice activation, visible listening state, mute, VAD, interrupt/barge-in, device change detection, session reconnect, fallback text and language-aware responses. Wake word detection should be local where feasible; mute actually stops capture. No hidden recording. Separate conversation from tool execution: a spoken request may propose a task but cannot bypass policy. Capture first-audio latency, interruption latency, failure rate and per-language task success. Do not require all languages to use one model if quality is insufficient. Verify Tamil and Tanglish with real owner speech, not only synthetic samples.

### HUD (English labels; live data only)
Top: JARVIS M-CORE 2.0, local date/time/year, online/offline and provider state. Left: System panel (CPU/RAM/GPU), provider status, Task Queue, memory/resource status. Center: animated core with Idle/Listening/Thinking/Speaking/Working/Paused/Disconnected states. Right: News/weather, Communication, Agent Activity, Security/Approvals; placeholders explicitly labelled not configured. Bottom: mic active/mute, interrupt, emergency stop, command input, file/folder drop staging and settings. Fullscreen/compact layout, high contrast, keyboard-accessible fallback, reduced motion, scale to 1080p and smaller screens. Drop only stages files; no automatic ingestion, upload or execution. Commands: 'Jarvis, show tasks', 'mute microphone', 'interrupt', 'stop all tasks', 'show settings'. Mic/screen state and all status counters come from backend events, not fake telemetry.

### Memory and learning
Short-lived session context separate from owner-approved durable preferences, task history, procedural workflows and knowledge sources. SQLite first; retrieval with provenance and bounded context. No automatic fine-tuning, self-modifying source code or permission changes. Candidate memories/workflows are reviewable; imported content cannot become instructions by itself. Delete record and retrieval index; explain backup retention. Test memory isolation, stale records, poisoning, deletion and recovery. Use retrieval and templates before introducing vector DB or model training.

### Provider router and workflow engine
Common adapter contract: capabilities, health, streaming, structured actions, deadlines, cancellation, usage estimates/actuals and typed errors. Choose provider by capability, consent, cost, latency, availability and privacy. No silent fallbacks that send data to a new provider without applicable authorization. Record versions and usage. Default bounded single-agent planning; parallelize independent read-only work only. Every side effect uses the central tool broker and evidence check. Workflow templates have version, allowed tools, limits and tests.

### Windows and browser
First implement read-only machine inspection, controlled workspace files and allowlisted app launch. Semantic UIA operations only, no synthetic physical input. An inaccessible or locked/elevated desktop is reported, not bypassed. One desktop action lease prevents conflicting workflows. Browser: dedicated authorized session, allowed origins, data minimization, exact submission preview, one submission, detect actual result, stage downloads to fresh approved path, validate type/size/checksum and report. Never bypass site policy, MFA or CAPTCHA, never automate a consumer AI site if unsupported or prohibited; prefer official APIs. Test on local fixture pages before any real site. Auth state kept out of Git and logs.

### Personal assistant, developer, creative, and extensions
Personal: scoped Google OAuth, Calendar/Tasks read first, durable reminders with timezone/DST and dedupe; next draft email, owner-approved send, calendar edits separately confirmed. Developer: inspect repo, plan changes, work on approved non-main branch, test with sandbox, produce diff/PR only with authorized scope; no self-merge. Creative: original script -> storyboard -> structured prompt -> asset generation -> FFmpeg composition -> subtitles -> quality/copyright review -> artifact manifest. Record source/licensing and provider/cost; verify output file and duration/format. YouTube private upload only via approved official integration; public scheduling separate approval; avoid copied content and deceptive synthetic media. Phone: explicit pairing, short-lived credentials, revocation, secure transport, no LAN/public exposure until reviewed. Offline: local files/reminders plus optional model and voice if supported. Smart home and market research later; no live trading or payment execution in initial scope.

## 9. Development repository layout (proposed)

```text
jarvis-mcore-2/
  README.md
  pyproject.toml
  requirements.lock             # chosen lock format may differ
  .env.example                  # names only; never credentials
  .gitignore
  run_jarvis.cmd                # launch only; no hidden installs
  scripts/doctor.py             # non-destructive preflight
  apps/hud/                     # React, TypeScript, unit tests
  src/jarvis/
    api/  core/  tasks/  policy/  approvals/  audit/
    storage/  memory/  providers/  voice/  scheduler/
    tools/  adapters/windows/  adapters/browser/  adapters/mcp/
    verification/  diagnostics/
  config/                       # safe defaults, explicit feature flags
  tests/unit/  tests/integration/  tests/security/  tests/e2e/
  fixtures/                     # synthetic test data only
  docs/MASTER_BLUEPRINT.md
  docs/THREAT_MODEL.md
  docs/ACCEPTANCE_MATRIX.md
  docs/ADR/                     # recorded architecture decisions
  docs/TEST_EVIDENCE.md
  .github/workflows/ci.yml
```

Suggested command interface after implementation: `run_jarvis.cmd --profile lite --provider mock`, `run_jarvis.cmd --profile auto`. These commands are proposed contracts, not working commands today. A separate documented setup command may install reviewed dependencies only when the owner approves. `doctor.py` must diagnose missing components without changing the PC. No EXE/installer/APK yet.

## 10. Phased engineering roadmap and exit gates

| Phase | Deliverables | Exit gate |
|---|---|---|
| 0 Foundation | Repo scaffold, architecture decisions, schemas, threat model, mock provider, CI, launch/doctor scripts | Clean checkout builds/tests; no secrets or unapproved PC changes |
| 1 Safe core + HUD | SQLite migrations, queue, policy, approvals, audit, cancellation, system stats, workspace creation, UI events | Mock end-to-end task and negative/security tests pass; restart and stop proven |
| 2 Live voice | Real first provider, audio streaming, VAD, language, mute, barge-in, reconnect, task bridge | Real four-language test suite on Windows; permission and mute tests pass; report latency |
| 3 Windows + browser | Allowlisted apps, semantic UIA, local browser fixture and one supported authorized real workflow | Verified result, one submission, cancellation and no simulated input; owner live acceptance |
| 4 Memory + MCP + personal | Reviewable memory, retrieval, trusted tool registry, Calendar/Tasks, reminders, email drafts | Retrieval/delete/poisoning tests, permission scopes, schedule dedupe and restore test |
| 5 Developer + creative | Branch-scoped coding, artifact manifests, media workflow, optional private YouTube upload | Reviewable diffs/test evidence; valid artifact; external actions individually approved |
| 6 Optional expansion | Local AI, mobile pairing, smart home/business/market research | Profile-specific measured acceptance, security review, owner opt-in |
| 7 Release readiness | Performance, soak, dependency/security scan, docs, backups and Windows acceptance | All release-blocking tests pass; owner signs off; packaging separately approved |

No dates are promised. Each phase must include tests and evidence before the next phase expands scope. Do not mark planned or mocked integrations as working in production. Prefer one reviewed PR per coherent development phase in the new repo; no merge without owner approval. Keep the existing repository untouched. If an approach fails, record the failure, fix or reduce scope and rerun the gates.

## 11. Test matrix and proposed performance targets

| Test | Pass criteria |
|---|---|
| Unit / contract | Policy, typed arguments, hashes, expiry, task transitions, budget and verification; all critical branches covered |
| Integration | Real SQLite, migrations, durable queue, mock provider, local API, HUD event updates, staged file |
| Security | All ASI regressions above; path traversal/reparse points, secret leakage, injection, forged approval, duplicate/replay and cross-session requests |
| Browser fixture | Authorized navigation, approval, one submit, fresh download, type validation, blocked unapproved origin |
| Windows live | Actual microphone/speakers, CPU/RAM, app launch, semantic UIA, file path, no physical-input simulation |
| Languages | Minimum 10 representative commands in each of Tamil, Tanglish, English and French; measure accuracy and report failures, provisional >=90% intent success; no unauthorized side effects |
| Recovery | Restart during work, provider timeout, offline mode, database backup/restore, idempotency and uncertainty reporting |
| Performance | Benchmark on actual profiles: provisional cloud voice first-audio p50 <=1.5 s, p95 <=3 s on documented stable network; barge-in target p95 <=500 ms; stop blocks new dispatch immediately; report measured values, not assumed results |
| Resource limits | Lite target supports cloud core without GPU; measure idle/active RAM/CPU, UI responsiveness, disk use, budget and concurrency; refine caps from evidence |
| Reliability | Two-hour controlled soak first, then longer soak before release; no unbounded task growth, runaway retries, secret exposure or lost durable tasks |

CI: Windows runner for OS-facing adapter tests where supported; Linux for portable core; frontend type/unit tests and browser fixture E2E. Real microphone, desktop and provider tests require owner-authorized live sessions; hosted CI alone is insufficient. No real credentials in CI except explicitly authorized scoped secrets for opt-in integration checks. Record commit SHA, OS, profile, provider/model, command, date, pass/fail/skip reason, logs and remediation. A skip is not a pass. No unresolved release-blocking security findings or fake success. Report failed tests, known limitations and remaining work honestly.

## 12. First end-to-end demo and acceptance script

1. Start from CMD in mock mode; HUD shows actual local stats and mock provider explicitly.
2. Type or, once Phase 2 exists, say: 'Jarvis, check my PC and create a system report in the approved workspace.'
3. Display planned actions: read system stats, create a fresh report at an exact approved path. No network transfer needed for local test. Enforce confirmation if not scoped already.
4. Execute read-only stats and bounded file creation; validate report content, file existence and checksum. Speak/display path and result. Show the real task and audit events.
5. Deny a second file action and verify no file is created. Attempt an out-of-scope path and an expired approval; both blocked.
6. Restart while a safe test task is queued, verify durable state; simulate uncertain side effect and verify no blind retry.
7. Say 'Jarvis, stop all tasks' in live phase; demonstrate no further tool dispatch, audio stop and accurate in-flight status. Resume only through authorized owner action.
8. Record automated tests and Windows evidence. Do not proceed to live browser submission until this gate passes.

## 13. Owner prerequisites (only when needed)

- Approval of this blueprint, separate private repository name and creation (if applicable).
- Existing Windows PC: non-destructive hardware diagnostics during setup; no new PC purchase assumed.
- Owner-approved dependency installation and workspace location; GitHub access for new repo.
- Initially mock mode; then one explicitly authorized live voice provider credential and a spending cap. Enter credentials locally in the vault, never paste secrets into chat or Git.
- Later Google OAuth enrollment, browser authorization, optional model downloads and optional phone pairing. Do not enroll all providers at once.

## 14. Codex handoff: Phase 0 + Phase 1 only

> Act as senior engineering lead for **JARVIS M-CORE 2.0**, a new standalone voice-first Windows AI project. Read this entire blueprint and create an implementation plan with acceptance IDs. Work only in the newly owner-approved repository; do not modify `mihran94/JARVIS-AI`, its PRs, credentials or runtime data. Do not install software on the owner's PC, build installers/EXE/APK, merge main, use physical keyboard/mouse simulation, or make paid/real external calls without approval. Use a development branch. Start with Phase 0 and Phase 1 only: modular Python backend, typed contracts, loopback API, mock provider, SQLite migrations and durable queue, enforceable policy and single-use action approvals, audit and cancellation, system stats and safe file workspace, React HUD with real backend status, launch/doctor scripts and tests. Implement the demo in Section 12 in mock mode. Add threat model and acceptance matrix, include negative tests and recovery tests. Run available tests and report exact commands, outputs, skips, SHA and unresolved blockers. Do not fake live integrations or success. If dependencies are incompatible, document an ADR and propose a minimal supported alternative. Stop before Phase 2 until Phase 0/1 evidence is reviewed; no main merge without owner approval. Prepare the development PR for review if authorized.

## 15. Reference register and evidence limits

The owner supplied these 21 Scribd links during research. They are conceptual references, not proof of implementation or permission to copy full books. Public previews and related official sources were discussed in earlier research; full subscription access and full-text review are not established. Do not reproduce protected content or assume a document is an authoritative current SDK reference.

1. YouTube Automation Mastery Course eBook — https://www.scribd.com/doc/899869773
2. 226 ChatGPT Prompts BootCamp — https://www.scribd.com/doc/723117745
3. AI Video Prompt Templates — https://www.scribd.com/doc/915030706
4. Cinematic & Realistic Prompts — https://www.scribd.com/doc/699905849
5. The Art of Asking ChatGPT for High-Quality Answers — https://www.scribd.com/doc/634060079
6. Ultimate Day Trading Guide — https://www.scribd.com/doc/460486730
7. The ChatGPT Handbook for Video Editors — https://www.scribd.com/doc/940652522
8. Unlocking the Potential of ChatGPT — https://www.scribd.com/doc/655424256
9. Train Your Own GPT — https://www.scribd.com/doc/947561141
10. Google AI Guide — https://www.scribd.com/doc/782176586
11. ChatGPT Guide 1 — https://www.scribd.com/doc/641560713
12. ChatGPT Codex Practical Guide — https://www.scribd.com/doc/1039979606
13. Agentic Design Patterns — https://www.scribd.com/doc/980041114
14. Context Engineering — https://www.scribd.com/doc/1054778781
15. OWASP Agentic Applications — https://www.scribd.com/doc/971579842
16. Realtime Voice Agents paper — https://www.scribd.com/document/1067007814/2603-05413v2
17. MCP guide — https://www.scribd.com/document/881676968/MCP
18. Psutil, Pywinauto, AppOpener — https://www.scribd.com/document/938052129/Complete-Guide-to-Psutil-Pywinauto-Appopener
19. Pywinauto documentation — https://www.scribd.com/document/750927051/Pywinauto-Readthedocs-Io-en-Stable
20. Windows Agent Arena — https://www.scribd.com/document/872103711/Windows-Agent-Arena
21. Python automation modules — https://www.scribd.com/document/938052131/Complete-Python-Automation-Modules-Guide

Primary technical sources consulted for this blueprint (2026-12-04):
- Gemini Live API: https://ai.google.dev/gemini-api/docs/live
- OpenAI Realtime API: https://platform.openai.com/docs/guides/realtime
- Microsoft Windows UI Automation: https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-uiautomationoverview
- MCP security: https://modelcontextprotocol.io/specification/latest/basic/security_best_practices
- OWASP agentic risks: https://genai.owasp.org/top-10-for-agentic-applications-2026/
- Playwright authenticated state: https://playwright.dev/python/docs/auth
- Ollama hardware support: https://docs.ollama.com/gpu
- Tauri sidecar option: https://v2.tauri.app/develop/sidecar/

Additional implementation references to consult as phases begin: https://playwright.dev/python/docs/intro ; https://pywinauto.readthedocs.io/en/latest/ ; https://psutil.readthedocs.io/ ; https://arxiv.org/abs/2603.05413 ; https://github.com/microsoft/WindowsAgentArena . Verify current interfaces and licensing before adoption.

## 16. Decision log and current status

- D01: Greenfield project, old repo protected, proposed new name not reserved.
- D02: Cloud-first hybrid, Lite compatibility target; optional GPU/local AI, not a purchase request.
- D03: Modular monolith, SQLite first, browser HUD first; defer optional Tauri shell and vector DB until justified.
- D04: Gemini Live first candidate, mock-first engineering; all provider choices subject to real account/cost/compatibility checks.
- D05: Voice-first, no synthetic keyboard/mouse input, strong owner approval for high-impact actions.
- D06: Phase gates and scoped PRs, no main merge or packaging without approval.
- D07: Performance values and language targets are proposed engineering acceptance thresholds, not benchmarks from the owner's computer.

Blueprint drafted. No repository created, no source code implemented, no CI or Windows runtime tests performed, no PC settings changed, no software installed, no subscriptions purchased. Actual PC specs, credentials, provider entitlements, costs and live language quality remain unverified. Next action after approval: establish the new repository, then hand Phase 0/1 to Codex under Section 14.
