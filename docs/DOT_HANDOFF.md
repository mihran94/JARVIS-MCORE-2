# Owner-mediated Dot handoff (v1)

This local-first pilot offers a preview and a shareable status report. It does
not connect to ChatGPT, authenticate a sender, poll an inbox, contact a provider,
send a message, or grant any approval. The existing mission and action approval
paths remain the only execution paths.
1. Save a brief from the Dot as a UTF-8 JSON file, e.g.:

   ```json
   {"schema_version":1,"handoff_id":"first-mission","goal":"Prepare a local system report"}
   ```

2. From Windows CMD run `run_jarvis.cmd handoff-preview < brief.json`. Check
   the goal. The preview does not create, schedule, submit or execute a task.
   The brief is untrusted input and the output says so: it reports
   `trust: untrusted`, `outcome: review_required`, `dispatched: false` and
   `approval_granted: false`. It opens no database, so it leaves no state
   behind and a repeated preview has no effect to replay.
3. If you choose to proceed, create the mission in the existing HUD and review
   its checkpoints and exact actions. Review of the brief is not an approval
   for any effect. A repeated preview still has no effect to replay.
4. Run `run_jarvis.cmd handoff-report <mission-id>`, replacing the placeholder
   with the displayed mission ID (omit the angle brackets). Inspect the JSON
   before sharing it with the Dot. The report excludes goal text, checkpoint
   titles, paths, prompts, notes, output and credentials. It reports recorded
   status and evidence counts, not independent validation or Windows acceptance:
   the document declares `kind: recorded_mission_status` and
   `verification: recorded_only`, and a checkpoint carries
   `recorded_status` and `recorded_evidence_count`.
   Tracking-only status can be entered manually and is clearly labelled:
   `execution_mode` is `tracking_only` until a managed execution record
   exists for the mission, which happens the first time a checkpoint is
   advanced through the mission runner. That is the safer answer: the report
   never claims more execution than happened.

A later private transport must use authenticated sender and recipient identity,
one-time, expiring requests, a revocable pairing and existing owner approvals.
The brief's local SHA-256 is only a fingerprint, not a signature or proof of
authorship. No private chat access, sharing, or remote execution is enabled.

---

# Owner-mediated Dot handoff (v2): one link, one conversation, owner in the loop

**Added:** 2026-12-07
**Code:** `src/jarvis/dot/`, the `dot-*` CLI commands, the `/api/dot/*` routes
**Decision record:** `docs/ADR/ADR-0010-owner-mediated-dot-handoff.md`
**Private-integration investigation:** `docs/DOT_PRIVATE_INTEGRATION.md`

The v1 pilot above moves a *brief* across by hand and produces a report. v2 adds the
missing half: the owner can open **one** private Dot chat, paste a **sanitised** draft
there, send it **by hand**, and paste the reply back. Everything the chat contains is
treated as untrusted advice, and nothing that comes back is ever run without an
explicit owner approval.

## Native desktop review panel

Open **Settings → Plugins → Dot Handoff → Open Dot Handoff**. Paste the one private conversation link you
intend to use and enter the topic. **Preview draft** shows the sanitized text
and the exact destination separately. The copied draft omits private ChatGPT conversation links.
You can copy that text and send it manually in that
conversation. Paste the response into **Review reply** for a local, untrusted
preview. The panel does not open or read ChatGPT, dispatch a task, stage a
worktree, approve a draft, or run a command. It does not retain the link or
reply after the panel is closed. **Disable Dot Handoff** closes the panel,
clears its draft and blocks the local desktop handoff routes until re-enabled.
Enabling it does not connect a ChatGPT account or send a request to ChatGPT.

## The shape of the flow

```
owner                     JARVIS                                the Dot chat
  |                          |                                       |
  |-- one private link ----->| validate: one host, one /c/<id>      |
  |                          | build the sanitised draft            |
  |<-- draft + what was -----|                                       |
  |    left out             |                                       |
  |-- "open it" ----------->| hand the URL to the owner's browser  |
  |                          |  (never fetch, never read the page)  |
  |                          |                                       |
  |==================================== paste + press Send =========>|
  |                          |                                       |
  |<=========== copy the reply back (pasted by the owner) ==========|
  |-- reply text ---------->| treat as untrusted:                   |
  |                          |  - a credential in it -> refused,     |
  |                          |    and the reply is not echoed        |
  |                          |  - a patch -> applied to a throwaway  |
  |                          |    worktree, shown as an exact diff,  |
  |                          |    with proposed tests that do not run|
  |<-- exact diff + tests --|                                       |
  |                          |                                       |
  |-- approve the hash ----->| run once, in the sandbox, or refuse  |
  |<-- outcome, no retry ----|                                       |
```

