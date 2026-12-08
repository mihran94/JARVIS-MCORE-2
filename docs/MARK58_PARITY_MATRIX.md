# MARK-58 parity matrix for M-CORE 2.0

**Date:** 2026-12-08
**Reference:** `FatihMakes/Mark-LVIII` — <https://github.com/FatihMakes/Mark-LVIII>
**Archive audited:** `Mark-LVIII-main.zip`, SHA-256 `c3df6f929d01b56354198a14863ce593f8eb698ffca267f046270ceb9851691e`,
172 entries, extracted read-only to a temporary directory outside this repository.
**Licence of the reference:** **CC BY-NC 4.0** (FatihMakes, 2026) — non-commercial only.
**This matrix:** behaviour only. No Mark LVIII source, asset, model, credential or
Academy plugin file has been copied into M-CORE. Where an item is implemented, it was
recreated against M-CORE's own contracts; the reference is cited, never imported.

## How to read this table

| Column | Meaning |
| --- | --- |
| **Mark row** | The capability as the reference README states it, with the row's own wording abbreviated. |
| **Status** | `shipped-58` (a Mark 58 feature) · `inherited` (shipped in an earlier Mark and still present) · `academy` (an Academy member plugin, not in the archive) · `lix+` (roadmap, not built) |
| **Source** | Where it lives in the archive: `readme.md:NNN` and the archive path. |
| **M-CORE 2.0** | The existing M-CORE equivalent, with its path. `—` means absent. |
| **Implementation** | What M-CORE does, or will do, for this row. |
| **Test** | The test that proves it. `NOT RUN` means not yet proven. |

**Rules that hold for every row.** No automatic provider fallback. No cloud capture
sharing. No unattended external writes. Provider output is never executed. Every
irreversible or outward action needs an owner approval that the model cannot forge.
Emergency Stop keeps working.

## Part 1 — Mark 58 core features

