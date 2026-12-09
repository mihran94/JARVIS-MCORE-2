# Selective JARVIS-AI capability adaptation

## JARVIS-M desktop comparison

The owner-supplied local JARVIS-M checkout at `8f0141e` is the reference for
this pass. M-CORE's existing native window, data store and approval broker
remain the entry points.

| Area in JARVIS-M | M-CORE status and next integration |
|---|---|
| Native HUD, Tamil/Tanglish Gemini Live, mic and interrupt | M-CORE already provides these using the verified Free tier route and preserves its own conversation controls. |
| Private memory page and local commands | This pass adds save, search, edit and delete under Settings, an explicit transcript-to-note draft, and local `/memory` and `/remember` commands. Private notes stay out of automatic planner and provider prompts. |
| News and quick commands | The existing BBC cache is available from the typed `/news` command. Refresh remains an explicit HUD action. |
| Desktop tasks and approvals | M-CORE already has scoped control sessions, exact approvals, Stop and a verifier. Extend app-specific capabilities through that broker. Each live Windows application needs its own acceptance. |
| File/folder attachments and saved projects | This pass adds local preview of bounded UTF-8 files or folders and explicit one-message sharing through Gemini Chat. Saved project profiles and editor shortcuts still need integration through scoped project permissions. |
| Creative tools, business drafts and personal services | Settings includes local CapCut SRT export, an After Effects caption composition script, and business draft templates. Live media import, rendering, publication, inbox drafts, backups and device workflows require separate verification. |

This comparison covers the supplied checkout. It does not import owner
databases, credentials, installers or legacy runtime state.

## Settings workbench

- **Saved projects** keeps owner-entered name, folder and editor bookmarks in local application data. Copy a path into the editor and use the read-only installation inventory to check availability. The Notepad shortcut requests the existing scoped, exact-approval action.
- **Video editors** accepts caption rows as `start | end | text`. It writes a CapCut SRT or an After Effects JSX to a new folder under the configured workspace. The JSX creates a separate editable 1080p caption composition when run manually. Import your footage in the editor.
- **Business drafts** prepares editable Fiverr replies, gig listings, delivery or revision notes and website updates from local templates. Drafts are ready to review and copy in the HUD.

## Earlier JARVIS-AI planner and control integration

Date: 2026-12-05. M-CORE base: `aa3882a019d85492ff26ce2d78bde416b4e45d1c`.
The owner authorised selective reuse from JARVIS-AI. This updates the earlier
blueprint restriction on legacy source reuse; the independent M-CORE HUD, private
data root, approval policy, zero cloud spending and existing PR strategy continue.

## Source reviewed

JARVIS-AI main was inspected at
[`82baba1dcf9818b6b03d545bc1ba1653d0f3cca7`](https://github.com/mihran94/JARVIS-AI/commit/82baba1dcf9818b6b03d545bc1ba1653d0f3cca7).
The review covered selected planning/control modules, not every legacy feature.
The original repository was read only. No credentials, owner runtime data, UI assets,
third-party vendor assets, installers or old database were imported.

| Legacy source | Useful behavior | M-CORE integration |
|---|---|---|
| `core/mission.py`, `parse_decision` and `system_instructions` | Fixed tool catalogue, one structured proposal, no success without evidence | `src/jarvis/providers/ollama.py`; two bounded local generation requests select one tool and produce its strict typed arguments. One tool proposal per task, through the existing broker. |
| `core/engines.py`, `EngineRouter.plan_step` | Local planning with recorded engine identity | Explicit `ollama-local` selection; selected model and zero-cost usage in the task audit. No automatic cloud fallback. |
| `core/local_model.py`, `installed_models` and `choose_model` | Discover an existing local model | Inventory check for the exact owner-selected installed name. No first-model fallback, process startup or download. |
| `automation/input.py`, `validate_focus` | Refuse input after focus changes | The Windows adapter now measures live PID, process name, app identity and reviewed title before observation and immediately before input. Existing scoped sessions, fresh-target and focus checks remain. The model-to-broker integration tests exercise allowed input, denial, focus loss and stop against the desktop simulator. |
| `automation/inspection.py` | Bounded read-only window inspection | M-CORE already has adapter-backed target observation. No duplicate legacy inspector was introduced. |
| `core/natural_commands.py` | Tamil/Tanglish slots for reminders and personal tasks | Reviewed for a later targeted adaptation; not included in this slice. |

This adapts the legacy decision design to M-CORE contracts. It does not transplant
its complete AgentRuntime, UI, provider fallback or direct Win32 input functions.
The new parser requires the entire response to be strict JSON: prose, fences,
trailing objects, duplicate keys, non-finite numbers and model-supplied authority
fields are refused.

## Runnable path

1. Run the existing local probe or `ollama list` on the owner's PC.
2. Select the exact already-installed model explicitly:

```bat
run_jarvis.cmd --provider ollama-local --local-model "<exact-installed-model>" serve
```

3. Submit a single bounded goal in the HUD. Local planning uses only
   `http://127.0.0.1:11434`, checks the installed model and makes at most two
   generation requests. The planning deadline is the smaller of 60 seconds and the
   task runtime limit; each HTTP request has a bounded timeout. No automatic retry.
4. Review the exact tool, arguments and destination in the existing approval UI.
5. The broker executes approved work and the existing verifier checks its evidence.

For desktop/browser work, an owner-approved control session and real target details
are still required. Required targets must not be invented. Unknown tools, invalid
arguments, file escapes and missing targets block the task. This path is not a
multi-step ReAct loop or general conversation engine. A model's final answer cannot
mark a task succeeded. Gemini Live remains the primary voice provider; this change
selects a local text task planner and does not configure microphone capture.

## Verification and limits

- Unit tests cover exact tool selection, pinned risk/effects, strict JSON, invalid
  arguments, missing model, file escape, zero action budget, exhausted planning time,
  transport failure and emergency stop during planning.
- Real loopback HTTP tests use a controlled model fixture and the real application,
  SQLite, approvals, broker and file verifier. An approved Tamil-content file is
  created and verified after restart; wrong-hash approval and replay are refused.
- Scoped observation now records observation evidence so a model-planned read can pass
  the same task verifier without inventing an input effect.
- Mock-native identity tests refuse recycled HWND/PID, app or title changes, missing
  process identity and missing target fields before controls are read or input is sent.
- Simulated desktop tests verify model-planned typing, denial, changed focus and stop.
  They prove the integration and guards, not real Windows input.
- Tool result provenance now comes from its durable task instead of the former
  hard-coded `mock` label. Explicit owner-typed actions retain no inference provider.
- Local targeted planner, CLI, orchestration and control-safety checks: **133 passed**.
- A full local run encountered the same seven Linux namespace/Developer Studio failures
  seen on this executor before this change: read-only bind remounts are denied. Sandbox
  execution refuses; those failures are not presented as passes.
- Required hosted Windows/Ubuntu CI results are recorded in PR #2 after this commit.

NOT RUN: an actual Ollama model response, measured multilingual model quality,
owner voice, owner Windows input, real browser submission, app compatibility pilots,
CapCut/creative workflows and a complete multi-step mission. No API key, cloud
request, model download or owner PC change was used for this implementation.