### 1. `dot-preview` - validate the link, build the draft

```bat
python -m jarvis --root <data> dot-preview --link "https://chatgpt.com/c/<id>" --goal "..."
```

The link is accepted only if it is `https`, on `chatgpt.com` or `chat.openai.com`, on
the standard port, with **no** credentials, **no** query and **no** fragment, and with a
path of exactly `/c/<conversation id>`. Anything else is refused with a reason and is
never silently rewritten. The refusal codes are `dot_destination_missing`,
`dot_destination_invalid`, `dot_destination_scheme`, `dot_destination_port`,
`dot_destination_host`, `dot_destination_credentials`, `dot_destination_query`,
`dot_destination_fragment` and `dot_destination_not_single_chat`.

The draft is assembled from two sources only: the **owner's own goal**, and the recorded
status that `jarvis.missions.handoff.mission_report()` already returns. That report
leaves out the mission goal, checkpoint titles, details, notes and output, the prompts
and the file paths, and the draft says so in `excluded`. On top of that, credential
shapes, absolute Windows and POSIX paths and private file names are removed from the
owner's text, and every removal is listed in `redactions`.

The result carries `sent: false`, `dispatched: false` and `approval_granted: false`.
JARVIS never sends the draft; the owner pastes it and presses Send.

### 2. `dot-open` - hand the one link to the owner's browser

```bat
python -m jarvis --root <data> dot-open --link "https://chatgpt.com/c/<id>"
python -m jarvis --root <data> dot-open --link "..." --dry-run
```

This is the whole external surface of the handoff: one URL, handed to the owner's own
browser with `webbrowser.open`. The outcome records `attempts: 1` - a refusal or a
timeout is **reported**, never repeated - and `page_read: false` and `sent: false`,
permanently. `--dry-run` validates and shows the destination without opening anything.

### 3. The owner sends, and pastes the reply back

The owner pastes the draft into the chat, presses **Send** in the chat, and copies the
reply back into JARVIS. JARVIS has no part in sending: there is no client for the chat
service anywhere in `src/jarvis/dot/`.

### 4. `dot-reply` - review the reply as untrusted advice

```bat
python -m jarvis --root <data> dot-reply --task <id> --allowed docs/ --project-root <repo> --dev-root <dev> < reply.md
```

* A reply that carries a credential is **refused and never echoed**: the outcome is
  `inbound_contains_credential`, and the reply text does not appear in the record, so
  the credential cannot be copied on into a worktree, a log or a report.
* A patch that tries to escape the allowed paths, or that carries an instruction aimed
  at the assistant rather than at the code, is rejected and the reasons are listed.
* An accepted patch is applied **only** to a throwaway Git worktree created outside the
  source tree, and the owner sees the **exact diff** - `git diff` plus the untracked
  files, because `git diff` alone hides a new file.
* The tests that come with it are **proposed**, with `auto_run: false`. A test is never
  run on the owner's behalf.
* The record carries an `approval_hash` - the SHA-256 of the diff - plus the rollback
  plan, and `activated: false` and `merged: false`.

### 5. `dot-run` - one owner-approved run, in the sandbox

```bat
python -m jarvis --root <data> dot-run --task <id> --dev-root <dev> --approval <sha256 of the diff>
```

The approval is bound to the exact diff hash, so it cannot be moved to another change.
The run happens once inside the sandbox; a timeout ends the attempt and is reported
with `retried: false` and `replayed: false`. Nothing is activated and nothing is merged.

**On this PC the sandbox refuses, and that refusal is the correct answer.** The default
isolation backend is the unverified one, so `selfdev.sandbox.run_in_sandbox` does not
start a subprocess and returns:

```json
{"executed": false, "exit_code": 1, "isolation_ok": false,
 "isolation_reason": "no isolation backend is configured",
 "stderr": "execution refused: verified OS-level filesystem, process and network isolation is unavailable"}
```

