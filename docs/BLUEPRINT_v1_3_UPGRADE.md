# JARVIS M-CORE 2.0 — Blueprint v1.3 Upgrade Addendum
Date: 2026-12-05
Status: approved direction translated into requirements; implementation and live acceptance not claimed.

## 1. Scope and authority
This addendum extends JARVIS_MCORE_2_0_MASTER_BLUEPRINT_v1_2.md and COMPLETE_EXECUTION_ROADMAP_v1_3.md. It is not a replacement source package. Read both baseline documents alongside it; earlier security, privacy, language, tool-broker, isolated self-development and Windows CMD requirements continue to apply. Where this addendum refines product behavior or acceptance, use the more specific requirement here.

Continue the existing mihran94/JARVIS-MCORE-2 project, preserving implemented work. Give M-CORE 2.0 its own design identity. Do not import legacy JARVIS-AI code or runtime data as part of this work. The owner previously authorised source integration into main; this document does not revoke that instruction or independently authorise installations, provider spending or deployment. Inspect current remote, branch, PR and CI before implementation. This revision makes no claim about their current state.

## 2. Product direction
A dependable personal desktop assistant: understand a natural goal, ask only material clarifications, propose a bounded plan, execute authorised actions, verify the result, and explain what happened in the spoken language. HUD labels remain English. First acceptance languages: Tamil, Tanglish, English and French.

Keep the modular monolith and central policy/tool broker. Expand capability through versioned adapters and tested workflows. Broad feature coverage follows proof of useful daily missions. Mock, configured, automated-tested and live-verified are distinct states.

## 3. New and refined requirements
| ID | Priority | Required behavior | Evidence |
|---|---|---|---|
| UX-01 | P0 | Original M-CORE design system and compact/full workspace modes | Token inventory, rendered UI, screenshots and viewport tests |
| UX-02 | P0 | Accurate states, clear approvals, interruption and recovery controls | Backend-driven UI tests including disconnect and stale state |
| INT-01 | P0 | Natural goal to typed plan using one authorised real provider | Paraphrase/ambiguity suite and recorded live missions |
| MIS-01 | P0 | Durable mission checkpoints, partial results and safe resume | Process restart, disconnect, cancellation and uncertain-effect tests |
| ADP-01 | P1 | Versioned adapter contracts and capability discovery | Schema and compatibility tests; unsupported versions rejected |
| SKILL-01 | P1 | Reviewable reusable workflows learned from successful missions | Owner review, parameter validation, version, disable/delete and regression tests |
| COMP-01 | P1 | Evidence-backed application compatibility register | App/adapter version, tested actions, date, limits and evidence |
| SETUP-01 | P0 | Guided local configuration and actionable diagnostics | Fresh setup walkthrough, invalid credentials/device and recovery tests |
| QUAL-01 | P0 | Release decisions based on verified missions | Reproducible mission register and measured quality report |

These extend CORE, UI, VOI, WIN, CTRL, MEM and DEV requirements rather than creating duplicate engines.

## 4. HUD and UI product specification

### Visual identity
Build a distinctive, restrained technical workspace. Proposed initial palette: deep navy background, layered graphite surfaces, cyan primary state accent, violet secondary accent, amber warning and red destructive action. Confirm actual color pairs meet contrast requirements; these are design directions, not a finished contrast audit. Avoid excessive glow, tiny text, dense decorative rings or animated fake telemetry.

Define shared tokens for colors, spacing, typography, radii, borders, elevation, motion and focus. Use one coherent icon family with labelled controls. Use a readable system/UI font stack with Tamil and French glyph support; do not download fonts automatically. Use tabular numbers for resource/cost figures. Make all interaction states explicit: default, hover, focus, active, selected, disabled, loading and error.

Use a 4/8 px spacing rhythm; target body text 14–16 CSS px, primary actions at least 40 px high and touch actions at least 44 px. Validate hierarchy at actual desktop scaling rather than shrinking text to fit. Reserve red for stop/destructive/error and pair it with words/icons; never encode status with color alone.

### Two modes
1. Compact corner assistant: owner-selectable corner with bottom-right as initial preference; show name, listening/privacy state, current task summary, microphone, interrupt and emergency stop. Expand to review details. Persist placement within valid work area and recover when monitors change. No auto-dismiss may cancel a task or approval.
2. Mission workspace: expandable/fullscreen view for plans, tasks, approvals, files, evidence and settings. The same task and session state drives both modes. Keep command entry, mic state and emergency stop reachable.

