# JARVIS M-CORE 2.0 HUD master handoff

## Delivery and evidence

The existing Python/FastAPI, React/Vite and pywebview application remains the implementation foundation. Launch the native Windows window with `start_jarvis.cmd` or `run_jarvis.cmd desktop`. This document describes implemented surfaces and the remaining acceptance gates. Production readiness requires the outstanding gates below.

Ten separately rendered references are in `docs/design/hud-master/index.html`, with matching HTML and PNG files numbered 01–10. All reference states are illustrative. They carry a visible design-reference label. Their HTML is a visual reference, while the actual runtime implementation lives in `apps/hud/src`. These references use local CSS and system fonts and make no provider calls.

The supplied ZIP contains a separate React demonstration, invented provider and mission data, canned multilingual replies, fallback logic, and sample media. Its source is design input. Its in-memory execution model and partial-key masking are excluded from the runtime integration. The current backend is authoritative for dispatch, provider permissions, credential presence, spend and approval hashes.

## Final blueprint and layouts

The signature is an optical M prism inside two restrained orbital arcs. Use obsidian surfaces, cyan focus, violet planning, emerald verified outcomes, amber pending approval and red critical/stop controls. Use explicit text and icons alongside state colors.

Owner correction, 7 December 2026: ONE resizable standalone native Windows window. No navigation rail, Compact Corner, floating bubble or separate voice overlay is exposed by App. Retain unused compatibility components without exposing another app surface. The original numbered visual references are historical design input; references showing compact/overlay surfaces are superseded.

Header, bounded main area and persistent command dock occupy `auto minmax(0,1fr) auto` in a viewport-height grid. Main columns are `minmax(0,1fr) minmax(16rem,27%)`. The main pane holds the reactive core, chat/history and inline voice controls. Right contains truthful CPU/RAM, disconnected Weather, current-task selector, task details, explicit camera and approvals/activity. Computer Use and self-development open existing Workspace controls inside Settings. Provider/key configuration remains under Settings. At <=650 CSS pixels content panes reflow inside the same window; only panes scroll, never a long webpage. Short windows simplify the core and secondary chrome while retaining command and Stop.

## Component hierarchy

- App owns authenticated session, status, audit, selected task, chat turns, Settings and Voice visibility.
- TopBar owns identity, actual connection text, provider identity, date and Settings.
- LeftPanel contains task queue and system data under Settings Workspace.
- ChatTranscript renders bounded in-memory user messages and actual planner/error responses.
- TaskDetail renders exact action arguments, target, effects, expiry, action hash and evidence.
- CorePanel and CoreLens render deriveCoreState output and the M prism.
- RightPanel renders pending approvals and recorded activity.
- ControlPanel invokes existing scoped control and observation APIs.
- SelfDevPanel prepares existing change bundles. CapabilitiesPanel selects actual backend reports.
- MissionWorkflowsPanel uses existing durable missions and checkpoint review.
- BottomBar owns input, Voice launch, Send, Cancel, fullscreen and Stop/Resume.
- CompactCorner remains compatibility code, unmounted by App.
- VoiceDialog is an inline voice section in the main window, despite its legacy filename. SettingsDialog owns provider configuration, system limits, tools and workspace controls.

## Design tokens

| Role | HEX |
| --- | --- |
| Background | #060A12 |
| Surface | #0D1420 |
| Raised surface | #131D2B |
| Sunken surface | #090E17 |
| Subtle border | #1C2838 |
| Strong border | #5A7095 |
| Primary text | #E8F1FB |
| Secondary text | #9DB1C7 |
| Muted text | #6C8199 |
| Cyan | #3ECFFF |
| Violet | #9D7BFF |
| Verified success | #3DDC97 |
| Pending approval | #FFB020 |
| Critical / Stop | #FF4D5E |
| Information | #5AA9FF |

Canonical inventory is `apps/hud/src/design/tokens.ts` and `tokens.css`. Existing token tests compare both. Surface gradients are bounded decoration, never evidence of an active provider.

