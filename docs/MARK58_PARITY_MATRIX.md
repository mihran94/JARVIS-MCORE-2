# MARK-58 parity matrix for M-CORE 2.0

**Date:** 2026-12-09 (updated for the Mark-58 HUD surface slice)
**Reference:** `FatihMakes/Mark-LVIII` — <https://github.com/FatihMakes/Mark-LVIII>
**Archive audited:** `Mark-LVIII-main.zip`, SHA-256 `c3df6f929d01b56354198a14863ce593f8eb698ffca267f046270ceb9851691e`,
172 entries, extracted read-only to a temporary directory outside this repository.
**Licence of the reference:** **CC BY-NC 4.0** (FatihMakes, 2026) — non-commercial only.
**This matrix:** Mark-owned implementation, assets and Academy plugins are not
imported. M-CORE features use M-CORE's own contracts. The optional development
assets in `vendor/opencv-zoo/` are separately licensed OpenCV Zoo models: YuNet
(MIT), SFace and two MediaPipe hand models (Apache 2.0). Their original license
files and matching upstream checksums are retained. No runtime integration was
added for them.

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
| Appearance panel (centre, colour, background, motion, glow, glass, parallax, scanlines, panels shown) | shipped-58 | `readme.md:188` | `apps/hud/src/components/LookSettings.tsx`, `apps/hud/src/design/look.ts` | **Done, except the third centre.** A LOOK section that applies live and is saved locally, reachable from the dock's LOOK drawer. The centre offers the Arc Core and the 3-D Reactor, the two this build can draw for real, and **"which panels show"** is a real choice that switches a panel off entirely. The reference's third centre — the drawn face — is **unavailable**: it needs model files and plugins that are not in the archive (Part 3.2). | HUD vitest + `tests/security/test_hud_mark58_surface.py` — **PASS**; the face centre — unavailable |
| Academy plugins run unchanged | academy | `readme.md:189`; the plugins are **not** in the archive | — | Out of scope: the plugin files are member-only and are not in the archive. M-CORE will not import them. If they are ever offered separately, they run against M-CORE's own contracts, not the reference's. | — |
| Face Lock & PIN (lock until it sees you; own PIN as a hash) | academy | `readme.md:190` | — | Out of scope as a plugin. If built at all it must be a **separately consented** M-CORE feature with its own opt-in, its own recovery path and no camera use without an explicit grant. | — |
| Real Weather (numbers from MET Norway) | shipped-58 | `readme.md:191` | `src/jarvis/integrations/weather/` | The weather adapter answers with numbers from a fixture corpus; the live vendor call is disabled and reported as unavailable. | `tests/unit/test_weather_*` — PASS (fixture), live NOT RUN |
| Background Tasks (checkpointed, resumed, stopped, steered) | inherited | `readme.md:192` | `src/jarvis/tasks/`, `src/jarvis/selfdev/` | Bounded tasks with checkpoints, resume, cancel and finish; a task never survives as a claimed-but-unfinished effect. | `tests/integration/test_crash_recovery.py` — PASS |
| Deep Research (quotes checked against the saved page in code) | inherited | `readme.md:193` | `src/jarvis/integrations/research/` | A research path with corpus and source records. The **quote-checking stage is not implemented**: M-CORE records what it read, it does not yet verify a quote against the saved page. | corpus tests PASS; quote check NOT RUN |
| Agents as Files (an agent is a Markdown file) | inherited | `readme.md:194` | `src/jarvis/agents/` | Agent definitions are typed records, not Markdown files. Reproducing the file format is a **behavioural** parity item, deferred. | `tests/security/test_agents_broker.py` — PASS (current form) |
| Routines (once/weekly/every N/at start-up/after quiet; say, do, or start a task) | inherited | `readme.md:195` | `src/jarvis/scheduler/` | M-CORE supports reviewed one-time, daily and weekly local reminders in the HUD. Acknowledging a repeating entry keeps its series, and missed dates do not replay. OS delivery, speech, task execution and the other triggers remain outside this local surface. | `tests/integration/test_local_routine_recurrence.py`, HUD routine tests |
| Quiet Hours (a window in which nothing unprompted speaks) | inherited | `readme.md:196` | `src/jarvis/policy/contract.py`, `policy.py` | Policy has quiet-window rules for unprompted work. The local Routines draft saves a same-day or overnight quiet window using the PC clock. The scheduler skips only notifications with both proactive source and an explicit quiet-hours flag; exact-time owner reminder cards are unchanged. No proactive producer, OS alert, or speech delivery is added by this change. | policy tests — PASS (contract); Routines draft NOT RUN |
| Command-Center HUD (glass panels, ring gauges, sparkline, log, TASKS/ROUTINES panel) | inherited | `readme.md:197` | `apps/hud/src/components/RightPanel.tsx`, `TaskDetail.tsx`, `RingGauge.tsx`, `design/gauge.ts` | The task queue, the log and the panels exist, and the **ring gauges are now built** — a 270° dial of 27 segments with the figure in the middle and the label in the open mouth, amber from 85 %, fed by the backend's own readings. The **sparkline is still not built**: the reference's 60-sample trend strip has no M-CORE counterpart in the SYSTEMS panel. | HUD vitest + `tests/security/test_hud_arc_core.py` — **PASS** (the gauges); the sparkline — **not built** |
| 3-D Reactor Core (software-rendered sphere) | inherited | `readme.md:198` | `apps/hud/src/components/ReactorCore.tsx` | **Done.** A software-rendered sphere on a lit platform: a perspective projection at the reference's own camera distance (4.2) and pitch (17°), 5 latitudes and 6 longitudes on the sphere, 4 platform rings, and 22 motes drifting around it. It is drawn from the geometry, not from a picture, so it turns with the real state. | `tests/security/test_hud_mark58_surface.py` + HUD vitest — **PASS** |
| Holographic Avatar (software-drawn head) | inherited | `readme.md:199` | — | **Unavailable, and not faked.** The reference draws the head from `core/face_model.obj` and a viseme system; the face *detector and recogniser* ONNX models live in `models/face/` in the archive, but the plugins that consume them (`plugins/face_lock.py`) are **not in the archive**, and `gui/phrases.py` is likewise absent. A face centre would need those assets and a camera permission this build does not hold. The LOOK offers the two centres that can be drawn for real. | — |
| Real Lip-Sync (visemes from audio formants and transcript) | inherited | `readme.md:200` | — | Not implemented. | — |
| Language-Free Mouth (articulation by Unicode reduction) | inherited | `readme.md:201` | — | Not implemented. | — |
| Facial Acting (brows, gaze, blinking, nod) | inherited | `readme.md:202` | — | Not implemented. | — |
| Face as Status (looks away while thinking) | inherited | `readme.md:203` | — | Not implemented. | — |
| Push-to-Talk (Ctrl+Space, truly global on Windows) | inherited | `readme.md:204` | `src/jarvis/voice/` (transports, `local_check.py`) | M-CORE has a mic level check and a mute, and a HUD voice dialog. A **global hotkey** that opens the mic is not implemented. | mic check PASS; hotkey NOT RUN |
| Self-Echo Guard (drops the assistant's own tail) | inherited | `readme.md:205` | — | Not implemented. | — |
| Runtime Self-Knowledge (name, OS, abilities **and limits**, generated live) | inherited | `readme.md:206` | `src/jarvis/diagnostics/system_stats.py`, `capability_report()` on every subsystem | Capability reports are generated from the live system and name what is *not* configured. | `tests/unit/test_capability*` — PASS |
| Wake Word (local "Hey Jarvis", sleeps, never streams while asleep) | inherited | `readme.md:207` | `src/jarvis/voice/wake.py` | The code-only draft adds a manually armed CLI one-shot cue for standalone Hey Jarvis or Hi Jarvis using the installed local Whisper model. It closes the microphone before inference and reports ready only; there is no continuous/background detector, HUD arming, provider call, or execution authority. | `tests/unit/test_wake*` — PASS (original detector); CLI path NOT RUN |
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
| Local Speech (Whisper + Piper, ~50 languages, fully offline) | inherited | `readme.md:222` | `src/jarvis/voice/` (local provider, `local_check.py`) | A local voice provider exists. The code-only draft adds short selected WAV transcription with an already installed local Whisper engine; the transcript can be inserted for review in the normal chat, without sending it or arming attachments. Continuous offline capture and Piper are not connected. | local provider tests — PASS; WAV and chat draft NOT RUN |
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
| Remote Dashboard (control from your phone, QR pairing) | inherited | `readme.md:251` | `src/jarvis/mobile/` | A loopback-only browser dashboard pairs with desktop approval and shows task IDs and states. No network listener, QR pairing, remote phone access or PC control. | `tests/integration/test_mobile_dashboard.py` — PASS (local contract); physical phone — NOT RUN |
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
| One living screen (grid/hex/stars, guide circles, lines to the centre, pulses) | shipped-58 | `readme.md:101` | `apps/hud/src/styles.css`, `apps/hud/src/components/HudConnectors.tsx` | **Done.** The ground is painted behind the panels — guide circles round the core and the cross-hair rules that frame it — and the four backdrop styles (grid, hex, stars, plain) are painted into the workspace ground from the LOOK's own choice. From every panel a line runs at forty-five degrees into the core's ring, with a pulse travelling along it. The lines are measured from the panels that are actually on screen, so a panel switched off simply has no line. The pulse stops under `prefers-reduced-motion` and under a still LOOK. | `tests/security/test_hud_mark58_surface.py` + HUD vitest — **PASS** |
| Panels as HUD modules (numbered tab, outer ruler, header line to the core) | shipped-58 | `readme.md:104` | `apps/hud/src/styles.css` (`.panel[data-hud-index]`), `App.tsx` | **Done.** Each panel carries a numbered tab at its outer edge (01, 02, 03, 04 in reading order — the left column first, then the right), a ruler down the outer edge, and a header rule that runs from the tab towards the core. The classic boxed panel stays available as a LOOK choice. | `tests/security/test_hud_mark58_surface.py` + HUD vitest — **PASS** |
| Arc Core centrepiece | shipped-58 | `readme.md:107` | `apps/hud/src/components/ArcCore.tsx` | **Done.** The Arc Core draws a bearing scale with the degrees written on it, a segmented ring with a highlight running round it, the machine's own CPU and memory as thick arcs with their figures standing inside them, a radar sweep, two tilted orbits, three broken rings, the hexagon, and the voice line under it — green while it listens, amber while JARVIS speaks. Every number is a reading the backend sent. | `tests/security/test_hud_arc_core.py` + HUD vitest — PASS |
| SYSTEMS as ring gauges (CPU, memory, GPU, disk, amber from 85 %) | shipped-58 | `readme.md:112` | `apps/hud/src/components/RingGauge.tsx`, `design/gauge.ts` | **Done.** A 270° dial of 27 segments, lit up to the value with a glow, an inner hairline ring, the figure in the middle and the label in the open mouth; amber from 85 %. CPU, memory, GPU and disk are read from `/api/system`; a load that was not measured lights nothing. | `tests/security/test_hud_arc_core.py` + HUD vitest — PASS |
| WINDOWS panel (open apps; a click raises one) | shipped-58 | `readme.md:113` | `src/jarvis/control/inventory.py`, `GET /api/control/apps` | **The capability exists; the panel does not.** M-CORE can enumerate what is really running and raise a named window through the scoped control path — never a click injection — and the control tests pass. But this build's HUD has **no WINDOWS module** to show that list: the reference's panel is one of the five the reference offers, and M-CORE's HUD offers SYSTEMS, STATUS, TASKS, ACTIVITY and NEWS instead. The two reference panels with no M-CORE module are **WINDOWS/APPS** and **NETWORK**; the two M-CORE modules with no reference counterpart are **ACTIVITY** (the audit trail) and **NEWS** (the camera and local devices). | control tests — PASS (the capability); the HUD module — **not built, and listed as a gap** |
| The dock (round buttons; drawers open upward) | shipped-58 | `readme.md:115` | `apps/hud/src/components/HudDock.tsx`, `design/dock.ts` | **Done.** A row of round buttons at the window's foot — SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN — and a drawer that opens upward over the button that opened it, wearing the shared frame. | `tests/security/test_hud_arc_core.py` + HUD vitest — PASS |
| One pop-up at a time, fitted between header and dock | shipped-58 | `readme.md:118` | `apps/hud/src/design/dock.ts`, `App.tsx` | **Done.** The dock shows one drawer, and the settings panel and the dock drawer are the window's only two pop-ups: opening one closes the other. The drawer is fitted above the dock rather than running the full height of the window. | `tests/security/test_hud_arc_core.py` + HUD vitest — PASS |
| Every pop-up wears the same frame (corner brackets, scanlines, lit top edge) | shipped-58 | `readme.md:120` | `apps/hud/src/design/overlay.ts`, `styles.css` | **Done.** One shared frame class worn by every pop-up: corner brackets, scanlines and a lit top edge, drawn above the content and transparent to clicks, as the reference draws it. Each part is switched off on its own. | `tests/security/test_hud_overlay_frame.py` + HUD vitest — PASS |
| The assistant moves between the workspace and the corner view | M-CORE 2.0 addition (the corner assistant existed but nothing mounted it) | — | `apps/hud/src/design/placement.ts`, `App.tsx`, `BottomBar.tsx` | **Done.** A dock toggle moves the assistant between two views — never two panels at once — and the choice is remembered on this PC under a key of its own, so a value left by the retired build cannot move it. | HUD vitest + review sheet — PASS (the corner view is measured at all five viewports) |
| LOOK in the dock: centre, colour presets, panels HUD/classic, background, motion (full/calm/still), glow, glass, parallax, scanlines, start-up build, which panels show | shipped-58 | `readme.md:124` | `apps/hud/src/design/tokens.ts`, `components/LookSettings.tsx`, `components/HudDock.tsx`, `design/look.ts` | **Done, except the third centre.** LOOK lives in the dock: the LOOK drawer holds the real look panel — colour presets, panels HUD/classic, background, motion, glow, glass, parallax, scanlines and the start-up build — and **which panels show** is now a real choice: SYSTEMS, STATUS, TASKS, ACTIVITY and NEWS, each of which can be switched off, in which case the panel is **not drawn at all** rather than drawn empty. The centre offers the Arc Core and the 3-D Reactor, the two this build can draw for real. The reference's third centre — the drawn face — is **unavailable**: it needs model files that are not in the archive (see Part 3). The default panel style is now `hud`, which is the reference's own default. | `tests/security/test_hud_mark58_surface.py` + HUD vitest — **PASS** |
| The dock's status strip and shortcut hints | shipped-58 | `gui/window.py:1337-1342`, `gui/window.py:2390` | `apps/hud/src/App.tsx`, `components/HudDock.tsx` | **Done.** The dock's foot carries the reference's status items on the left — `ENGINE · <provider>`, `MIC · LIVE/MUTED/READY`, `PROTOCOL · <version>` — and the reference's hint line on the right, `F4 MUTE · F11 FULLSCREEN · ESC INTERRUPT`. Every item is a real reading: the provider and the version come from the backend (`/api/status` now publishes `version`), and the microphone state is the HUD's own. | `tests/security/test_hud_mark58_surface.py` + HUD vitest — **PASS** |
| The F4 / F11 / Escape shortcuts | shipped-58 | `gui/window.py:455-460` | `apps/hud/src/App.tsx` | **Done.** F4 mutes and unmutes the microphone through the existing `CaptureGate.set_muted`, so the capture is genuinely closed and its output discarded — not a label that changes. F11 toggles fullscreen. Escape interrupts the voice. F4 is skipped while the owner is typing in a field, and Escape from an open drawer closes the drawer instead of cutting the microphone. | `tests/security/test_hud_mark58_surface.py` + HUD vitest — **PASS** |
| Reduced motion and accessibility | shipped-58 (implied by "motion (full / calm / still)") | `readme.md:126` | `apps/hud/src/styles.css` (`prefers-reduced-motion`), ARIA labels in the HUD | A `calm`/`still` motion setting maps to the reduced-motion contract, so the app never animates against the OS preference. | `tests/security/test_hud_design_tokens.py` — PASS |

## Part 3 — Mark 58 archive subsystems and where they stand

### 3.1 The main source, module by module

The archive's `Mark-LVIII-main` tree is 126 Python files. Every module that carries a
user-visible surface is listed here, with the M-CORE path that covers it. **No Mark-authored
implementation was copied**; the M-CORE path is M-CORE's own code, written
against M-CORE's contracts. The reference's `gui/` is read for behaviour and appearance
only — PyQt6 is not introduced and the Mark side is never rendered.

| Reference module | What it does there | M-CORE equivalent | Outcome |
| --- | --- | --- | --- |
| `gui/window.py` (2 935 ln) | The main window: header, left/right panel columns, dock, drawers, the content/quiz/code-agent panels, and every cross-thread signal | `apps/hud/src/App.tsx`, `apps/hud/src/components/` | **Recreated.** The one-window workspace, the dock and its six drawers, the panels, the command bar and the settings dialog are M-CORE's own React/TypeScript. |
| `gui/look.py` (638 ln) | The LOOK surface: centre, colour, panels, background, motion, glow, glass, effects and **PANELS SHOWN** | `apps/hud/src/design/look.ts`, `apps/hud/src/components/LookSettings.tsx` | **Recreated.** Every row of the reference's LOOK is present, including "which panels show" (`MODULE_PANELS` in `design/look.ts`). |
| `gui/widgets.py` (1 529 ln) | Shared painted widgets: `RingGauge`, `HoloPanel`, `StateChip`, `StatusStrip`, `IconButton`, `ArcLogo`, `LogWidget`, `FileDropZone`, `TaskRow`, `RoutineRow` | `apps/hud/src/components/RingGauge.tsx`, `apps/hud/src/design/gauge.ts`, `apps/hud/src/components/ChatTranscript.tsx`, `apps/hud/src/components/TaskDetail.tsx` | **Recreated where the surface exists.** The ring gauge's geometry (27 segments, 270° from 225°, amber from 85 %) is measured against the reference's constants. |
| `gui/hud.py` (1 011 ln) | The HUD centre: the avatar / reactor / deck core, the state line, the waveform, the boot animation | `apps/hud/src/components/TopBar.tsx` (`CorePanel`), `components/ArcCore.tsx`, `components/ReactorCore.tsx` | **Recreated.** The state line and the two centres this build can draw are M-CORE's own SVG. |
| `gui/reactor.py` (296 ln) | `Reactor3D` — the software-rendered sphere with gyro rings and a platform | `apps/hud/src/components/ReactorCore.tsx` | **Recreated.** Camera distance 4.2, pitch 17°, 5 latitudes, 6 longitudes, 4 platform rings, 22 motes. |
| `gui/overlays.py` (1 711 ln) | Nine floating overlays: setup, customise, hue wheel, plugin manager, plugin settings, confirm, audio devices, memory, clipboard, remote key | `apps/hud/src/components/SettingsDialog.tsx`, `ControlPanel.tsx`, `CapabilitiesPanel.tsx`, `MemoryNotes.tsx`, `LookupSettings.tsx` | **Recreated in M-CORE's own settings dialog and dock drawers.** The reference's clipboard-watcher and phone-pairing overlays have no M-CORE counterpart — see Part 4. |
| `gui/providers_panel.py` (1 060 ln) | The engine/provider chooser | `apps/hud/src/components/SettingsDialog.tsx` (AI providers), `src/jarvis/providers/` | **Recreated.** The provider choice exists and is owner-scoped; it is M-CORE's own contract, not the reference's. |
| `gui/lock_screen.py` (251 ln) | Covers the window while the input lock is held | — | **Not applicable.** M-CORE has no input-lock feature; the reference's lock exists to hold the computer for a plugin, and M-CORE does not ship plugins. The emergency stop covers the owner's need. |
| `gui/theme.py`, `gui/style.py` | The palette, the accent re-derivation and the type scale | `apps/hud/src/design/tokens.ts`, `apps/hud/src/styles.css` | **Recreated.** M-CORE's own tokens, with the contrast gate the reference does not have. |
| `gui/metrics.py` | CPU, memory, network, GPU and temperature telemetry | `src/jarvis/diagnostics/system_stats.py`, `GET /api/system` | **Recreated.** The gauges read the backend's real measurements; a load that was not measured stays empty. |
| `ui.py` (303 ln) | The stable façade over the main window | `apps/hud/src/App.tsx` | **Not applicable as a separate layer** — M-CORE's HUD is one React tree with no façade indirection. |
| `main.py` (158 KB) | The entry point: the live engine, the camera page, the video page, the briefing, the quiz, the code-agent panel, the log strings | `apps/hud/src/App.tsx`, `src/jarvis/voice/transports/gemini_live.py`, `src/jarvis/selfdev/` | **Recreated where the surface exists.** The code-agent panel is M-CORE's Coding Agent. The quiz and the briefing panels have no M-CORE counterpart and are listed as unavailable. |
| `core/` (74 modules) | The service layer: tasks, routines, confirm, undo, echo, hotkey, wake word, input lock, secret store, screen view/act, cloud, weather | `src/jarvis/tasks/`, `src/jarvis/scheduler/`, `src/jarvis/policy/`, `src/jarvis/approvals/`, `src/jarvis/control/`, `src/jarvis/voice/`, `src/jarvis/diagnostics/`, `src/jarvis/selfdev/` | **Recreated behaviour by behaviour.** Each is covered row by row in Part 1; no source is copied. |
| `core/avatar.py`, `core/avatar_mesh.py`, `core/viseme.py` | The software-drawn head, its mesh and its mouth shapes | — | **Unavailable.** The face models are Academy-only assets; the consuming plugins are not in the archive. The Reactor replaced the face as the second centre. |
| `actions/` (24 bundled tools) | browser, code helper, computer control, desktop, dev agent, files, reminders, routines, search, window control, video, weather … | spread across `src/jarvis/control/`, `src/jarvis/integrations/`, `src/jarvis/scheduler/`, `src/jarvis/tasks/`, `src/jarvis/selfdev/` | **Recreated where M-CORE already had the capability**; each row is in Part 1. The reference's `game_updater.py`, `flight_finder.py` and `youtube_video.py` have no M-CORE counterpart. |
| `providers/` (12 files) | The engine contract, STT, LLM and TTS engines | `src/jarvis/providers/`, `src/jarvis/voice/transports/` | **Recreated.** M-CORE has one adapter contract with Gemini, OpenAI, MiniMax, Groq and a local provider. Whisper, Piper and ElevenLabs are **not** installed and are not to be installed. |
| `core/tasks/`, `core/routines/` | The background-task scheduler and the routine engine | `src/jarvis/tasks/`, `src/jarvis/scheduler/` | **Recreated.** Part 1 records the behavioural differences that remain. |
| `dashboard/` | A local HTTPS dashboard with phone pairing and a remote key | `src/jarvis/mobile/` | **Recreated in part.** M-CORE's mobile API is **not** a paired phone dashboard; pairing would need its own consent, authentication and review. |
| `memory/` | The long-term store and the config manager (which holds the LOOK defaults) | `src/jarvis/memory/`, `src/jarvis/core/credential_file.py` | **Recreated.** M-CORE keeps credentials in an owner-private file and memory in SQLite, not one JSON blob. |
| `plugins/` | The drop-in skill loader and its template | — | **Not implemented.** The loader would need a plugin trust model; the archive ships no real plugin either. |
| `agents/` | One Markdown file per agent | `src/jarvis/agents/` | **Recreated in typed form.** M-CORE keeps typed agent records, not Markdown files. |
| `locales/` | Interface sentences by key, and the speech-language names | `src/jarvis/voice/language.py` | **Recreated.** M-CORE's reply-language policy is its own code. |
| `config/`, `setup.py`, `tools/` | The API-key file, the setup script, one window-control test | `src/jarvis/core/credential_file.py`, `scripts/setup_runtime.py`, `src/jarvis/control/` | **Recreated.** **No upstream setup script was run.** The reference stores the key plaintext; M-CORE stores it owner-private and never echoes a value. |

### 3.2 The models and assets actually present in the archive

| Path | Bytes | Status here |
| --- | --- | --- |
| `models/face/face_detection_yunet_2023mar.onnx` | 232 589 | Present in the archive, **not imported** (MIT). |
| `models/face/face_recognition_sface_2021dec_int8.onnx` | 9 896 933 | Present in the archive, **not imported** (Apache-2.0). |
| `models/face/LICENSE-SFace-Apache-2.0.txt`, `LICENSE-YuNet-MIT.txt`, `NOTICE.md` | 11 358 / 1 085 / 843 | The licences and notices stay with their models; nothing was copied out. |
| `models/hands/handpose_estimation_mediapipe_2023feb.onnx` | 4 099 621 | Present in the archive, **not imported** (Apache-2.0). |
| `models/hands/palm_detection_mediapipe_2023feb.onnx` | 3 905 734 | Present in the archive, **not imported** (Apache-2.0). |
| `models/hands/LICENSE-Apache-2.0.txt`, `NOTICE.md` | 11 357 / 792 | As above. |
| `core/face_model.obj` | 25 286 | The canonical face mesh the avatar needs — **not imported**. |
| `config/jarvis.ico` | 72 927 | **Not imported.** M-CORE keeps its own icon. |
| `core/prompt.txt` | 11 405 | M-CORE has its own system prompt; the reference's is **not imported**. |

**Referenced by the archive but missing from it** — this is a gap in the archive's own
composition, and it is why the face centre is unavailable rather than merely unimplemented:

| Missing file | Referenced at | Consequence |
| --- | --- | --- |
| `plugins/face_lock.py` | `models/face/NOTICE.md:1` | The face models have no consumer in this tree. |
| `plugins/_hands.py` | `models/hands/NOTICE.md:1,6` | The hand models have no consumer in this tree. |
| `gui/phrases.py` | `gui/lock_screen.py:193` | Imported inside a `try/except`, so the reference's lock screen degrades to English. |
| `face.png` | `main.py:3077` | Vestigial — the path is threaded to `HudCanvas.__init__` and never read. |

### 3.3 Areas, groups and large-but-peripheral modules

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

**Large modules acknowledged as out of scope, not silently skipped.** These are
behaviourally large in the reference but carry no distinct user-visible surface beyond
the ones listed above: `actions/browser_control.py` (1 295 ln),
`core/cloud.py` (2 581 ln), `core/screenview.py` (2 715 ln), `core/screenact.py`
(1 521 ln), `actions/dev_agent.py` (1 432 ln), `actions/computer_settings.py`
(1 197 ln), `dashboard/server.py` (1 153 ln), `providers/engine_pipeline.py` (1 034 ln),
`core/appidentity.py` (906 ln), `actions/game_updater.py` (966 ln),
`actions/file_processor.py` (835 ln), `core/gemini.py` (770 ln),
`providers/_tests.py` (920 ln), `core/code_checks.py` (643 ln),
`actions/file_controller.py` (643 ln), `actions/code_helper.py` (502 ln),
`actions/open_app.py` (491 ln), `actions/video_player.py` (530 ln),
`providers/tts_piper.py` (467 ln), `core/tasks/engine.py` (449 ln),
`actions/window_control.py` (422 ln), `providers/llm_openai.py` (635 ln),
`providers/tts_system.py` (378 ln), `actions/youtube_video.py` (379 ln),
`providers/stt_whisper.py` (316 ln), `actions/web_search.py` (386 ln),
`core/tts.py` / `core/stt.py` (368 / 82), `core/llm_client.py` (511),
`actions/flight_finder.py` (339), `actions/send_message.py` (375),
`providers/audio.py` (158).

### 3.4 Reference labels and shortcuts that this build reproduces

Every string below is reproduced in M-CORE's own source, at the path named.

| Reference string / key | Reference source | M-CORE path | Reproduced |
| --- | --- | --- | --- |
| `ENGINE · {engine}` | `gui/window.py:1337` | `apps/hud/src/App.tsx` (dock status) | **Yes** — the provider name is the backend's. |
| `MIC · MUTED` / `MIC · LIVE` | `gui/window.py:1339-1340` | `apps/hud/src/App.tsx` | **Yes** — plus `MIC · READY` when the capture is idle. |
| `PROTOCOL · LVIII` | `gui/window.py:1342` | `apps/hud/src/App.tsx`, `src/jarvis/api/server.py` | **Yes, with M-CORE's own protocol** (`PROTOCOL · 0.2.0`), because M-CORE's protocol is not LVIII. |
| `F4 MUTE  ·  F11 FULLSCREEN  ·  ESC INTERRUPT` | `gui/window.py:2390` | `apps/hud/src/App.tsx` | **Yes, verbatim.** |
| Dock buttons `SETUP` `CONTROLS` `LOOK` `PLUGINS` `MEMORY` `SCREEN` | `gui/window.py:2368-2385` | `apps/hud/src/design/dock.ts` | **Yes, in the same order.** |
| `F4` mute · `F11` fullscreen · `Escape` interrupt | `gui/window.py:455-460` | `apps/hud/src/App.tsx` | **Yes**, all three working. |
| `PANELS SHOWN` | `gui/look.py:652` | `apps/hud/src/components/LookSettings.tsx` | **Yes** — over the panels this build has: SYSTEMS, STATUS, TASKS, ACTIVITY, NEWS. |
| `CENTRE` = `ARC CORE` / `REACTOR` / `FACE` | `gui/look.py:567` | `apps/hud/src/design/look.ts` (`CENTRES`) | **Two of three.** `FACE` is unavailable (see 3.2). |
| `PANELS` = `HUD` / `CLASSIC` | `gui/look.py:600` | `apps/hud/src/design/look.ts` | **Yes**, with `hud` as the default, as in the reference's own `UI_LOOK_DEFAULTS`. |
| `BACKGROUND` = `GRID` / `HEX` / `STARS` / `PLAIN` | `gui/look.py:601-602` | `apps/hud/src/design/look.ts`, `styles.css` | **Yes**, all four painted into the ground. |
| `MOTION` = `FULL` / `CALM` / `STILL` | `gui/look.py:603` | `apps/hud/src/design/look.ts` | **Yes** — `still` stops every animation, including the connector pulse. |
| Ring gauge: 27 segments, 270° from 225°, amber from 85 % | `gui/widgets.py:976-1006` | `apps/hud/src/design/gauge.ts`, `components/RingGauge.tsx` | **Yes.** |
| Reactor: camera 4.2, pitch 17°, 5 latitudes, 6 longitudes, 22 motes | `gui/reactor.py:39-96` | `apps/hud/src/components/ReactorCore.tsx` | **Yes.** |
| `EMERGENCY STOP` | M-CORE's own surface | `apps/hud/src/components/BottomBar.tsx` | **Yes** — preserved, and reachable from the corner view too. |
| `MIC ACTIVE` / `MIC MUTED`, `INTERRUPT` | `gui/window.py:1648-1654` | `apps/hud/src/components/BottomBar.tsx` | **Yes**, with M-CORE's own wording (`Mic Off`, `Interrupt`). |
| `CODE AGENT — {folder} · {model}` | `gui/window.py:2047` | `apps/hud/src/components/SelfDevPanel.tsx` | **Yes** — M-CORE's Coding Agent, over its own project path. |

**Deliberately not reproduced, with the reason.** `🔒  LOCKED` (the input lock exists
only to hold the computer for a plugin M-CORE does not ship) · `⚙  CUSTOMISE ASSISTANT`
(the assistant's name and voice are M-CORE's own settings, not the reference's) ·
`🎧  AUDIO DEVICES` and `🎙  WAKE WORD` (M-CORE's own voice settings surface covers
the same ground with its own contracts) · `◈  CLIPBOARD DETECTED` (a clipboard watcher
is a capture surface; M-CORE does not watch the clipboard) · `◈  REMOTE ACCESS` (phone
pairing is not in this build) · the `QUIZ` and `BRIEFING` panels (no M-CORE
counterpart) · `PANELS SHOWN` → `APPS` (the reference's label for its `windows` key;
M-CORE has no window-listing panel, so the key and the label are not reproduced).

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
| The emergency stop, the voice, the task approvals and the coding preview still work | **PASS** — 193 HUD tests and 2633 backend tests, unchanged paths |
| The workspace is measured at five viewports in two looks | **PASS** — **105 of 105** in both captures. The sheet opens every dock drawer and measures it, so a drawer that covered the command bar — and with it the Emergency Stop — could not pass unnoticed. It also counts the lines drawn from the numbered modules to the centre, which is what caught the connector defect described above |
| The interaction flows still work against the real backend | **PASS** — 23 of 23 |

### The one window: modules, connectors, panels shown, dock status

The Mark-58 surface in M-CORE's own source, verified against the real backend.

| Check | Result |
| --- | --- |
| Every panel carries a numbered tab, and the numbers are unique and contiguous in reading order (01, 02, 03, 04) | **PASS** — `tests/security/test_hud_mark58_surface.py` |
| The tab, the outer ruler and the header rule are all drawn on the panel | **PASS** — the gate checks the three rules exist in the stylesheet |
| The panels render as HUD modules by default, as the reference's own `UI_LOOK_DEFAULTS` does | **PASS** — `DEFAULT_LOOK.panels` is `hud`; HUD vitest |
| A line runs from every numbered module to the core's ring, measured from the DOM rather than hard-coded | **PASS** — `apps/hud/src/__tests__/HudConnectors.test.tsx` (runtime) and the UI review sheet, which now counts the drawn lines against the numbered modules at every viewport. The first version of this work was **wrong**: the component refused to render the element it measured from until it had lines to draw, so it measured nothing and drew nothing, and a gate that only read the source passed anyway. It is fixed and the evidence is now runtime |
| The pulse travels along the line, and stops under `prefers-reduced-motion` and under a still LOOK | **PASS** — the sheet counts a pulse on every line at runtime; HUD vitest checks a still look draws no pulse |
| The four backdrop styles (grid, hex, stars, plain) are painted into the workspace ground | **PASS** — the gate checks the backdrops are painted into `.mark-workspace` |
| "Which panels show" reaches the drawing: a panel switched off is not drawn at all | **PASS** — the gate checks the module gate is used by the panels |
| The dock's status strip is real: `ENGINE · MOCK`, `MIC · READY`, `PROTOCOL · 0.2.0` | **PASS** — the gate checks the dock is fed `status.provider`, the mute state and `status.version` |
| `/api/status` publishes the version, so `PROTOCOL` is not a made-up string | **PASS** — `src/jarvis/api/server.py` |
| The shortcut hints are the reference's own line, verbatim | **PASS** — the gate checks the exact string |
| F4, F11 and Escape are real, global shortcuts | **PASS** — the gate checks the handlers; F4 mutes through `CaptureGate.set_muted` |
| The Reactor is drawn from geometry, not from a picture | **PASS** — the gate checks the component's own projection constants |
| The module choice survives a stored look that predates it | **PASS** — HUD vitest: an unknown or older look leaves every panel on |
| The emergency stop, the approvals and the voice still work | **PASS** — the full backend suite and the HUD suite, unchanged paths |

### What was directly seen in the open native app

The native Windows app was launched from this checkout with an isolated profile and the
mock provider, and the screenshots below are the running app, not a browser.

| What | Seen | Result |
| --- | --- | --- |
| Window title | `JARVIS M-CORE 2.0` in the native title bar and the WebView2 document | **PASS** |
| The HUD | The module tabs **01, 02, 03, 04**, the outer rulers, the header rules, the grid ground, the Arc Core with its bearing scale and the CPU/memory arcs, the SYSTEMS ring gauges, the STATUS and TASKS panels, and COMMUNICATIONS on the right | **PASS** |
| Dock interaction | Clicking **LOOK** opened the drawer **upward over its own button**, showing the real look panel — Centre (Arc Core / Reactor), Colour, and the rest — with a Close button | **PASS** |
| The second centre | Clicking **Reactor** in the LOOK drawer replaced the Arc Core with the software-rendered sphere; clicking **Arc Core** restored it | **PASS** |
| The dock's status and hints | `ENGINE · MOCK`, `MIC · READY`, `PROTOCOL · 0.2.0` on the left of the foot, `F4 MUTE · F11 FULLSCREEN · ESC INTERRUPT` on the right | **PASS** |
| F4 | The dock's microphone line changed `MIC · READY` → `MIC · MUTED`, and back on a second press | **PASS** |
| Compact view | The **Corner** button moved the assistant to the corner overlay, keeping Emergency stop and an **Open workspace** button | **PASS** |
| Emergency Stop | Reachable from the command bar and from the corner; pressing it gave the `PAUSED` badge and the honest report *"Emergency stop engaged. 0 task(s) cancelled; 0 in flight and not undone."*, and **Resume execution** restored it | **PASS** |
| The project / Coding Agent flow | Settings → Workspace → **Self-development** shows the Coding Agent over the real project path (`…\JARVIS M-CORE 2.0\jarvis-mcore-2-mark58`), the provider chips (`codex not_authorised`, `gemini not_authorised`, …), **Blueprint checks needing evidence (52)** and **Recorded automated tests (12)** | **PASS** |
| "Which panels show" | The LOOK section in Settings carries the choice over SYSTEMS, STATUS, TASKS, ACTIVITY and NEWS | **PASS** |

**Not verified in the native app, and not claimed.** A live microphone (the mock profile
has no capture device, so the voice panel reports *"Voice engine: Unavailable"*); a
live or paid provider call; the Gemini live transport; the drawing of a real face
centre; and the reference's phone dashboard. The native window's own WebView2 is not
scriptable — `desktop.py` sets `REMOTE_DEBUGGING_PORT = None` deliberately — so the
interaction checks above were made with real mouse and keyboard events at the
coordinates the window's own accessibility tree reported, and each result was confirmed
from a screenshot of the running app.

| Check | Result |
| --- | --- |
| A live provider call, a paid provider call, a cloud capture | **NOT RUN** — none, by design |
| Mark LVIII source or assets in M-CORE | **PASS** — none; behaviour only |

The commands, the changed files and the exact test counts are in the delivery report for
this slice.

## PR #12: Subsequent M-CORE implementation

Reference pinned to [the Mark LVIII README at 87ae1c6](https://github.com/FatihMakes/Mark-LVIII/blob/87ae1c6c50acbbee19020fe646b0f04512a70635/readme.md).
The section-by-section inventory above is a comparison, not release acceptance.
Do not infer that a reference capability or Academy-only plugin has shipped
from its appearance in the README.

- **Voice and devices:** Gemini remains the default voice transport subject to
  owner consent and the free-tier gate. M-CORE now offers an explicit reported
  Gemini microphone in Settings, shares the selection with the local check
  and live turn, and refuses to substitute another mic if it is missing.
  F4 blocks acquisition until unmuted; unmuting never starts capture. A
  completed WAV is the fallback when streamed PCM could not play.
- **HUD and execution:** Native CMD startup uses local workflows, not the
  mock. The core has a collapsible cached news tray and Tasks shows actual
  Main Agent evidence. System status and approved snapshot are independent
  local workflows, not arbitrary task automation.
- **Remaining acceptance:** real Tamil/Tanglish capture and speaker output,
  headset removal on Windows, local wake and hold-to-talk, broader window and
  app control, offline STT/TTS, remote companion, biometric lock, advanced
  research, routines, and the optional external plugins retain their separate
  readiness and permission gates. No extra model, runtime or plugin was imported.

## Local continuation: Windows tiles, public search, and quote evidence

The Windows inventory calls the existing permission-gated Windows adapter only
after the owner clicks **List open apps**. It does not read window contents,
focus apps, or substitute a simulator.

The public web-search command previews a fixed destination and exact query.
Only an owner click requests navigation. Search results are not collected into
JARVIS by that command. See [the search preview contract](PUBLIC_WEB_SEARCH_PREVIEW.md).

The separate `/quote-check` command matches literal text against text files
already staged in the HUD and shows matching filenames and line numbers. It
does not upload source data or establish whether a matched claim is true.
This is one part of a research workflow, not broad research parity.

The separate `/recall <phrase>` command reads only the existing private-note
store and surfaces up to three local matches in the HUD. It does not import
reference app memory, store new facts, or forward notes into a model prompt.

`/source-search <topic>` ranks matching lines from staged source text by
matching words and shows up to five actual excerpts with local filenames and
line numbers. This produces no synthesized claims and makes no web request.

Settings → Workspace → Routines exposes an explicit read of the existing
durable local schedule. It does not fire overdue items or enable a notification
channel. Scheduling controls and live reminder delivery remain separate.

**Stage clipboard text** reads the clipboard only after an explicit click in
Files &amp; folders, follows the existing attachment size limits, and switches
off attachment sending. It is not a background clipboard monitor.

The single main **Settings** entry replaces the redundant Setup drawer and
moves to the bottom dock. Existing direct Controls, Look, Plugins, Memory,
and Screen views remain. The header now shows identity, time, and status
without a second settings trigger.

Use the [source checklist](MARK58_SOURCE_CHECKLIST.md) to track the reference
from its first tracked file to its last. The checklist is not feature acceptance.

Routines can also explicitly save a one-time owner reminder and confirm
cancellation of a still-scheduled owner reminder. It uses the existing durable
scheduler rows and does not enable background delivery or repeat automatically.

**Read reply locally** is a manual output-only path. It plays only an already
installed system voice matching the language selected for that reply. A missing
language or engine leaves the answer in chat; it does not switch to a different
voice or send text. This does not capture speech, verify audible Windows
playback, implement Piper, or prove Roman Tanglish pronunciation.

Windows app tiles can prepare a **focus-only** task for a selected native
window, using the existing typed Windows control tool with close set to false.
The tile never executes the action. The existing permission gate, Task review,
any required owner approval, explicit Run, and fresh native identity check
remain the only execution route. No Windows acceptance is claimed.

The running HUD now has an in-app **Due reminders** inbox for scheduled
owner reminders. Reading it does not mark a reminder delivered; it remains
until the owner confirms dismissal. The inbox suppresses readings while
hidden or Emergency Stop is active. It does not send notifications when
JARVIS is closed, dispatch OS notifications, or play speech.

**Hold to talk in this window** is an off-by-default foreground control.
The hold path uses a fresh turn ID, records locally with a six-second cap,
and needs an explicit release before it can request one Gemini reply.
A release processed before the device opens, timeout without release,
window loss during capture, F4, or Stop aborts instead of forwarding it.
The normal Mic conversation path is unchanged. This is not a global
Windows hotkey or acoustic wake-word mode; real device timing and audio
remain unverified in the coding-only branch.

Voice &amp; devices now has a code-only **Local WAV transcription** draft
for an explicitly chosen short 16 kHz, mono, 16-bit PCM WAV. It requires the
optional faster-whisper package in JARVIS's Python environment and an already
installed converted model, including its tokenizer, in the app data root's
`offline-models/whisper` folder. There are no downloads or automatic
provider fallbacks. The fixed local worker is bounded, can be cancelled by
Emergency Stop, and returns a transcript without adding it to chat or memory.
This is not live microphone recognition, acoustic wake, or verified Tamil /
mixed Tanglish acceptance.