### Workspace hierarchy
- Header: JARVIS M-CORE 2.0, local date/time, connection, provider and profile.
- Primary area: current goal, understandable plan, active step, progress derived from recorded steps, next required owner action, verified result.
- Task area: queue, running/paused/blocked tasks, checkpoints and history.
- Supporting panels: actual system measurements, communication, memory, capabilities and configured integrations. News/weather show Not configured until enabled.
- Voice area: explicit Idle / Listening / Thinking / Speaking / Working / Paused / Disconnected states. Only microphone-derived visualisation may imply audio capture; decorative animation must be distinguishable.
- File staging: selected file list, type/size, remove control, proposed use and cloud destination when applicable. Drop alone never reads, executes or uploads.
- Settings: microphone/speaker, language behavior, provider/budget, scoped permissions, appearance/reduced motion, data retention and diagnostics.

The primary task should dominate. Supporting panels may collapse or move to tabs/drawers at narrower widths. Do not force every module onto the first screen.

### Approvals and control
Show action, destination/app/origin, data leaving the device, file changes, estimated cost or uncertainty, scope and expiry. Approve and Deny must be visually distinct; no preselected acceptance. Routine R1 work may use owner-granted bounded session permissions; consequential actions still follow the existing exact-approval policy.

Separate Stop speaking, Cancel task and Emergency stop. Emergency stop remains reachable without opening a drawer, scrolling or dismissing a modal. Show live controller/app/tab and manual takeover. Disconnect must show state as stale, prevent accidental duplicate dispatch and explain reconciliation.

### Motion and accessibility
Transitions should explain actual state changes; provisional durations 120–240 ms for simple controls. Avoid continuous high-cost effects in Lite mode. Reduced-motion mode removes nonessential motion. Preserve focus, keyboard navigation, accessible labels, screen-reader status announcements and text alternatives. Target WCAG 2.2 AA and verify the applicable criteria; this is a target, not a conformance claim.

### Required UI evidence
Test full workspace at 1280×720, 1366×768, 1920×1080 and 2560×1440 CSS px, plus a 390 px responsive fallback. Test Windows scaling at 100%, 125%, 150% and 200% separately from browser viewport emulation. Test multiple monitors/DPI when available; mark unavailable hardware checks NOT RUN.

Pass criteria:
- No unintended horizontal overflow, clipped labels, hidden action buttons or overlapping panels.
- Long Tamil/English/French messages, long paths, large task queues and large fonts remain usable.
- Intentional scrolling has visible affordances; sticky controls do not cover content.
- Compact mode fits within the work area; expanded panels retain the current task.
- Approvals, disconnect, denial, errors, empty states, loading, stale metrics and unavailable integrations are usable.
- Screenshots and DOM assertions cover each major state; screenshot changes receive human review, never automatic baseline acceptance.
- A real backend task goes from plan through approval to verified output in both modes.
- Publish a UI review sheet showing rendered screens, viewport, build commit, remaining visual defects and accessibility results.

Create the design tokens, component/state inventory and representative rendered screens before expanding all panels. Review on the owner’s actual Windows screen during live acceptance. A screenshot alone does not establish interaction quality.

## 5. Intelligence and mission continuity
INT-01: use a structured, validated plan with preconditions, tools, targets, limits and verification steps. Ask when ambiguity changes destination, irreversible effect, privacy exposure or cost. Do not repeatedly clarify harmless implementation details. Treat provider output as untrusted; only the broker executes.

Initial evaluation set: 10 intents × 3 paraphrases × 4 languages = 120 utterances. Keep some examples held out from prompt tuning. Include mixed Tamil/English, incomplete requests, missing tool capabilities and malicious page content. Separate speech recognition, language detection, intent correctness, plan validity and task success.

MIS-01: persist the plan version, completed steps, evidence and pending approvals. On restart or reconnect, validate current external state and approval scope/expiry. Automatically resume only safe/idempotent authorised work. Uncertain sends, uploads and submissions enter NEEDS_RECONCILIATION. Never invent rollback for effects that cannot be undone. Provide a partial-result summary and exact next step.

## 6. Extensibility and learning
ADP-01: adapters declare contract/schema version, capabilities, supported platforms, health, cancellation, verification method, required scopes, cost semantics and typed errors. Pin validated versions; reject incompatible adapters and report the reason. No silent provider change or automatic installation/update. Add migration and backward compatibility tests.

