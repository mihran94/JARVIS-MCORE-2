# ADR-0007 | Autonomous Self-Development Engine (DEV-SELF-01)

**Date:** 2026-12-04
**Status:** Accepted and implemented; live provider acceptance still outstanding

## Context

Blueprint v1.2 section 8B allows JARVIS to find its own missing functionality, ask an
authorised AI provider for code, apply it in isolation, test it, and prepare a reviewable
change. It forbids the obvious failure modes: rewriting the active runtime, granting
itself more access, and activating or merging its own work.

The dangerous input here is not the code a provider writes. It is the provider's
**prose**: text that asks for a credential, that instructs the agent to ignore its policy,
or that smuggles in a command to run on the owner's machine.

## Decision

**The provider's reply is untrusted data.** It is parsed, never executed because it said
so. Rejections, each with a reason: path escape, forbidden target path, credential
request, arbitrary command, instruction injection, too many files, no diff.

**Context is minimised before it leaves the machine.** Approval, policy, audit, sandbox,
credential and configuration source are never carried to a provider, and the total prompt
is capped. The default allowed path is the generated-module directory only, never the
whole package.

**Gap detection is cross-checked, not trusted.** `docs/TRACEABILITY.json` maps each
requirement to its source and tests, and every claim is verified against the filesystem.
A claim of "implemented" with no test file on disk is downgraded to `unverified`.
Roadmap milestone rows are never selected as requirements.

**Isolation is real and disposable.** The worktree is a Git worktree on its own branch,
outside the running source tree, with the blueprint's directory layout and a written
rollback plan. The running source tree is never modified.

**Execution is bounded and refuses when it cannot be isolated.** Only allowlisted test
commands run, in a scrubbed environment with no credentials, under a wall-clock ceiling.
A run that cannot be isolated is not accepted as evidence.

**Bounded correction.** One retry, with the failure output in the prompt and the worktree
reset first so the correction applies to the base commit.

**The engine stops at a bundle.** It never commits to the runtime branch, merges, pushes,
activates or deploys. The bundle records `activated: false` and `merged: false` and
requires owner review.

**Providers report their own capability.** MiniMax, OpenAI, Gemini, Codex and Ollama
adapters exist, but with no credential or authorisation every one reports
`not_authorised` and the run is blocked. The deterministic mock provider is labelled
`mock` everywhere.

## Consequences

- The full pipeline runs end to end today with the mock provider: prompt, response,
  sanitisation, worktree, sandboxed test, diff, secret scan and bundle.
- The blueprint's acceptance step "submit it to one authorised real AI provider" is
  **not** satisfied, because no provider credential, entitlement or cap has been
  authorised. This is reported as blocked, not simulated.
- The mock provider generates a placeholder that records which requirement it was made
  for. It demonstrates the machinery; it does not implement a capability.
- No OS-level network isolation is enforced in the sandbox; that gap is recorded in
  `docs/KNOWN_ISSUES.md`.