Use Segoe UI/system sans for Windows and multilingual fallback. Body 14–16 CSS px, primary headings 20–26 px, conversation heading responsive 1.45–2.5rem. Secondary labels 12 px minimum for new views. Avoid 11 px labels for safety content. Monospace is reserved for IDs, paths and hashes. Spacing follows 4/8/12/16/24/32/48 px. Radius follows 4/8/12 px and pills. Borders are 1 px, selected/focus accents 2 px. Overlay shadow is `0 12px 32px rgba(0,0,0,.55)`.

New icons use simple local geometric forms with accessible text. Decorative M and rings are hidden from assistive technology while the outer core has its textual state label. Avoid external asset loading. Preserve the existing open-source frontend dependency inventory.

## States and runtime bindings

`deriveCoreState` maps loading/disconnected, emergency paused, executing tasks, planned/waiting tasks and idle from authenticated status. Listening and speaking remain unavailable when the voice session has no verified live event source. The UI must never infer provider connectivity from backend connectivity.

Chat uses the existing `/api/tasks` entry point and local-command matcher. Tamil script selects locale ta. Other typed commands currently default to en. Full automatic multilingual conversational detection and streaming replies need a genuine voice/inference transport and separate acceptance. Chat history holds the latest 30 turns in React memory and is cleared by reload. It is not owner long-term memory.

Local microphone controls use GET `/api/voice/devices` and POST `/api/voice/microphone/check`. Capture occurs only after the explicit check button. The check verifies closure on mute and a fresh capture on unmute, discards frames and closes on exit. This is a finite local acceptance check. A continuous push-to-talk session, live interrupt and amplitude waveform require dedicated session lifecycle endpoints and actual capture metrics.

Provider settings use GET `/api/providers` and POST `/api/providers/{id}`. Use only provider rows returned by the backend. Keys are password inputs, posted solely to the authenticated loopback API, cleared after saving and represented only as presence. Never show any key prefix/suffix. Local Check is credential-presence validation. Model catalogs, connection round trips, fallback choices and quota figures must come from explicit backend capabilities. Gemini Live cap is 0 for this delivery. Test providers must never fall back to a billable provider.

ControlPanel uses the current session scope, adapter and exact target. Inspect, UIA tree, WGC capture and OCR remain owner-invoked operations. Display only returned evidence. Screen capture requires active window permission and a verified target. No background capture timer. Preview rendering of returned capture needs further review before adding image display. Camera preview remains a distinct video-only local surface.

Personal navigation opens actual scheduler, integration, adapter, hardware and Office reports. Google services, Maps/location, Meet and phone transport stay labelled by backend availability. CapCut, After Effects, Photoshop, Resolve, VS Code and browser workflows require per-app compatibility evidence. An app name is not proof of working automation.

## Approvals, failures and safety

Reuse current exact-action approval with owner identity, single-use hash, expiry and target scope. A dialog shows action, destination, effect, tool/version, expiry and action hash before approval. Deny never dispatches. Expired actions need fresh planning. Critical warnings use text, red icon and visible recovery action.

Emergency Stop uses the existing backend endpoint, remains enabled during unrelated busy requests and has pending feedback. Settings contains its own Stop because native dialog top-layer modality makes background controls inert. Inline voice also has Stop. Resume is explicit. Never claim undo of previously applied actions.

On backend or event-socket loss, capture permissions fail closed. Camera tracks are released, srcObject cleared and pending requests invalidated. Reconnect, Resume, mode change and drawer close need a new camera click. Capture acquisition has a five-second playback timeout.

Notification styles reuse Notice with ok, warn or error and polite status announcements. Submission failures stay in chat and in the notice. Empty states describe how to start. Loading states describe the current read. Connection errors expose recovery without invented telemetry.

## Modes, keyboard and timers

One resizable native window and optional fullscreen are exposed. Settings is an in-window modal; voice remains inline. No Compact/overlay/hide timer or simulated wake activation is exposed. F4/F11 bindings remain unverified; the existing Fullscreen button is supported. Escape closes Settings or focuses the composer from the document body. Enter sends, Shift+Enter adds a line, and IME composition cannot send.

