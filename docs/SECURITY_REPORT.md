# Security report

**Date:** 2026-12-04
**Scope:** JARVIS M-CORE 2.0 Phases 0–6 as built on `dev/master-development`, plus the CTRL-01 and
DEV-SELF-01 engines.
**Status:** a proposed baseline, **not a certification**.

## Assets

Task state, approval records, evidence, the audit log, the owner session, owner memory, files in
the approved workspace, the owner's desktop, the source repository and every credential the owner
may later store.

## Trust boundary

A single local OS user. The API binds loopback only and requires an authenticated owner session.
No AI provider is authorised, so no model output can propose an action today.

Tool outputs, documents, web pages, MCP server replies and **provider responses** are untrusted
data even when they contain instructions. Policy is enforced in application code at execution
time.

## Supply-chain controls (new)

| Control | Implementation | Regression test |
|---|---|---|
| Hash-pinned dependency lock | `requirements.lock`, `requirements-dev.lock`, installed with `--require-hashes` | `tests/unit/test_supply_chain.py` |
| SBOM | `scripts/generate_sbom.py` → `docs/SBOM.cdx.json`; CI fails when stale | `test_the_committed_sbom_matches_the_lockfile` |
| Secret scan of tree **and** history | `scripts/secret_scan.py`, masked previews only, inline allowlist marker for fixtures | `tests/security/test_secret_scan.py` |
| Licence policy | `scripts/dependency_audit.py`; unknown licence is `review`, never `allowed` | `test_the_licence_policy_classifies_correctly` |
| Vulnerability scan | `pip-audit` against the lockfile; a scan that did not run **fails** the gate | `test_a_vulnerability_scan_that_cannot_run_is_reported_as_not_run` |
| Immutable CI actions | Every action pinned to a commit SHA with the version in a comment | reviewed in `ci/ci.yml` |

## Data-protection controls (new)

| Control | Implementation | Regression test |
|---|---|---|
| Consistent backup | `VACUUM INTO` snapshot plus a manifest with SHA-256, size, schema version, counts and audit-chain verdict | `tests/unit/test_backup.py` |
| Verified restore | Refuses an unverified backup, refuses to overwrite without `force`, refuses a symlink target, removes stale WAL sidecars | `test_restore_refuses_a_tampered_backup`, `test_restore_refuses_a_symlink_target` |
| Retention | Prunes by count and age and never deletes the newest backup | `test_prune_never_deletes_the_only_backup` |
| Crash recovery | A process killed mid-effect is reconciled; the claimed action is refused as `already_claimed` and the effect is not applied twice | `tests/integration/test_crash_recovery.py` |

## Generated-code isolation (new)

`src/jarvis/selfdev/isolation.py` and `isolation_bootstrap.py`.

* **Default:** the null backend. Nothing is isolated, so nothing is executed. The shipped
  behaviour is unchanged and still refuses.
* **Linux:** new user, mount, PID and network namespaces, then `pivot_root` into a minimal tmpfs
  containing read-only binds of the system directories the interpreter needs, a private `/tmp`,
  a minimal `/dev` of individual device nodes, and one read-write bind of the isolated worktree at
  its original path. A fresh `proc` mount is attempted; a bind of the **host** `/proc` is never
  used, because `/proc/<pid>/root` would re-open the host filesystem.
* **Proof, not assumption:** the backend only reports itself verified when a real probe inside the
  sandbox failed to reach a real loopback listener, failed to write outside the worktree, failed
  to see the host repository, ran as PID 1, showed applied resource limits and showed a scrubbed
  environment.
* **Windows:** a job object bounds processes and resources but does not isolate the filesystem or
  the network, so the backend never reports itself verified and execution stays blocked.

Coverage: `tests/security/test_isolation_backend.py`, including a real sandboxed `pytest` run that
proves the host repository is invisible and the network is unreachable from inside.

## CTRL-01 controls

Unchanged from the previous report: scoped session, exclusive input lease, application and
operation scope, origin scope at the policy layer, R2 never granted, observation freshness and
presence, target / process / window-handle / DPI / focus verification, owner takeover, emergency
release, action budget, expiry, observation scoping, protected surfaces and API protection.

## DEV-SELF-01 controls

Unchanged from the previous report, plus the verified isolation backend above.

## Phase 4 controls (new)

| Control | Implementation | Regression test |
|---|---|---|
| Memory poisoning | Untrusted content is stored as data with provenance and quarantined; an injected instruction cannot become active behaviour or be replayed as an instruction | `tests/security/test_memory_poisoning.py` |
| Memory isolation | Memory tables are namespaced `memory_*` and the task layer never writes them | `test_asi06_memory_tables_are_namespaced_and_never_written_by_the_task_layer` |
| Owner deletion | Deletion removes the record **and** its index entries | `tests/unit/test_memory_index.py` |
| MCP trust | Allow-list, owner enablement, schema validation, credential-argument refusal, R3 denial, a decision object for every call | `tests/security/test_mcp_trust.py` |
| Scheduler idempotency | At-most-once delivery across a restart; uncertain delivery needs owner acknowledgement | `tests/security/test_scheduler_dedupe.py` |
| No send capability | Gmail may create drafts only; a test reads the source to prove no transmission path exists | `tests/unit/test_integrations_gmail.py` |

## Phase 5 and 6 controls (new)

| Control | Implementation | Regression test |
|---|---|---|
| Publish guard | Publishing is impossible without a separate single-use owner token; visibility is private-only; analytics is read-only | `tests/security/test_youtube_publish_guard.py` |
| No live creative provider | Every remote adapter reports `not_authorised` and the module contains no network client | `tests/security/test_creative_refusals.py` |
| No live broker | No real-money trading, no payment and no live order path; the simulation is labelled everywhere | `tests/security/test_markets_no_live_orders.py` |
| Central agent gateway | An agent can never approve its own action and no agent can approve another | `tests/security/test_agents_approval.py` |
| Mobile isolation | Loopback only, short-lived credentials, durable revocation, scoped approvals, no packaging | `tests/security/test_mobile_isolation.py` |
| Voice isolation | No network client in the package; mute provably stops capture; no credential in any record | `tests/security/test_voice_isolation.py`, `tests/security/test_voice_refusals.py` |

## Deliberate non-guarantees

* The audit chain **detects** tampering; it does not prevent it.
* Path checks are defence in depth, not a race-proof sandbox.
* Generated-code execution is refused by default, and cannot be verified on Windows.
* Redaction is a filter, not a guarantee that arbitrary free text cannot leak a secret.
* The CLI trusts the local OS user and is not a network security boundary.
* No provider is authorised, so no live AI integration is claimed.
* The end-to-end suite proves the HUD against a real server and browser, not the owner's desktop.

## What was not done

No credential was created, read, stored or transmitted. No payment was made. No external
submission, upload or live provider request was performed. No software was installed on the
owner's PC. The old `mihran94/JARVIS-AI` repository was not modified and its data was never read
as a test environment.
