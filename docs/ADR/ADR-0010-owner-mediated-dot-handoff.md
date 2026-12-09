# ADR-0010 — The Dot handoff is owner-mediated, and it never reads the conversation

**Date:** 2026-12-07
**Status:** accepted
**Relates to:** `src/jarvis/dot/`, `src/jarvis/missions/handoff.py`, `src/jarvis/selfdev/`,
`docs/DOT_HANDOFF.md`, `docs/DOT_PRIVATE_INTEGRATION.md`

## Context

The owner asked for a first JARVIS–Dot handoff: after an explicit owner action, open only
the private chat link the owner supplied, show a sanitised summary locally, let the
owner send it, take a reply back, treat that reply as untrusted advice, show an exact
diff with proposed tests, and run changes only in a separate worktree with owner
approval, review and rollback. No key, screenshot, private file or credential may be
shared. Stop cancels, and a timeout is not retried or replayed.

The existing `jarvis.missions.handoff` already offered a *preview* of a brief and a
*recorded status report*. It never contacted a chat service and it never sent anything.
What it did not offer was the conversation itself, or any way to bring code back from
one.

At the same time the owner asked for a separate investigation into a supported private
authenticated direct integration, and for an owner-approved coding fallback that shows
the alternatives this installation has when a clarification goes unanswered or a
provider reports a limit.

Three decisions had to be made before any code was written, because each of them
changes what the code *is*.

## Decision

### 1. The chat is a human channel. JARVIS is a local assistant that helps the owner write.

JARVIS validates **one** owner-supplied link and hands it to the owner's own browser.
It does not fetch the URL, does not read the page and does not post. The owner pastes
the draft and presses Send; the owner copies the reply back and pastes it in.

The link is accepted only as `https`, on `chatgpt.com` or `chat.openai.com`, on the
standard port, with no credentials, no query and no fragment, and with a path of
exactly `/c/<conversation id>`. Every other shape is refused with a reason.

This is recorded in the data, not only in the code: `DotDestination.fetched` and
`.parsed` and `OpenOutcome.page_read` are permanently false, and `DotDraft.sent` and
`.dispatched` are permanently false. A record of this flow cannot be read as a delivery.

**Why:** the owner forbade unattended access, scraping and parsing, and the private
integration investigation (`docs/DOT_PRIVATE_INTEGRATION.md`) found no supported
authenticated endpoint that reaches a consumer conversation. Designing the flow around
the owner's browser keeps the whole thing inside the boundary instead of spending the
budget on a transport that does not exist and cannot be built without a session token.

### 2. Everything that comes back is untrusted, and the review is shown, not performed.

A pasted reply is scanned for credential shapes before anything else happens. A reply
that carries one is **refused and not echoed**, so the credential cannot be copied on
into a worktree, a log or a report. A patch is sanitised against the injection and
scope rules of `selfdev.sanitize`, applied only to a throwaway worktree outside the
source tree, and shown as an **exact diff** - including the untracked files, because
`git diff` alone hides a new file.

The tests that come with a change are **proposed** (`auto_run: false`). The owner
approves a run by quoting the SHA-256 of the diff, so an approval cannot be moved to
another change. The run happens once; a timeout is reported and ends the attempt.

**Why:** the owner asked for "exact diff and proposed tests with no auto-run", and for
review and rollback in a separate worktree. The existing self-development engine
already had the pieces - `selfdev.sanitize`, `selfdev.workspace`, `devstudio.gitcmd`
and `selfdev.sandbox` - so the handoff reuses them instead of adding a second, weaker
path.

### 3. The fallback is a plan the owner approves, not a switch the system makes.

When a clarification goes unanswered or a provider reports a limit, the plan lists the
alternatives this installation actually has, each with its exact destination and the
exact sanitised request it would send. A quota this client cannot see stays `unknown`.
A limit that *was* reported stops the run: nothing is retried elsewhere and no limit is
evaded. A paid provider needs a separate owner permission on top of the approval, and
the approval is bound to the SHA-256 of the preview, so it cannot be moved to another
provider or another request.

The approval is recorded and not applied: the planning provider is chosen when the
process starts, so the switch takes effect at the owner's next launch
(`applied: false`, `requires_restart: true`).

**Why:** the owner asked for a preview of the exact destination and the sanitised
request, with owner approval before any provider change, and forbade invoking a paid
provider without permission. The local status that decides whether an alternative is
usable is read from the owner's own settings - a credential is only ever seen as
*present* - and **no vendor is contacted**, so the plan says nothing about a vendor's
current state and the quota stays unknown.

## Consequences

* The flow needs no credential, no vendor account and no network access to the chat
  service. `tests/security/test_dot_collaboration.py` proves that it makes no
  non-loopback connection at all.
* The owner is in the loop at every step, so the flow is slower than an automated
  integration and cannot run unattended. That is the point of the decision.
* A reviewed change **cannot be executed** on a machine whose sandbox has no verified
  isolation backend: `selfdev.sandbox.run_in_sandbox` refuses, and the refusal is
  reported as a refusal (`executed: false`, `isolation_ok: false`). That gate is
  pre-existing and unchanged by this work.
* The alternative list is honest rather than generous: on a machine with no enabled
  provider, the plan says so and every alternative carries the reason it is not ready.
* Nothing is pushed, merged, activated or paid for by any of these commands, and no
  HUD panel was added, because the HUD sources carry uncommitted work from another
  line of development that must not be overwritten.

## Rejected alternatives

* **Fetch the conversation through the documented Conversations API.** It manages only
  conversations the API created (`conv_*` ids) and cannot read a consumer chat, so it
  would be a different product rather than a private chat with the Dot.
* **Call the undocumented consumer `/backend-api/...` endpoint with the browser session
  token.** That is scraping, it needs the owner's credential, and it is out of bounds.
* **Send the draft automatically from JARVIS.** The owner presses Send. `sent` and
  `dispatched` are permanently false.
* **Switch the provider automatically when a limit is reported.** The owner approves the
  switch, bound to the preview.
* **Run the proposed tests automatically.** They are proposed; the owner approves a run
  against the diff hash.
* **Add a HUD panel for the flow.** The HUD is owned by another line of work right now.
