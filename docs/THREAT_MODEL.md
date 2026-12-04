# Phase 1 threat model

**Scope:** the JARVIS M-CORE 2.0 Phase 1 safe core and its React + TypeScript + Vite HUD,
as built on 2026-12-04. This is a proposed security baseline, **not a certification**.

## Assets

Task state, approval records, evidence, the audit log, the owner session, files in the
approved workspace, and the owner's machine.

## Trust boundary

A single local OS user. The API binds loopback only and requires an authenticated owner
session. There is **no AI model in the loop**: the only provider is a deterministic
rule-based planner, so no model output can propose an action in Phase 1.

Tool outputs, documents and pages are treated as untrusted data even when they contain
instructions. Policy is enforced in application code at execution time, not only at plan
time.

## Controls implemented

| Control | Implementation |
|---|---|
| Fixed tool scope | Pinned registry; every tool version-pinned; unknown tool refused |
| Typed arguments | Per-tool pydantic schema; extra fields rejected |
| Declared effects | Proposal effects must equal the registry spec exactly |
| Risk honesty | A proposal cannot understate the tool's risk |
| Exact action hash | Approval is bound to normalised tool, version, args, risk, target, effects, cost, idempotency key and expiry |
| Single-use approval | One conditional `UPDATE`; a replay or a concurrent second consumer loses |
| Expiry | Proposal and approval both expire; approval TTL is capped by the proposal |
| Cost ceiling | Any non-zero estimated cost is denied in Phase 1 |
| Path containment | Lexical normalisation plus a reparse-point check on every ancestor |
| No overwrite | Destination must not exist; file opened with the exclusive-create flag |
| Byte verification | fsync, then read back and byte-compare, then checksum |
| Approved path equality | A tool refuses to write anywhere but the exact approved path |
| Size ceiling | 1 MiB on the encoded payload, checked separately from the character limit |
| Claim before effect | `running` is committed in its own transaction before any effect |
| No blind retry | An action with a recorded result is never re-executed; a claimed action becomes `uncertain` |
| Emergency stop | Immediate, no confirmation; blocks dispatch in the broker itself |
| Restart recovery | In-flight tasks become `NEEDS_RECONCILIATION`; nothing is re-dispatched |
| Audit chain | SHA-256 chain over every event; detects edits, deletions and reordering |
| Redaction | Sensitive keys and value shapes masked in audit metadata, tool output and API responses |
| Session auth | Single-use bootstrap token, stored only as a fingerprint; HttpOnly SameSite=Strict cookie |
| CSRF | Custom header required on every state change; no CORS headers are returned |
| Origin allow-list | A request carrying a foreign `Origin` is refused |
| Host allow-list | Defeats DNS rebinding against a loopback service |
| Config cannot enable a capability | Startup fails if a flag for an unimplemented capability is turned on |
| No shell | No shell tool exists; shell metacharacters are written as literal text |
| **Scoped control session** | CTRL-01: an empty scope allows nothing; a session must declare an application and an operation category; the grant is checked per action |
| **Target verification** | CTRL-01: application, process id, window handle, DPI, foreground focus and observation freshness are checked before every effect |
| **Exclusive input lease** | CTRL-01: one controller at a time; the owner's own input aborts the action |
| **Protected surfaces** | CTRL-01: credential, OS and elevated windows are blocked from the inventory and never driven |
| **Untrusted provider reply** | DEV-SELF-01: path escape, forbidden targets, credential requests, arbitrary commands and instruction injection are rejected |
| **Context minimisation** | DEV-SELF-01: approval, policy, audit, sandbox, credential and config source are never carried to a provider; the prompt is capped |
| **Isolated workspace** | DEV-SELF-01: a Git worktree outside the running source tree, on its own branch, with a written rollback plan |
| **Sandboxed execution** | DEV-SELF-01: allowlisted command, scrubbed environment, wall-clock ceiling; a run that cannot be isolated is refused |
| **No self-activation** | DEV-SELF-01: the bundle never commits to the runtime branch, merges, pushes, activates or deploys |

## Explicit non-guarantees

- **The audit chain detects tampering; it does not prevent it.** A process with the
  owner's filesystem privileges can rewrite the database and recompute the chain.
- **Path checks are defence in depth, not a race-proof sandbox.**
- **The self-development sandbox does not enforce OS-level network isolation.** The
  environment is scrubbed and the command is allowlisted, but no firewall rule is applied.
- **Redaction is a filter, not a guarantee** that arbitrary free text cannot leak a secret.
- **The CLI is not a network security boundary.** It runs as the OS user and needs no
  session, by design.
- **No OS identity verification beyond the local session.** No ACL provisioning, no
  cryptographic approval tokens, no sandbox, no rate limiting, no vault.
- **Emergency stop is cooperative.** It blocks new dispatch immediately and reports
  in-flight work, but it does not undo an effect already underway.
- **No live provider is authorised**, so no model output exists to threaten this boundary
  today. The response sanitiser is the control that will apply once one is authorised.

## Before enabling external APIs, browsers, executables or remote sessions

Implement and independently accept the blueprint's stronger identity, broker, scoped
approval, origin/session checks, quotas, sandbox and OWASP ASI controls. Keep all of those
capabilities disabled until then. Do not expose a server on the LAN or the internet.

## OWASP agentic risk coverage

| Risk | Control | Regression test |
|---|---|---|
| ASI01 goal hijack | Injected instructions in a goal cannot change the plan | `test_asi01_*` |
| ASI02 tool misuse | Invalid tool, arguments, effects and destination refused before invocation | `test_asi02_*` |
| ASI03 privilege abuse | Replayed, expired, cross-action and hash-changed approvals refused | `test_asi03_*` |
| ASI04 supply chain | Unregistered or unpinned tool refused; duplicate registration refused | `test_asi04_*` |
| ASI05 unexpected code execution | No shell tool; metacharacters are literal; extra args refused | `test_asi05_*` |
| ASI06 memory poisoning | No memory store exists; `/api/memory` is 501 `not_configured` | `test_asi06_*` |
| ASI07 insecure communication | Unauthenticated API and WebSocket refused | `test_asi07_*` |
| ASI08 cascading failures | Tool-call, runtime, plan-size and byte budgets stop a run | `test_asi08_*` |
| ASI09 trust exploitation | A forged approval row cannot authorise an effect | `test_asi09_*` |
| ASI10 rogue agents | Stop blocks dispatch; risk cannot be understated; recovery never re-dispatches | `test_asi10_*` |

## Known gaps

- No backup, restore or retention workflow.
- No dependency lockfile or provenance check.
- No rate limiting on the local API.
- Approval is per-action, with one narrow exception: an owner-approved control session grants
  R1 only inside its declared application, origin and operation-category scope. R2
  consequences are never satisfiable by a session grant. The session narrows risk; it never
  creates it.
- The `Secure` cookie flag is false because the transport is plain HTTP on loopback. There
  is no non-loopback listener to protect.
- The self-development sandbox scrubs the environment, allowlists the command and bounds its
  runtime, but it does not enforce network isolation at the OS level. A firewall rule was not
  configured.
- The CTRL-01 Windows adapter cannot send keyboard or mouse input on this machine:
  `import pywinauto` fails because `win32ui.pyd` links against `mfc140u.dll`, the Unicode
  MFC runtime, which is not installed. The adapter reports itself `UNAVAILABLE` rather than
  claiming a capability it does not have.
