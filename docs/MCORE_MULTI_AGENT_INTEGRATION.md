# M‑CORE 2.0 multi-agent integration

Continue the native CMD-launched M‑CORE application. No service or extra agent process
is installed. The task orchestrator owns the state machine and the tool broker stays
the only executor; a specialist is a pinned typed capability, not a model persona or
a grant. No remote model, account, capture, or owner Windows session is used by this pilot.

## Reproduce the shipped pilot

In the normal desktop main chat, enter **Check my PC and save a verified system snapshot**.
The built-in local workflow (not an LLM fallback) also accepts `/snapshot` and these exact alternatives:

- PC check panni verified system snapshot save pannu
- கணினியைச் சரிபார்த்து உறுதிசெய்த கணினி நிலையைச் சேமி

The selected task shows the three specialist labels, live step states through existing HUD
updates, and evidence. Approve the exact new JSON destination, then run the queued task.
Two independent, bounded R0 reads overlap (real machine statistics and workspace metadata).
The writer only runs after both same-task reads succeed and carry matching verification
records. It gets those records as data, not prompts or user supplied payloads. The write
creates a fresh file exclusively, reads it back and compares its bytes. Report path,
checksums, action records and stop/recovery state persist in the existing task queue.
If either read fails, nothing is saved. The workspace probe does not test writing.

Emergency Stop revokes further dispatch, including if Resume follows before an active
read returns. A write that already took effect is not undone; an uncertain result needs
reconciliation, never automatic retry. On restart existing recovery rules preserve
evidence and refuse to replay a possibly applied action. Parallelism is limited to the
two named local R0 operations; desktop and browser operations are not parallelised here.

`Hi JARVIS` and `Hey JARVIS` are recognised at token boundaries in the text/transcript
command path. That path does not turn on the microphone, supply acoustic wake templates,
or qualify live wake, playback or Gemini audio.

## Capability audit and next acceptance gates

| Requested capability | Existing or newly connected | Still not proven or wired |
| --- | --- | --- |
| Intelligence & reasoning | Owner-selected mock/Ollama, bounded typed planner; explicit local snapshot recipe | General multi-step LLM reasoning, dynamic fallback |
| Windows control | Scoped control broker, simulation, native helper and Notepad readback paths | Owner Windows app/target/Stop acceptance |
| Screen vision | Scoped screen observation/capture; optional Windows OCR and WGC helper | Native capture/OCR bench and model vision; untrusted screen text is not authority |
| Browser | Isolated Playwright tool path with scope and exact submit review | Live browser acceptance; no direct access to owner-signed-in tabs from the pilot |
| Coding | Existing isolated development and owner review paths, provider previews | Codex/MiniMax sandbox round trip and patch/test acceptance; no external dispatch in pilot |
| Research | Cached fixed news and explicit feed refresh | General scoped research agent and source validation |
| Creative | Local FFmpeg composition and read-only CapCut project integrity check | Native exact-project open/edit/export and paid creative calls |
| Personal assistant | Existing office/integration services | Owner-connected Google operation and live notification/ETA |
| Files/documents | Pinned local workspace probe and verified snapshot writer; scoped office docs separately | General file/document planning across sources |
| Communication | Gmail draft-only interface and owner-mediated Dot handoff | No automated sends or direct Dot chat API |
| Voice/language | Existing language handling and primary Gemini Live route; typed wake additions | Real selected mic, speaker and acoustic Tamil/Tanglish/English acceptance |
| Memory/learning | Bounded local trusted retrieval and provenance checks | No autonomous learning, cross-agent raw memory or automatic secrets sharing |
| Scheduling/proactive | Durable scheduler and no uncertain replay | Owner desktop delivery and notification channel qualification |
| Security/permissions | Pinned registry, exact single-use approval, scope, stop revocation | Adversarial acceptance with live desktop/browser sessions |
| Recovery | Existing durable queue and reconciliation; no automatic effect retries | Multi-mission crash/soak with native adapters running |
| Testing/verification | Same-task evidence and exact readback in the desktop API integration tests | Signed owner-PC smoke, live browser, audio and 2-hour soak |
| Provider management | Local deterministic workflow; existing explicit mock/Ollama and provider settings | Cost reservation, automatic cloud routing, and live vendor eligibility |

Run acceptance on a separate Development checkout before updating the daily app. Verify one
CMD-launched native window with the matching dashboard, repeat the pilot, test Stop while a
read is active and confirm Resume has not replayed the writer. Separately test approved
Notepad save/file readback; test a disposable browser page with a known approved destination;
verify acoustic wake, language and speaker playback only after explicit mic and provider
consent. Record actual Windows, browser, model and provider versions and negative results.


## Read-only system status workflow

The same local routing boundary now accepts `/system-status` plus exact
English, Tamil and Tanglish phrases (e.g. `PC status sollu`).
The authenticated HUD API executes exactly one pinned R0 system observation
and returns measured CPU, memory and disk data with evidence. There is no
model request, report file, or desktop action. Typed commands use this path
even when Gemini Chat is selected. `/snapshot` still requires explicit approval
before it writes a report. A compound request is not partially executed.
This does not certify live microphone recognition or playback.

## Short multi-agent check without a report file

The local draft adds `/agent-check`, `Check my PC and workspace`,
`PC and workspace check pannu`, and
`கணினியையும் வேலை கோப்பகத்தையும் சரிபார்` in the same main chat.
The Main Agent routes the exact intent to the existing Local diagnostics and
Workspace inspection specialists. Both are pinned version-1 R0 tools. Within
the task budget they can read in parallel through the existing broker. The chat
combines only successfully verified evidence; the task detail keeps both
specialist steps. No report file, model, file listing, capture or website action
is part of this workflow. The existing snapshot write still requires approval.
No runtime verification was run for this code-only draft.

## Main chat specialist handoffs

`/agents` lists the registered Main Agent handoffs. `/agent diagnostics` runs the
two verified read-only observations, `/agent windows` opens existing Computer Use
review, `/agent browser <query>` stages the public-search preview,
`/agent coding <request>` stages the exact text for the already selected coding
provider, and `/agent editing` checks the saved CapCut draft read-only.
An invalid role or unsupported extra instruction fails closed locally and is not
forwarded to Gemini. A role is a route, not a new account, grant or model.
Browser navigation and provider transmission still have their separate owner
review steps; these routes do not execute downloads, edit files or export media.

## Owner phone pairing review

`/agent phone` opens **Settings → Workspace → Phone**. This reviews incoming
requests on the existing authenticated mobile stack without launching a listener.
The desktop only accepts the exact request ID copied from the owner's phone.
The grant is limited to redacted task status, even if the request asks for
additional scopes. The one-time code is local to the panel, not sent to chat or
saved by the UI. The owner must redeem it on the phone for pairing to finish.
No network bind change, QR sharing, screen control or actual device enrollment
is provided by opening the panel. Emergency Stop blocks new approvals.