| Mark row | Status | Source | M-CORE 2.0 | Implementation | Test |
| --- | --- | --- | --- | --- | --- |
| The Right Tool (measured tool routing) | shipped-58 | `readme.md:183` | `src/jarvis/evaluation/`, `src/jarvis/tools/` | Measured routing over the registered tool set; the evaluation corpus records accuracy per intent. | `tests/unit/test_evaluation_*` — PASS |
| Windows by Name (minimise/maximise/snap/focus/monitor one named app) | shipped-58 | `readme.md:184` | `src/jarvis/control/`, `src/jarvis/control/adapters/windows.py` | Window actions are typed, scoped to one `ControlTarget`, and go through the broker. Read-back is from the system, never from the assistant's own windows. | `tests/integration/test_control_app_open.py`, `tests/security/test_windows_target_identity.py` — PASS |
| Apps by Their Real Names (open what is installed, in any language) | shipped-58 | `readme.md:185` | `src/jarvis/control/inventory.py`, `src/jarvis/control/applications.py` | The inventory enumerates the programs this PC really has and matches a request against them by meaning. | `tests/unit/test_control_applications.py` — PASS |
| Living HUD (numbered panels, dock, one pop-up) | shipped-58 | `readme.md:186` | `apps/hud/src/components/HudDock.tsx`, `styles.css` | **Done.** The dock is a row of round buttons at the window's foot — SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN — with drawers that open upward over their button, and one pop-up at a time: the settings panel and the dock drawer are the window's only two, and opening one closes the other. The painted ground is drawn behind the panels. | `scripts/hud_ui_review.py` (95 checks, five viewports) + HUD vitest — **PASS** |
| Arc Core (bearing scale, turning rings, CPU/memory arcs, radar sweep, audio line) | shipped-58 | `readme.md:187` | `apps/hud/src/components/ArcCore.tsx`, `styles.css` | **Done.** A bearing scale with the degrees written on it, a segmented ring with a highlight running round it, the CPU on the left and the memory on the right as thick arcs with their figures inside them, a radar sweep, two tilted orbits, three broken rings, the hexagon, and the voice line under it. It is driven by the real measured CPU and memory and the real voice phase, never by a timer that only looks busy. | `tests/security/test_hud_arc_core.py` + HUD vitest — **PASS** |
| Appearance panel (centre, colour, background, motion, glow, glass, parallax, scanlines, panels shown) | shipped-58 | `readme.md:188` | `apps/hud/src/components/LookSettings.tsx`, `src/jarvis/voice/settings.py` (`ui_look` equivalent) | **Partly done.** A LOOK section that applies live and is saved locally, now reachable from the dock's LOOK drawer. The Arc Core is the one centre this build draws; the two other centres and the "which panels show" choice are not built. | HUD vitest — **PASS** (the look panel); the other two centres and the panel choice — next slice |
| Academy plugins run unchanged | academy | `readme.md:189`; the plugins are **not** in the archive | — | Out of scope: the plugin files are member-only and are not in the archive. M-CORE will not import them. If they are ever offered separately, they run against M-CORE's own contracts, not the reference's. | — |
| Face Lock & PIN (lock until it sees you; own PIN as a hash) | academy | `readme.md:190` | — | Out of scope as a plugin. If built at all it must be a **separately consented** M-CORE feature with its own opt-in, its own recovery path and no camera use without an explicit grant. | — |
| Real Weather (numbers from MET Norway) | shipped-58 | `readme.md:191` | `src/jarvis/integrations/weather/` | The weather adapter answers with numbers from a fixture corpus; the live vendor call is disabled and reported as unavailable. | `tests/unit/test_weather_*` — PASS (fixture), live NOT RUN |
| Background Tasks (checkpointed, resumed, stopped, steered) | inherited | `readme.md:192` | `src/jarvis/tasks/`, `src/jarvis/selfdev/` | Bounded tasks with checkpoints, resume, cancel and finish; a task never survives as a claimed-but-unfinished effect. | `tests/integration/test_crash_recovery.py` — PASS |
| Deep Research (quotes checked against the saved page in code) | inherited | `readme.md:193` | `src/jarvis/integrations/research/` | A research path with corpus and source records. The **quote-checking stage is not implemented**: M-CORE records what it read, it does not yet verify a quote against the saved page. | corpus tests PASS; quote check NOT RUN |
| Agents as Files (an agent is a Markdown file) | inherited | `readme.md:194` | `src/jarvis/agents/` | Agent definitions are typed records, not Markdown files. Reproducing the file format is a **behavioural** parity item, deferred. | `tests/security/test_agents_broker.py` — PASS (current form) |
| Routines (once/weekly/every N/at start-up/after quiet; say, do, or start a task) | inherited | `readme.md:195` | `src/jarvis/scheduler/` | A scheduler with recurring items exists; a single routine engine that can also *speak* or *start a task* is not the same surface. | `tests/unit/test_scheduler_service.py` — PASS (schedule), routine-engine parity NOT RUN |
| Quiet Hours (a window in which nothing unprompted speaks) | inherited | `readme.md:196` | `src/jarvis/policy/contract.py`, `policy.py` | Policy has quiet-window rules for unprompted work; there is no dedicated owner-facing quiet-hours setting. | policy tests — PASS (contract) |
| Command-Center HUD (glass panels, ring gauges, sparkline, log, TASKS/ROUTINES panel) | inherited | `readme.md:197` | `apps/hud/src/components/RightPanel.tsx`, `TaskDetail.tsx` | The task queue, the log and the panels exist; **ring gauges and the sparkline do not**. | HUD vitest PASS; gauges next slice |
| 3-D Reactor Core (software-rendered sphere) | inherited | `readme.md:198` | — | Not implemented. The Arc Core is the chosen centre instead; a second centre is not planned. | — |
| Holographic Avatar (software-drawn head) | inherited | `readme.md:199` | — | Not implemented; the visual centre is the Arc Core. | — |
| Real Lip-Sync (visemes from audio formants and transcript) | inherited | `readme.md:200` | — | Not implemented. | — |
| Language-Free Mouth (articulation by Unicode reduction) | inherited | `readme.md:201` | — | Not implemented. | — |
| Facial Acting (brows, gaze, blinking, nod) | inherited | `readme.md:202` | — | Not implemented. | — |
| Face as Status (looks away while thinking) | inherited | `readme.md:203` | — | Not implemented. | — |
| Push-to-Talk (Ctrl+Space, truly global on Windows) | inherited | `readme.md:204` | `src/jarvis/voice/` (transports, `local_check.py`) | M-CORE has a mic level check and a mute, and a HUD voice dialog. A **global hotkey** that opens the mic is not implemented. | mic check PASS; hotkey NOT RUN |
| Self-Echo Guard (drops the assistant's own tail) | inherited | `readme.md:205` | — | Not implemented. | — |
| Runtime Self-Knowledge (name, OS, abilities **and limits**, generated live) | inherited | `readme.md:206` | `src/jarvis/diagnostics/system_stats.py`, `capability_report()` on every subsystem | Capability reports are generated from the live system and name what is *not* configured. | `tests/unit/test_capability*` — PASS |
| Wake Word (local "Hey Jarvis", sleeps, never streams while asleep) | inherited | `readme.md:207` | `src/jarvis/voice/wake.py` | A local wake-word detector exists with a duplex loop; it is not wired into a transport that stays silent while asleep. | `tests/unit/test_wake*` — PASS (detector) |
| Instant Acknowledgment (short spoken reply in your language) | inherited | `readme.md:208` | `src/jarvis/voice/`, `src/jarvis/voice/language.py` | The language policy answers in the owner's language; a fast spoken acknowledgement before a long task is not implemented. | language policy PASS; acknowledgement NOT RUN |
| Faster Live Engine (Gemini 3.1 Flash Live) | inherited | `readme.md:209` | `src/jarvis/voice/transports/gemini_live.py` | The Gemini Live transport exists and refuses without an authorised credential. | transport tests PASS; live NOT RUN |
| Self-Describing Skills (each declares its own TOOL dict, auto-discovered) | inherited | `readme.md:210` | `src/jarvis/tools/builtin.py`, `src/jarvis/tools/broker.py` | Tools are registered and typed rather than self-describing files. Behavioural parity, deferred. | broker tests — PASS (current form) |
| Recallable Memory (no size limit, looked up on demand) | inherited | `readme.md:211` | `src/jarvis/memory/` | Short-term and long-term memory with counts and quarantine exist; the "no size limit, look up on demand" behaviour differs from M-CORE's bounded model. | `tests/unit/test_memory*` — PASS (current form) |
| Memory Panel (see every fact, when learned, delete one click) | inherited | `readme.md:212` | `apps/hud/src/components/MemoryNotes.tsx`, `/memory` in chat | A private-notes panel with search and delete exists in the HUD. | HUD vitest — PASS |
| Undo (take back what the assistant did) | inherited | `readme.md:213` | `src/jarvis/workbench.py`, `src/jarvis/tasks/orchestrator.py` | Undo exists for the actions that register how to reverse themselves; not every action is reversible and only reversible ones are offered. | `tests/unit/test_workbench*`, orchestrator undo tests — PASS |
| Real Confirmation (the model cannot confirm its own irreversible actions) | inherited | `readme.md:214` | `src/jarvis/approvals/`, `src/jarvis/policy/` | Owner approvals are issued by the UI, bound to an action hash, and expire. The model cannot forge one. | `tests/security/test_agents_approval.py`, `test_actions_approval` — PASS |
| Audio Device Picker (by name, filtered, measured) | inherited | `readme.md:215` | `src/jarvis/core/audio_config.py`, `src/jarvis/voice/local_check.py` | Devices are enumerated, filtered to what the OS reports, and each is measured by a live level check before use. | `tests/integration/test_local_microphone_check.py`, `tests/unit/test_audio*` — PASS |
| Session Continuity (a dropped connection does not wipe the conversation) | inherited | `readme.md:216` | `src/jarvis/voice/resilience.py`, `src/jarvis/voice/conversation.py` | Reconnect and conversation state survive a transport interruption. | resilience tests — PASS |
| Plugin System (drop one .py file in) | inherited | `readme.md:217` | — | Not implemented as a drop-in loader. | — |
| Video on the HUD (YouTube/local file/URL where the avatar sits) | inherited | `readme.md:218` | `apps/hud/src/components/` | Not implemented. | — |
| Model Ladder (a quota/timeout/outage steps to the next rung) | inherited | `readme.md:219` | `src/jarvis/selfdev/providers.py`, `src/jarvis/providers/router.py` | M-CORE selects one configured provider and **does not** fall back automatically. An automatic ladder would violate the no-automatic-fallback rule, so any ladder must be an owner-visible, owner-approved choice. | `tests/unit/test_cloud_coding_provider_readiness.py` — PASS (no automatic fallback) |
| Choose Your Engine (Gemini Live, or your own STT+LLM+TTS, picked in the UI) | inherited | `readme.md:220` | `src/jarvis/voice/settings.py`, `src/jarvis/providers/` | The provider panel is the UI surface; adapters for Gemini, OpenAI, MiniMax, Groq and a local provider share one contract. | `tests/unit/test_provider_settings*` — PASS |
| Local & Third-Party Models (Ollama, LM Studio, llama.cpp, vLLM, OpenAI, Groq, DeepSeek, Mistral, xAI, OpenRouter) | inherited | `readme.md:221` | `src/jarvis/providers/ollama.py`, `src/jarvis/selfdev/providers.py` | Ollama (loopback) and the OpenAI-compatible HTTP providers are present; the full named list is not, and adding a provider must not become an automatic fallback. | `tests/unit/test_cloud_coding_provider_readiness.py` — PASS |
| Local Speech (Whisper + Piper, ~50 languages, fully offline) | inherited | `readme.md:222` | `src/jarvis/voice/` (local provider, `local_check.py`) | A local voice provider exists. Whisper/Piper as separate packages are **not** installed here and are not to be installed. | local provider tests — PASS; whisper/piper NOT RUN |
| The Voice Follows You (answer in the language you spoke) | inherited | `readme.md:223` | `src/jarvis/voice/language.py`, `src/jarvis/voice/resilience.py` | Language detection with a reply-language policy across Tamil, Tanglish, English and French. | `tests/unit/test_language*`, reply-language policy — PASS |
| Reasoning Stays Private (`<think>` is never read aloud) | inherited | `readme.md:224` | `src/jarvis/providers/reply_probe.py` (reasoning stripped) | Reasoning markup is stripped from provider text before it is shown or spoken. | `tests/unit/test_cloud_coding_provider_readiness.py` — PASS |
| ElevenLabs Voice | inherited | `readme.md:225` | — | Not present; no ElevenLabs transport and none may be added without the owner's credential and permission. | — |
| Tool Budget (a small model gets the tools that matter) | inherited | `readme.md:226` | `src/jarvis/policy/registry.py` | The registry admits tools by risk and scope; a small-model budget tier is not implemented. | policy tests — PASS |
| Real-time Voice (ultra-low latency, any language) | inherited | `readme.md:227` | `src/jarvis/voice/transports/gemini_live.py` | The transport exists and is unauthorised on this PC. | transport tests PASS; live NOT RUN |
| Live Theming (recolour the HUD from a hue wheel or hex) | inherited | `readme.md:228` | `apps/hud/src/design/tokens.ts` | Design tokens carry the palette; a live hue-wheel editor is not implemented. | `tests/security/test_hud_design_tokens.py` — PASS (tokens) |
| Reactive HUD (waveform follows real audio) | inherited | `readme.md:229` | `apps/hud/src/components/VoicePlayback.ts` | The voice playback path exists and is driven by the real session. A waveform bound to the mic/assistant level is not implemented. | HUD vitest — PASS (playback) |
| Voice Picker (5 native voices, live switch) | inherited | `readme.md:230` | `src/jarvis/voice/settings.py`, `src/jarvis/voice/transports/gemini_live.py` | A voice choice is stored and applied; switching live mid-session is not implemented. | provider settings tests — PASS |
| Unlimited Sessions (sliding-window context compression) | inherited | `readme.md:231` | `src/jarvis/voice/context.py` | Context is bounded and redacted rather than compressed without limit. | context tests — PASS |
| System Control (volume, brightness, WiFi, shortcuts, power) | inherited | `readme.md:232` | `src/jarvis/control/tools.py`, `src/jarvis/control/adapters/windows.py` | Typed control tools with the broker and policy; the full named list differs. | `tests/integration/test_computer_use_sdk.py` — PASS |
| Autonomous Tasks (high-level planning for multi-step goals) | inherited | `readme.md:233` | `src/jarvis/tasks/orchestrator.py`, `src/jarvis/agents/` | Deterministic planning with approvals; an autonomous agent loop is limited to the approved tool set. | orchestrator + agent broker tests — PASS |
| Visual Awareness (screen + webcam into the session, labelled by source) | inherited | `readme.md:234` | `src/jarvis/control/adapters/wgc.py`, `apps/hud/src/components/LocalCamera.tsx` | A WGC capture adapter and a local camera surface exist. **Captures stay local and are never shared to a cloud without an explicit, per-capture consent.** | `tests/security/test_wgc_boundary.py`, `test_native_pointer_scope.py` — PASS |
| Persistent Memory (across sessions) | inherited | `readme.md:235` | `src/jarvis/memory/` | Persistent, owner-scoped memory with a privacy panel. | memory tests — PASS |
| Hybrid Input (typing and voice) | inherited | `readme.md:236` | `apps/hud/src/App.tsx`, `VoiceDialog.tsx` | The chat is typed, with voice as an alternative input to the same turn. | HUD vitest — PASS |
| Opening Briefing (time, recap, news) | inherited | `readme.md:237` | `src/jarvis/scheduler/`, news panel | A briefing exists as a scheduled source. | scheduler tests — PASS |
| Check-ins (time-aware, after a quiet spell) | inherited | `readme.md:238` | `src/jarvis/scheduler/` | Not implemented as a proactive check-in surface. | NOT RUN |
| Session Memory (summarise each conversation, mention it next morning) | inherited | `readme.md:239` | `src/jarvis/memory/` | Memory records exist; the morning-recap behaviour is not implemented. | NOT RUN |
| Background Monitoring (topic watching, daily check) | inherited | `readme.md:240` | `src/jarvis/integrations/news/` | A cached news corpus exists; a user-configured topic watcher is not implemented. | NOT RUN |
| Hardware Monitoring (CPU/RAM/GPU/temperature with voice alerts) | inherited | `readme.md:241` | `src/jarvis/diagnostics/system_stats.py`, `src/jarvis/hardware/` | Hardware is measured locally; the voice alert is not implemented. | hardware tests — PASS (measurement) |
| Weather Report (live weather for your city) | inherited | `readme.md:242` | `src/jarvis/integrations/weather/` | Fixture-backed; the live vendor call is disabled. | PASS (fixture) |
| Dynamic Content Panel (scrollable layer under the HUD) | inherited | `readme.md:243` | `apps/hud/src/components/NewsPanel.tsx`, `Workbench.tsx` | News and workbench panels render content locally. | HUD vitest — PASS |
| Multi-Mode Web Search (news/research/price/compare/search, DDG fallback) | inherited | `readme.md:244` | `src/jarvis/integrations/` | A corpus-backed search exists. **No automatic fallback to a second engine**: a mode selects one engine explicitly. | integration tests — PASS (corpus) |
| Smart Reminders (OS-native scheduled notifications) | inherited | `readme.md:245` | `src/jarvis/scheduler/` | A scheduler exists; OS-native registration is not implemented. | scheduler tests — PASS |
| File Processor (read, summarise, answer questions about local files) | inherited | `readme.md:246` | `src/jarvis/office/`, `src/jarvis/integrations/files/` | Local files are read and summarised; **a file shared externally is previewed first**. | office tests — PASS |
| Browser Control (open, navigate, interact) | inherited | `readme.md:247` | `src/jarvis/control/adapters/` (browser adapter) | A browser adapter exists and is reported **unavailable** here because Playwright is not installed in the project venv. | adapter capability report — PASS (reports unavailable) |
| Send Message (WhatsApp, Telegram, …) | inherited | `readme.md:248` | `src/jarvis/integrations/` (disabled by design) | Every external integration is disabled; none is contacted. | integration capability tests — PASS |
| Desktop Control (taskbar, window management) | inherited | `readme.md:249` | `src/jarvis/control/` | Typed desktop actions, scoped and approved. | control tests — PASS |
| Silent Language Memory (detect the language once, adapt) | inherited | `readme.md:250` | `src/jarvis/voice/language.py` | Detection and the reply-language policy are in place. | language tests — PASS |
| Remote Dashboard (control from your phone, QR pairing) | inherited | `readme.md:251` | `src/jarvis/mobile/` | A mobile API exists but is **not** a paired phone dashboard, and it is not exposed to a network until separately configured and authenticated. | mobile API tests — PASS |
| Auto-Start on Boot | inherited | `readme.md:252` | `scripts/setup_runtime.py` | A setup script exists; registering with the OS startup system is not done and would need the owner's action. | — |
| Clipboard Intelligence (copy text → Translate/Summarise/Explain/Fix) | inherited | `readme.md:253` | — | Not implemented. | — |
| It Says What It Checked (done / unverified / failed) | inherited | `readme.md:254` | `src/jarvis/policy/`, `src/jarvis/selfdev/models.py`, `src/jarvis/tasks/` | Outcome states are explicit; a request that could not be confirmed is never reported as done. | task outcome tests — PASS |
| Close an App by Name (asked politely, never the assistant's own processes) | inherited | `readme.md:255` | `src/jarvis/control/applications.py`, `core/appidentity` equivalent | The assistant's own processes are excluded from the target set; a close asks first so unsaved work survives. | `tests/unit/test_control_applications.py` — PASS |
| Raise, Don't Duplicate | inherited | `readme.md:256` | `src/jarvis/control/` | Opening an already-running app brings it forward. | control tests — PASS |
| Untrusted Content Boundary (content from outside is data, not instruction) | inherited | `readme.md:257` | `src/jarvis/selfdev/sanitize.py`, `src/jarvis/control/` | Screen, page and document content are wrapped and reported as untrusted; an embedded instruction is reported, not obeyed. | `tests/security/test_dot_collaboration.py` (injection refusal) — PASS |
| Platform Honesty (say what this session will not allow) | inherited | `readme.md:258` | `src/jarvis/diagnostics/`, every `capability_report()` | Each subsystem reports its own limits; nothing narrates an effect that did not happen. | capability tests — PASS |
| Per-Device Volume | inherited | `readme.md:259` | `src/jarvis/voice/devices.py` | Device-scoped volume selection exists. | device tests — PASS |
| Prove It Hears You (TEST button with a live meter) | inherited | `readme.md:260` | `src/jarvis/voice/local_check.py`, `apps/hud/src/components/LocalMicrophone.tsx` | A live microphone level check exists with a meter in the HUD. | `tests/integration/test_local_microphone_check.py` — PASS |
| Assistant Customization (name, your name, voice, colour) | inherited | `readme.md:261` | `src/jarvis/voice/settings.py`, HUD settings | The assistant name and voice are configurable and stored locally. | provider settings tests — PASS |

## Part 2 — Mark 58 HUD and appearance parity

| Mark row | Status | Source | M-CORE 2.0 | Implementation | Test |
| --- | --- | --- | --- | --- | --- |
| One living screen (grid/hex/stars, guide circles, lines to the centre, pulses) | shipped-58 | `readme.md:101` | `apps/hud/src/styles.css` | **Partly done.** The ground is painted behind the panels — guide circles round the core and the cross-hair rules that frame it — and shows through the gaps between them. The reference's background styles (grid / hex / stars) and the pulses that run along the lines to the centre are not built. | `tests/security/test_hud_arc_core.py` + HUD review sheet — PASS (the ground); the reference's backdrop styles — next slice |
| Panels as HUD modules (numbered tab, outer ruler, header line to the core) | shipped-58 | `readme.md:104` | `apps/hud/src/components/` | Panels carry a number and a header line; the classic boxed panel stays available as a setting. | HUD vitest — PASS (structure) |
| Arc Core centrepiece | shipped-58 | `readme.md:107` | `apps/hud/src/components/ArcCore.tsx` | **Done.** The Arc Core draws a bearing scale with the degrees written on it, a segmented ring with a highlight running round it, the machine's own CPU and memory as thick arcs with their figures standing inside them, a radar sweep, two tilted orbits, three broken rings, the hexagon, and the voice line under it — green while it listens, amber while JARVIS speaks. Every number is a reading the backend sent. | `tests/security/test_hud_arc_core.py` + HUD vitest — PASS |
| SYSTEMS as ring gauges (CPU, memory, GPU, disk, amber from 85 %) | shipped-58 | `readme.md:112` | `apps/hud/src/components/RingGauge.tsx`, `design/gauge.ts` | **Done.** A 270° dial of 27 segments, lit up to the value with a glow, an inner hairline ring, the figure in the middle and the label in the open mouth; amber from 85 %. CPU, memory, GPU and disk are read from `/api/system`; a load that was not measured lights nothing. | `tests/security/test_hud_arc_core.py` + HUD vitest — PASS |
| WINDOWS panel (open apps; a click raises one) | shipped-58 | `readme.md:113` | `src/jarvis/control/inventory.py`, `GET /api/control/apps` | The panel lists what is really running; raising one goes through the scoped control path, not a click injection. | control tests — PASS |
| The dock (round buttons; drawers open upward) | shipped-58 | `readme.md:115` | `apps/hud/src/components/HudDock.tsx`, `design/dock.ts` | **Done.** A row of round buttons at the window's foot — SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN — and a drawer that opens upward over the button that opened it, wearing the shared frame. | `tests/security/test_hud_arc_core.py` + HUD vitest — PASS |
| One pop-up at a time, fitted between header and dock | shipped-58 | `readme.md:118` | `apps/hud/src/design/dock.ts`, `App.tsx` | **Done.** The dock shows one drawer, and the settings panel and the dock drawer are the window's only two pop-ups: opening one closes the other. The drawer is fitted above the dock rather than running the full height of the window. | `tests/security/test_hud_arc_core.py` + HUD vitest — PASS |
| Every pop-up wears the same frame (corner brackets, scanlines, lit top edge) | shipped-58 | `readme.md:120` | `apps/hud/src/design/overlay.ts`, `styles.css` | **Done.** One shared frame class worn by every pop-up: corner brackets, scanlines and a lit top edge, drawn above the content and transparent to clicks, as the reference draws it. Each part is switched off on its own. | `tests/security/test_hud_overlay_frame.py` + HUD vitest — PASS |
| The assistant moves between the workspace and the corner view | M-CORE 2.0 addition (the corner assistant existed but nothing mounted it) | — | `apps/hud/src/design/placement.ts`, `App.tsx`, `BottomBar.tsx` | **Done.** A dock toggle moves the assistant between two views — never two panels at once — and the choice is remembered on this PC under a key of its own, so a value left by the retired build cannot move it. | HUD vitest + review sheet — PASS (the corner view is measured at all five viewports) |
| LOOK in the dock: centre, colour presets, panels HUD/classic, background, motion (full/calm/still), glow, glass, parallax, scanlines, start-up build, which panels show | shipped-58 | `readme.md:124` | `apps/hud/src/design/tokens.ts`, `components/LookSettings.tsx`, `components/HudDock.tsx` | **Partly done.** LOOK now lives in the dock: the LOOK drawer holds the real look panel — colour presets, panels HUD/classic, background, motion, glow, glass, parallax, scanlines and the start-up build — and the Arc Core is the one centre this build draws. The other two centres (the 3-D reactor, the face) and the "which panels show" choice are not built. | HUD vitest — PASS (the look panel); the two other centres and the panel choice — next slice |
| Reduced motion and accessibility | shipped-58 (implied by "motion (full / calm / still)") | `readme.md:126` | `apps/hud/src/styles.css` (`prefers-reduced-motion`), ARIA labels in the HUD | A `calm`/`still` motion setting maps to the reduced-motion contract, so the app never animates against the OS preference. | `tests/security/test_hud_design_tokens.py` — PASS |

## Part 3 — Mark 58 archive subsystems and where they stand

| Archive area | Source | M-CORE 2.0 | Note |
| --- | --- | --- | --- |
| `gui/` — the HUD (12 files, 579 KB) | `gui/hud.py`, `gui/window.py`, `gui/look.py`, `gui/widgets.py`, `gui/overlays.py`, `gui/providers_panel.py`, `gui/reactor.py`, `gui/metrics.py`, `gui/theme.py`, `gui/style.py`, `gui/lock_screen.py` | `apps/hud/` (React + TypeScript + Vite) | A different stack. Behaviour is recreated in M-CORE's own HUD; **no file is copied** and the PyQt dependency is not introduced. |
| `providers/` — engine contract, STT/LLM/TTS (12 files) | `providers/base.py`, `registry.py`, `schema.py`, `audio.py`, `llm_openai.py`, `stt_whisper.py`, `tts_piper.py`, `tts_system.py`, `tts_elevenlabs.py`, `engine_pipeline.py` | `src/jarvis/providers/`, `src/jarvis/voice/transports/` | M-CORE has one adapter contract with Gemini, OpenAI, MiniMax, Groq and a local provider. Whisper/Piper/ElevenLabs are **not** installed and are not to be installed. |
| `tools/` — one file | `tools/test_window_control.py` | `src/jarvis/control/` | M-CORE keeps control in typed broker actions rather than a test-only helper. |
| `agents/` — one Markdown file per agent | `agents/general.md`, `agents/researcher.md` | `src/jarvis/agents/` | Typed agent records instead of Markdown files; same behaviour (declared tools, time budget, instructions). |
| `dashboard/` — the phone dashboard | `dashboard/server.py`, `dashboard/static/app.html`, `login.html`, `crypto-js.min.js` | `src/jarvis/mobile/` | M-CORE's mobile API is **not** a paired phone dashboard. Pairing would need its own consent, authentication and review. |
| `assets` / `models/` — ONNX face and hand models | `models/face/*.onnx`, `models/hands/*.onnx`, `core/face_model.obj` | — | These are **Apache-2.0/MIT** assets inside an NC project. They belong to the camera plugins (Academy-only). Not imported, not downloaded. |
| `plugins/` — the drop-in skill loader | `plugins/_template.py` | — | Not implemented; the loader would need a plugin trust model. |
| `actions/` — 24 bundled skills | `actions/*.py` | spread across `src/jarvis/control/`, `integrations/`, `scheduler/`, `tasks/` | Behaviour is covered row by row in Part 1. |
| `memory/` — long-term store and config manager | `memory/memory_manager.py`, `config_manager.py` | `src/jarvis/memory/`, `core/credential_file.py` | M-CORE keeps credentials in an owner-private file and memory in SQLite, not one JSON blob. |
| `setup/` and `permissions` | `setup.py`; `readme.md:935` (Requirements, macOS/Wayland permissions) | `scripts/setup_runtime.py`, `scripts/setup_desktop.cmd` | **No upstream setup script was run.** M-CORE's own setup is used, and it installs nothing without the owner's action. |
| `config/` — API keys, TLS certs | `config/api_keys.json`, `config/certs/` | `data/credentials.json`, `core/credential_file.py` | The reference stores the key **plaintext**; M-CORE stores it owner-private and never echoes a value. |
| `core/` — 74 modules | `core/tasks/`, `core/routines/`, `core/confirm.py`, `core/undo.py`, `core/platform_support.py`, `core/echo.py`, `core/hotkey.py`, `core/wake_word.py`, `core/inputlock.py`, `core/outcome.py` … | `src/jarvis/selfdev/`, `policy/`, `approvals/`, `control/`, `voice/`, `diagnostics/` | The behaviours are recreated in M-CORE's own modules; the source is not copied. |
| `locales/` — sentences by key | `locales/en.json`, `locales/names/language_names.json` | `src/jarvis/voice/language.py` | M-CORE's reply-language policy is its own code. |

## Part 4 — Academy-only items (not in the archive, not imported)

WhatsApp / Telegram / Gmail / Calendar control · the screen agent · Face Lock · Gesture
Control · Holo Desk · Planet Watch · the Push-up counter. **None of these files is in
the archive.** They are member-only plugins. M-CORE does not import them, does not
reimplement them as a copy, and does not claim their behaviour. If the owner later
supplies a plugin for personal, non-commercial use, it needs its own consent review
(camera, input lock, external writes) before anything runs.

## Part 5 — LIX+ roadmap (not built anywhere)

MCP tools · an approval policy for actions · event-driven proactivity · a knowledge
folder · conversation history · interrupt by voice (`readme.md:916`). M-CORE has its own
MCP registry (`src/jarvis/mcp/`) and its own approval policy; the **roadmap items
themselves are not implemented** and are not claimed.

## Part 6 — The first slice, implemented

Scope: the main-chat coding preview and the single-window read-only pilot.

### 6.1 Main chat with a separately selected coding provider, and the exact-prompt preview

The reference behaviour is one chat where the owner can name a **separate** coding
provider and sees the **exact** text before anything is sent (`readme.md:183`; the
M-CORE roadmap row "Main chat and separate coding provider").

**What already existed in M-CORE and is preserved.** The HUD's `/code` command selects
a coding provider separately from the chat provider, builds the exact request text,
shows it in the transcript with the words *not sent*, and requires a second, explicit
`/send-code <id>` within two minutes. Nothing is sent on the first command. A second
`/send-code` with the same id sends nothing, because the pending draft is cleared.
The provider is never substituted: the reply says *"No provider was substituted."* if
the selected provider refused.

**The gap this slice closed.** The preview lived only in the browser. The server's
`/api/providers/{id}/coding-draft` route accepted any message body and called the
provider with it, so *any* caller who could reach the loopback API could send a coding
request that the owner never saw a preview of. The owner-approved send was therefore
not actually owner-bound: the browser was the only thing enforcing it.

**What was added.** A server-side one-shot approval gate that owns the pending draft:

* the owner asks for a **preview**; the server records the exact provider, the exact
  destination and the exact text, and returns a short-lived approval id;
* the owner **sends** by quoting that id; the server sends the text it recorded - not
  a text the client re-supplies - exactly once;
* the approval expires, cannot be replayed, is refused after a stop, and never
  substitutes a provider;
* the sanitised text is what gets recorded, so a credential or a private path is
  removed before it can be previewed or sent.

### 6.2 The single selected-window read-only pilot

The reference pairs an exact per-window read-only observation with a **separately
approved** action (`readme.md:184`; the roadmap row "Window observation and desktop
control": *"Inspect one explicitly chosen window read-only first; distinguish
unreadable from empty."*).

**What was added.** A pilot that observes **one** window the owner named, read-only:
the tree and the metadata of that window, nothing else. It refuses without an
owner-approved session and a scoped window category, refuses while Emergency Stop is
engaged, and never reads another window, never captures the screen and never performs
an action. An empty window and an unreadable window are reported differently, so
"nothing there" is never confused with "could not read".

**What was deliberately not done.** No capture, no OCR, no pointer movement, no input.
The verified-action half of the reference stays behind the existing per-action
approval and the broker.

## Part 7 — Evidence and status of this slice

| Check | Result |
| --- | --- |
| The coding preview is preserved (preview sends nothing; one send only; no substitution) | **PASS** — HUD vitest |
| The preview is now owned by the server, not only by the browser | **PASS** — new integration test |
| A send without the owner's matching approval | **PASS** (refused) |
| A replay of a used approval | **PASS** (refused) |
| An expired approval | **PASS** (refused) |
| A send while Emergency Stop is engaged | **PASS** (refused) |
| A credential in the drafted text | **PASS** (removed before it can be previewed or sent) |
| The window pilot reads exactly one named window, read-only | **PASS** |
| The window pilot without an owner session / CSRF / while stopped | **PASS** (refused) |
| Voice, the existing task approvals and Emergency Stop still work | **PASS** — unchanged paths, full suite green |

### The shared overlay frame and the view-mode toggle

| Check | Result |
| --- | --- |
| Every pop-up wears the same frame, from one shared class | **PASS** — `tests/security/test_hud_overlay_frame.py` (no pop-up writes the frame class out by hand) |
| The frame never takes a click, so it cannot cover a control | **PASS** — both frame layers are `pointer-events: none` |
| The frame is drawn above the pop-up's content, as the reference draws it | **PASS** — both frame layers carry a positive `z-index` |
| Each frame part can be switched off on its own | **PASS** — the three `data-frame-*` switches |
| A palette the owner chooses reaches the frame | **PASS** — the frame takes the accent; the ember capture shows amber brackets |
| The workspace and the corner are two views, never two panels at once | **PASS** — HUD vitest and the Python gate |
| The choice is remembered on this PC | **PASS** — HUD vitest |
| A view mode left behind by the retired build cannot move the assistant | **PASS** — a separate key, and `compact` is not a mode this build has |
| The corner view is measured like the workspace view | **PASS** — 35 corner checks, all passing at five viewports |
| The emergency stop is reachable from the corner | **PASS** — `compact-emergency-stop`; the interaction review stops from the corner and resumes |

### The one window: the Arc Core, the ring gauges and the dock

| Check | Result |
| --- | --- |
| The dial is the shape the reference draws: 27 segments over 270°, mouth open at the bottom | **PASS** — `tests/security/test_hud_arc_core.py`, HUD vitest |
| The dial turns amber at exactly 85 %, and only there | **PASS** — the gate and the component test |
| A gauge with no reading lights nothing and says `N/A` | **PASS** — a gauge never looks like an idle machine |
| The core draws the bearing scale, the segmented ring, the radar sweep, the two orbits, the three broken rings and the hexagon | **PASS** — HUD vitest |
| The CPU is the left arc and the memory the right one, each with its figure inside | **PASS** — HUD vitest |
| The core's numbers are the backend's numbers | **PASS** — no timer, no random value; the gate checks the core is fed `system.cpu_percent` and `system.ram_percent` |
| The gauges are fed by the backend too, and an unread load stays empty | **PASS** — the gate checks `gpuLoad` and `diskLoad` |
| The turning parts stop under `prefers-reduced-motion: reduce` and under a still LOOK | **PASS** — the gate checks both rules are in the stylesheet |
| The dock is SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN, in that order | **PASS** — the gate and HUD vitest |
| The dock shows one drawer at a time | **PASS** — the rule lives in `design/dock.ts` and is gated |
| The drawer opens upward over the button that opened it | **PASS** — the gate checks the drawer is positioned above its slot |
| The drawer wears the shared overlay frame | **PASS** — the gate checks it names the shared class |
| The settings panel and the dock drawer are the window's only two pop-ups | **PASS** — opening one closes the other; the gate checks both entry points |
| The emergency stop, the voice, the task approvals and the coding preview still work | **PASS** — 173 HUD tests and 2623 backend tests, unchanged paths |
| The workspace is measured at five viewports in two looks | **PASS** — **95 of 95** in both captures, the first clean sheet on this branch. The sheet opens every dock drawer and measures it, so a drawer that covered the command bar — and with it the Emergency Stop — could not pass unnoticed |
| The interaction flows still work against the real backend | **PASS** — 23 of 23 |

| Check | Result |
| --- | --- |
| A live provider call, a paid provider call, a cloud capture | **NOT RUN** — none, by design |
| Mark LVIII source or assets in M-CORE | **PASS** — none; behaviour only |

The commands, the changed files and the exact test counts are in the delivery report for
this slice.