SKILL-01: after a successful mission, JARVIS may propose a reusable workflow with typed parameters, scope, permitted tools, verification, budgets and source evidence. Owner reviews before enabling. Reuse never grants additional permissions. Support versioning, dry-run, disable/delete, expiry and regression testing. Failed/untrusted content cannot silently become an active skill. No automatic fine-tuning or active-runtime source modification.

COMP-01: publish supported / limited / blocked / not tested per app and operation, tied to adapter and app version. Recheck capability after relevant updates. General mouse/keyboard access is not proof every application workflow works.

## 7. Setup and release quality
SETUP-01: separate diagnosis, configuration and installation. Show exact missing component, impact and reversible remedy. Launch command installs nothing. Guide local credential entry without exposing secrets. Confirm devices/provider connection before marking ready. Reuse suitable existing Google Cloud configuration after compatibility checks. Keep configuration optional until its phase requires it.

QUAL-01: measure task success, false success, recovery, approval burden, latency, resource use and actual cost. Count failed/blocked live tasks separately; exclude neither from reports. Automated mocks are reported separately from live acceptance.

Minimum core pilot missions:
A. CMD launch, real system measurements, approved report creation and exact verified path.
B. Natural-language voice request and same-language reply, including mute/barge-in.
C. One semantic Windows workflow and one scoped keyboard/mouse workflow.
D. One authorised browser task with single submission and independently checked result.
E. Denial, emergency stop and owner takeover with no later unauthorised dispatch.
F. Restart/reconnect with durable state and explicit uncertain-effect reconciliation.

Run each applicable normal mission at least three times, recording all attempts; this is a pilot gate, not a statistical reliability guarantee. Run language and safety suites separately. Require no false-success claims or unauthorised effects, green required CI, resolved release-blocking defects, and owner-observed Windows evidence before claiming the core ready. Preserve the baseline two-hour controlled soak requirement. Set final performance thresholds from the actual PC measurements and baseline targets.

## 8. Delivery sequence
| Stage | Deliverable | Exit condition |
|---|---|---|
| A | Reconcile current source/CI; core recovery; HUD design tokens and components | Required CI passes; honest capability register; representative screens work |
| B | Compact + Mission workspace; core report workflow | UI matrix and backend round trip pass |
| C | One real provider + multilingual voice/task planning | Real provider evidence, language evaluation and budget/cancel tests |
| D | Windows and browser operator | Pilot missions C–F and manual takeover pass |
| E | Memory, reusable workflows and personal assistant | Review/delete/restart and scoped integration tests |
| F | Creative, YouTube and isolated self-development | Per-adapter live acceptance and separately approved effects |
| Later | Optional mobile, local models and specialist agents | Measured need, independent acceptance and owner opt-in |

Do not discard existing later-stage modules; keep them accurately labelled and disabled when prerequisites are unmet. Do not expand optional scope to avoid finishing the core.

## 9. Codex / MiniMax implementation handoff
Continue the existing project. Read the baseline blueprint, roadmap, this addendum and AGENTS.md. Inspect current source, branch, PR, CI and uncommitted changes before work. Preserve the single integration strategy and existing owner merge authorisation; verify current state rather than treating historical SHAs as current.

1. Reconcile this addendum with actual modules; map each ID to source, tests and missing behavior.
2. Resolve integration/CI blockers with exact evidence.
3. Implement Stage A then B in small reviewable commits: design tokens, components, two modes and backend-driven states.
4. Produce a UI review sheet with actual rendered screenshots and tests. Do not claim perfect UI without reviewing errors, approvals, compact mode and real Windows scaling.
5. Proceed to C and D only after prerequisites and necessary credentials/session authorisation are available. Continue independent mock/fixture work while live prerequisites are missing.
6. Record commands, commit, OS, pass/fail/skip, screenshots, defects and remediation. State exactly what remains live-unverified.
7. Update acceptance matrix, development progress and next-task docs so they agree. Never substitute module/test counts for live task results.

## 10. Decision record and evidence limits
Owner direction: independent identity, advanced extensible architecture and a polished HUD/UI; preserve existing M-CORE 2.0 development.
This document is a requirements and handoff deliverable. It does not modify application source, activate integrations, install dependencies, certify visual quality or assert current CI/merge status. Baseline product/security requirements remain in force. External SDK choices and standards must be checked against current primary documentation at implementation time.

