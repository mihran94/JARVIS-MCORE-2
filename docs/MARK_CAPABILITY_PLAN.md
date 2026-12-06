# Mark LVII capability comparison for M-CORE 2.0

This is a feature inventory, not a port or a claim that the Mark archive was
independently run or validated. The owner-supplied Mark archive declares
CC BY-NC 4.0. No Mark source, assets, runtime, endpoints, credentials, or
dependencies are included. Implement comparable behaviors independently in
M-CORE because the owner intends to use it for business.

| Mark feature family | M-CORE evidence / gap | Next acceptance |
|---|---|---|
| HUD, compact overlay, command center, status, metrics and provider settings | React HUD, corner presets, mission/workflow status and 125% Windows baseline on the prior build. The HUD is a localhost page, not a native desktop overlay. | Existing CMD launch; normal Windows browser at 100/125/150/200%; Stop visible while busy; overflow and keyboard focus; not a packaged app. |
| Webcam, screen observation, avatar/visemes, media playback | Webcam preview is local and explicit; no model vision. Desktop observation contracts exist; no physical readback evidence yet. Native avatar/visemes and local media composition are later. | Explicit preview with actual Windows camera, deny, stop, disconnect and tab hide; then separate owner-approved frame preview for a future vision request. No background camera. |
| Gemini Live and alternative engines, local TTS/STT, languages, device selection, wake, echo and barge-in | Provider, policy and fixture layers plus exact input/output device selection and a local echo guard. Ordinary CMD doesn't wire live voice. | Wire opt-in native stream; local no-cost test first; Tamil/Tanglish/English/French examples, physical mute, headset recovery, measured latency and false wake tests. No fallback or paid calls without consent. |
| App open/focus, mouse, keyboard, clipboard, browser, file operations and system settings | Typed control tools, observed identities and an approved Notepad-open action; data-root file tools have independent verification. Missing x64 MFC runtime blocks owner-PC keyboard/mouse. | Open Notepad, type and save a disposable UTF-8 file and verify bytes; scope loss/Stop; then qualify each app, browser origin and action. Never grant unrestricted control or security-setting changes. |
| Background tasks, multi-step plans, routines, schedules, pause/resume and notifications | Durable tasks, approval-bound missions, checkpoint verification, workflow review, scheduler. Not a general autonomous planner; not all external effects qualified. | One independently verified workflow end to end; restart reconciliation, timezones and approval expiry before chaining more workflows. |
| Search, cited research, weather, flight-finding and browser content | Integrations are disabled by default; no qualified live general research or travel workflow. | Supported read-only retrieval, quote verification against primary sources, no browser automation on unapproved origins, no booking by default. |
| Memory, notes, undo, approvals and reconnect | Owner-reviewed memory and immutable records are in code; not all effects have an undo. | Export/correction/deletion, restart, exact authorization, safe undo proposals only where reversible, and no blind retry after an uncertain effect. |
| Phone dashboard, remote approvals, notifications and messaging | Scoped companion contracts, not an accepted phone transport or video call. Business draft routines are not sending permission. | Authenticated pairing and revocation; owner-scoped previews; separately approved outbound sends; no whole-phone control. |
| IDE, coding/developer studio, plugin/tool routing and updates | Scoped Developer Studio, typed adapters, deterministic tools and idle-safe defaults. No automatic release/deploy path. | One isolated review, actionable test result and rollback evidence; trusted tools only; approvals before merge, install or publish. |
| Creative editing, YouTube, video generation, office/business and system monitoring | Fixture-tested creative/office/publishing pieces and real local metrics. CapCut and other editor round trips are still unverified. | Disposable CapCut project, exact cut and playable export verification; no publishing, billing, or buyer communication by default. |
| Security/optical monitoring and games/updaters | Only owner-consented visible diagnostics are in scope. Continuous surveillance, blanket permissions, automatic installs/updates, and bypasses are not parity goals. | Explicit local boundaries, minimal evidence, auditable denial and emergency stop. |

Sequence: Windows sandbox and HUD acceptance, scoped desktop/Notepad workflow,
voice, app and browser workflows, then the remaining Blueprint v1.3 / Roadmap
v1.4 stages. All development stays in the existing draft PR while open. A CI pass,
mock run or checkbox is not live acceptance or owner sign-off.
