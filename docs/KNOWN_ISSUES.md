# Known issues

**Date:** 2026-12-04

Open defects and limitations, most severe first. Nothing here is a simulated success.

## Security

### 1. No OS-level network isolation in the self-development sandbox

`src/jarvis/selfdev/sandbox.py` scrubs the environment, allowlists the command and
enforces a wall-clock ceiling, but it does **not** block network access. `NO_PROXY=*` and
`PIP_NO_INDEX=1` are deterrents, not a firewall.

*Impact:* generated code in an isolated worktree could still open a socket.
*Mitigation:* the worktree is disposable, the command is allowlisted to test runners, and
no credential is present in the environment.
*Next:* configure a per-run firewall rule, or refuse to execute when the platform cannot
guarantee isolation.

### 2. Live providers are unauthenticated and therefore unreachable

MiniMax, OpenAI, Gemini, Codex and Ollama adapters exist and report capability status, but
no credential, entitlement or spending cap has been authorised, so every one reports
`not_authorised`. The self-development engine therefore cannot yet perform the
"submit to one authorised real AI provider" step of section 8B.

*Next:* the owner authorises one provider and a cap; the credential is entered locally
into the vault and never into chat, source, logs or a URL.

### 3. The audit chain detects tampering, it does not prevent it

The SHA-256 chain over the audit log reveals edits, deletions and reordering. A process
with the owner's filesystem privileges can rewrite the database and recompute the chain.
This is stated in the blueprint as an explicit non-guarantee.

### 4. Path checks are not a race-proof sandbox

`exists()` then `mkdir()`, and `abspath()` then `lstat()`, are not atomic against a
hostile local process. Exclusive file creation and the reparse-point check reduce the
window but do not close it.

## Correctness

### 5. The mock self-development provider generates a stub, not a real feature

With `provider_id='mock'` the engine produces a placeholder module that records which
requirement it was generated for. It demonstrates the full pipeline — prompt, response,
sanitisation, worktree, sandboxed test, bundle — but it does not implement a capability.
The requirement it currently selects is a roadmap bookkeeping task (F0-01), not a
product capability.

### 6. The gap selector prefers the lowest alphabetical requirement id

`select_bounded_task` sorts by status then requirement id, so the choice is repeatable
but not necessarily the most valuable. A scoring rule is needed once several gaps are
actionable.

### 7. `test_hud_is_served` skips when the HUD has not been built

The built HUD is a build artefact and is not committed, so a fresh checkout skips that
test. The CI job builds the HUD first so the test runs there. A skip is not a pass, and
this one is explicit and reported.

## Platform and process

### 8. The HUD panel browser renders at 1280×720 CSS pixels

The layout was verified at that viewport. A 1920×1080 viewport was not available in the
verification browser, so it is not claimed.

### 9. Windows-specific behaviour is only verified on Windows

`checked_directory`'s drive-root handling, the reparse-point rejection, the junction-based
security test and the UIA adapter are Windows-only. The Linux CI job exercises the
portable core.

### 10. OCR is unavailable on this machine

`pytesseract` is not installed, so the screen adapter captures images and reports that
the text was not read, rather than pretending it read the screen.

## Deferred by scope

11. No live voice provider, wake word, VAD or barge-in.
12. No owner memory, MCP registry or scheduler.
13. No Playwright end-to-end suite for the HUD.
14. No Python dependency lockfile; no SBOM.
15. CI actions are not pinned to immutable SHAs and still target Node 20.
16. No `LICENSE` file.
17. No backup, restore or retention workflow.