## Motion, performance and accessibility

Timing tokens are 120/180/240 ms, easing ease-out for entrances and ease-in-out for reversible state changes. Idle core motion is disabled. Active planning/working pulse may run at 4 seconds. Reduced motion disables animation and smooth scrolling globally. Future live waveforms must reflect real samples and include a textual capture indicator. Pause decorative animation when the document is hidden. Native hidden-window and GPU profiling remain acceptance gates.

Use min 40 px primary controls, 44 px touch controls, 2 px visible focus rings with 2 px offsets. Preserve tab order, labels, dialog focus containment, Escape close and focus restoration. Never encode a critical state using color alone. Verify contrast of small muted text against final surfaces. Support 1280x720, 1920x1080, 2560x1440, 3840x2160 and ultrawide through CSS pixels. Test 100/125/150/200 percent Windows scaling with actual system settings, mixed monitors and resize. Restore the owner's 125 percent scale after acceptance.

## Priorities and completion gates

1. Preserve source, runtime credentials, zero cap, task dispatch and exact approvals.
2. Implement visuals, navigation and responsive panels over existing working components.
3. Verify component/build/browser checks and screenshot layouts.
4. Add genuine voice-session, waveform and provider-state bindings only after reviewed backend contracts.
5. Keep one window; add future attachments, notifications and model selection only with explicit capabilities.
6. Obtain real Windows acceptance for provider audio, app workflows, multi-monitor/DPI and idle performance.

Automated UI checks cover real backend task round trips, approval/stop controls, both mode layouts, shared chat, local fixture mic/mute, dialog focus/escape, synthetic camera release on socket loss/stop/mode changes and small-view dock reachability. Add regression coverage when implementing new lifecycle paths. Render the ten references and visually inspect the dashboard, compact and approval references.

Windows acceptance must verify one native window, launch from CMD, signed-in backend, no clipped primary controls, microphone selection/closure/fresh unmute, explicit camera release, stop/resume behavior, verified saved file contents and exact action approvals. Paid provider acceptance remains pending under cap 0. No production-readiness claim until these gates have evidence.

Checklist for release review

- [x] Existing application source and supplied ZIP inspected.
- [x] Ten coherent HTML/PNG visual references delivered.
- [x] Existing backend ownership and safety paths preserved.
- [x] Master handoff with event contracts, tokens and layout supplied.
- [x] One-window redesign supersedes alternative compact/overlay modes.
- [ ] Live multilingual voice and streaming accepted on Windows.
- [ ] Attachments, model selection and notification behavior accepted.
- [ ] Application-specific workflows verified for each claimed application.
- [ ] Mixed monitor/DPI and idle CPU/GPU measurements recorded.
- [ ] Owner accepts final visual design and live behavior.

## Historical verification record — before the one-window correction

Production HUD build passed. Existing 86 component tests passed. Real loopback backend/Chromium suite passed all 12 tests, including synthetic-video Emergency Stop, Resume, mode switch and capture release. During validation, the resumed synthetic preview failed to begin playback after a layout change. The camera now explicitly starts playback after mounting the stream and scrolls the preview into its pane. Playback rejection releases capture. The existing five-second fail-closed timeout remains. The component environment reports its unimplemented media-play stub while browser coverage verifies actual playback.

The native desktop was launched through the existing CMD entry point and authenticated backend status and Intelligence navigation were observed. Gemini Live cap was read from the local provider settings and verified as 0. No paid provider request was performed. Real microphone hardware acceptance, the full display matrix, live voice, idle profiling and all future mode implementations remain pending.

## Historical ZIP integration — before the owner removed navigation and compact

The supplied final desktop composition is integrated into the existing React HUD with a dedicated collapsible navigation rail, central orbital Core and transcript, right mission/approval/device surfaces, and the unified command dock. Short windows use a compact horizontal Core summary to keep chat visible. Existing task queue, telemetry and tools remain available in the bounded lower workspace. Navigation opens existing authenticated reports and controls.