A reviewed change therefore **cannot** be executed on this machine today. That gate is
pre-existing and unchanged by this work; see `docs/KNOWN_ISSUES.md`.

### 6. `dot-fallback` and `dot-approve` - the owner-approved coding fallback

```bat
python -m jarvis --root <data> dot-fallback --current gemini_live --limit-reported --request "..." --out plan.json
python -m jarvis --root <data> dot-approve --plan plan.json --provider openai --approval <preview_sha256> --paid-permission
```

When a clarification goes unanswered, or a provider reports a limit through a supported
connection, the plan shows the alternatives **this installation actually has**:

| Provider | Kind | Local check |
|---|---|---|
| `ollama-local` | planning | the local runtime on the loopback interface and the models it advertises |
| `mock` | planning | the built-in deterministic planner; no credential, no network |
| `gemini_live` | voice | owner enabled it, a credential is present, the transport is wired, the spending cap is not zero |
| `openai` | voice | as above; **paid**, so it needs its own permission |
| `minimax` | voice | as above; **paid** |
| `groq` | voice | as above; **paid** |

The rules the plan obeys:

* **An unknown quota stays unknown.** A quota this client cannot see is never guessed
  at. The plan carries `quota: "unknown"` for every remote provider, and
  `quota_unknown: true`.
* **A reported limit stops the run.** With `--limit-reported` the plan carries
  `stopped: true`. Nothing is retried elsewhere, no limit is evaded, nothing is
  scraped and no consumer chat is written to automatically.
* **The exact destination and the exact sanitised request are shown** for every
  alternative, so the owner can see where a request would go and what it would say.
* **Nothing switches itself.** The approval is bound to the preview's SHA-256, so it
  cannot be moved to another provider or another request. The refusal codes are
  `fallback_not_approved`, `fallback_hash_mismatch`, `fallback_unknown_provider`,
  `fallback_paid_permission_required` and `fallback_not_usable`.
* **A paid provider needs a separate permission** on top of the approval
  (`--paid-permission`).
* **The switch is recorded, not applied.** The planning provider is chosen when the
  process starts, so the approval carries `applied: false` and `requires_restart: true`
  and takes effect at the owner's next launch.

## Emergency stop

Every step checks the stop flag first and refuses with `emergency_stop_active`. A stop
cancels the handoff at that point; it never leaves a half-finished step behind.

## The API surface

The same four steps are available over the existing loopback API, behind the existing
Host, Origin, session-cookie and CSRF middleware:

| Route | What it does |
|---|---|
| `POST /api/dot/preview` | validate the link and return the sanitised draft |
| `POST /api/dot/open` | hand the one link to the owner's browser |
| `POST /api/dot/reply` | review a pasted reply and return the diff and the proposed tests |
| `POST /api/dot/fallback` | return the plan of configured alternatives |

## What this flow does not do

* It does not read the conversation. `fetched`, `parsed` and `page_read` are false by
  construction and there is no client that could make them true.
* It does not send anything, or send anything later. `sent` and `dispatched` are false.
* It does not share a key, a screenshot, a private file or a credential. The outbound
  text is stripped of credential shapes, absolute paths and private file names, and the
  inbound text is refused outright if it carries a credential.
* It does not run code from a reply, and it does not merge, activate or push anything.
* It does not open a listener, contact a vendor or spend money.
* It does not touch a second conversation: the link must address exactly one.

## What is NOT tested

* **The live chat.** No real Dot chat was opened, and no real reply was received. The
  flow was exercised with fixtures and a stub browser opener only.
* **A real sandboxed run.** The sandbox refuses by default, so the "tests actually run
  in the isolation" step is **NOT RUN** on this machine.
* **A real provider fallback.** No vendor was contacted and no provider was switched.
  The plan and the approval were exercised against the local configuration and mock
  fixtures.
* **The HUD.** No HUD panel was added for this flow, because the HUD sources carry
  uncommitted work from another line of development that must not be overwritten.

## How to see it work, without a chat and without a provider

```bat
python scripts/dot_demo.py
```

The demo builds a throwaway repository in a temporary directory, uses a stub opener
instead of a browser, reviews a harmless patch that adds one markdown file, shows the
refused sandbox run, and prints a fallback plan in which the provider reported a limit
and the run stopped. It opens no browser, contacts no provider, spends nothing and
listens on nothing.