Verification passed the HUD build, 86 component tests, 12 real-backend browser tests and 70 layout checks. On the owner's PC, the native CMD-launched window displayed Backend online/live. Workspace and Compact Settings opened and closed. Both modes detected Microphone (Brio 100), passed the finite capture/mute/fresh-unmute test and reported microphone closed afterward. Gemini cap was read as 0. No paid calls occurred. Live AI conversation and the ZIP's simulated wake/streaming/session displays still require real backend acceptance.

## Current local acceptance — 7 December 2026

The open native window was observed and preserved during development. Subsequent owner instruction explicitly authorises updating and restarting it. No provider requests are part of the current validation. Gemini configuration remains bound to the exact locally verified credential; spending cap remains zero, no paid fallback. Configuration readiness is distinguished from active network connection. Finite voice turns capture four seconds, close the microphone before waiting for a reply, and discard late replies after mute. Listening/thinking comes from backend phase; speaking comes from actual audio playback events. These are bounded turns, not continuous full-duplex conversation.

HUD component checks: 87 passed, including IME and stale-reply mute regressions. Real loopback backend/Chromium: 13 passed, with fixture provider/microphone responses and synthetic video only. New backend Gemini/microphone checks: 10 passed. Final exact-revision build and broader results are recorded separately in the acceptance report; earlier results are not live owner acceptance.

### Computer Use gate

Dependency probe: existing 64-bit MFC runtime present; no installation. Owner authorised one exact Notepad string and fresh workspace file. The Windows application-open action succeeded with exact action-hash approval and measured 125% DPI. The first save refused `invalid_destination` before input because the save tool only permits its `notepad-live` directory. A fresh observation before a corrected action then refused because the launched window was unavailable. No blind replay occurred. A subsequent newly approved action pair opened a new verified window and saved the exact owner-authorised Tamil string to a fresh `notepad-live/notepad-acceptance.txt`. Independent file readback matched all 48 bytes (SHA-256 `1ca8e433bea71598653e0b0ede3225c19e944730670781044260a1c8588207b5`). This is a Windows adapter harness pass, not an end-to-end native HUD natural-language goal pass. Native Tamil/Tanglish goal-to-save acceptance, in-flight Stop and post-Resume no-replay remain unverified on real Windows; simulator coverage is separate. This proves nothing about generic applications.

### Dot collaboration gate

Existing `handoff-preview` and `handoff-report` completed a local fixture round trip with task brief, blocker and evidence summary. Preview granted no approval, created no task, and report said `recorded_only`, `sent:false`. No private data was transmitted, no listener exposed and no Dot/ChatGPT API invented. This is a local protocol demonstration; actual owner-mediated exchange and any official authenticated private bridge remain unverified.

### Bounded self-development gate

A README-only improvement was prepared in a separate real worktree from the recorded base revision. Exact file-content readback and rollback to original bytes passed; the diff was retained for review. The default unverified isolation backend refused generated-code execution before launch. This is not a successful sandboxed generated-code test: that acceptance gate remains blocked until isolation is verified. Nothing was activated, pushed or merged.

Native restart smoke: updated CMD-launched window observed Backend online/live, Gemini configured Free tier and Gemini spending cap 0. Voice opened inline and detected Microphone (Brio 100). The actual local two-frame/mute/fresh-unmute diagnostic passed and ended closed; no provider call or audio upload. Separate Settings opened. No camera was activated. The full automated run is not automatically equivalent to Windows live acceptance; consult the exact report for failures and skips.

Final configured broad suite: **2394 passed, 2 failed, 34 skipped** (337.03s). Both failures are fixture symlink creation WinError 1314, not passing refusal assertions. No assertion weakened, no tests skipped to turn the run green. Production build, 87 HUD component tests and 13 real-loopback browser checks passed on the final source. Exact local acceptance evidence is recorded separately.
