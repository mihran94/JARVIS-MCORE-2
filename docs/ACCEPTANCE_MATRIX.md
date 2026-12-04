# Acceptance matrix | Phase 1 + CTRL-01 + DEV-SELF-01

**Date:** 2026-12-04. Baseline: Master Blueprint v1.2, Execution Roadmap v1.3.

"Met" means implemented **and** covered by a passing test or a recorded live run. A skip is
not a pass, and a mock is not a live integration.

| Requirement | State | Evidence / remaining work |
|---|---|---|
| CORE-01 Task orchestration | **Met** | Typed records, bounded steps, durable state. `tests/integration/test_orchestrator.py` |
| CORE-02 Persistent queue and recovery | **Met** | QUEUED survives a restart; in-flight becomes NEEDS_RECONCILIATION, never re-dispatched. `tests/integration/test_durability.py` |
| SEC-01 Owner-controlled policy | **Met** | R0 allow, R1/R2 exact single-use approval, R3 denied. `tests/unit/test_policy.py`, `tests/security/test_asi_regressions.py` |
| SEC-02 Emergency stop | **Met** | Blocks dispatch, cancels eligible work, releases held input, reports in-flight. `test_emergency_stop_releases_keys_and_ends_the_session` |
| VOI-01 Live multilingual voice | Not started | Phase 2. Needs an authorised provider credential and a spending cap |
| WIN-01 Windows operator | **Partial** | Real system statistics. Allowlisted app launch and semantic UIA are Phase 3 |
| FILE-01 File workspace | **Met** | Fresh file, byte-verified read-back, checksum, exact path. Traversal, overwrite and reparse points refused. `tests/security/test_workspace_escape.py` |
| UI-01 M-CORE HUD | **Met** | React 19 + TypeScript + Vite HUD served from `apps/hud/dist`, plus Computer Control and Self-Development panels. 25 vitest tests |
| **CTRL-01 Universal computer control** | **Partial — engine implemented, live acceptance unverified** | Typed tools, scoped sessions, exclusive lease, target/process/window/DPI/focus/freshness verification, owner takeover, emergency release, honest per-app capability matrix. `tests/security/test_control_safety.py`. **Outstanding:** an owner-observed mouse-and-keyboard workflow on the live desktop, and one authorised real browser submission |
| MEM-01 Owner memory | Not started | Phase 4 |
| BROW-01 Authorized browser task | **Partial** | Playwright DOM adapter and an enforced origin allow-list. A real site workflow still needs owner approval |
| MCP-01 Tool integration | Not started | Phase 4 |
| PA-01 Personal assistant | Not started | Phase 4 |
| DEV-01 Developer studio | Not started | Phase 5 |
| **DEV-SELF-01 Autonomous self-development** | **Partial — engine implemented, live provider unverified** | Gap detection cross-checked against the filesystem, prompt minimisation, six provider adapters, response sanitisation, isolated worktree, bounded retry and review bundle logic; generated tests are blocked without verified OS isolation; never activated or merged. `tests/security/test_selfdev_isolation.py`. **Outstanding:** one authorised real AI request and response, and a verified isolated executor |
| CRE-01 Creative studio | Not started | Phase 5 |
| YT-01 YouTube workflow | Not started | Phase 5 |
| OFF-01 Offline fallback | Not started | Phase 6 |
| MOB-01 Phone companion | Not started | Phase 6 |
| EXT-01 Business, smart home, market research | Not started | Phase 6 |

## CTRL-01 acceptance detail

| Blueprint requirement | State |
|---|---|
| Discover application names, launch paths, PIDs, window handles, geometry, DPI, accessibility trees, browser tabs | **Met** — `control/inventory.py`, `control/adapters/windows.py` |
| Typed broker tools for open/close/switch, inspect, click, double-click, right-click, scroll, drag/drop, key press/release, hotkey, type, clipboard, navigation, tab switching, verification | **Met** — 19 tools in `control/tools.py` |
| Screenshots, vision and OCR only during a visibly active, consented session | **Met** — observation requires an approved session |
| Coordinate matching on target, process, tab, geometry, DPI, focus and a fresh observation | **Met** — `ControlSessionManager.check_action` |
| Re-observe after each meaningful action | **Met** — the broker re-observes per action |
| Avoid blind coordinate macros and unbounded loops | **Met** — per-action coordinates must be inside the target geometry; a session action budget bounds the loop |
| Support Chrome, Edge, Firefox, VS Code and Antigravity when installed and authorised | **Met** as an inventory and capability matrix; **unverified** per application |
| Every input action passes the same policy and broker | **Met** — control actions are normal broker actions |
| One exclusive desktop input lease | **Met** — `ControlLease` |
| HUD controller indicator, current app/tab/action, manual takeover, emergency stop, focus-loss abort, timeout, cancellation, key/button release | **Met** — `ControlPanel.tsx` and the control engine |
| Do not suppress owner input or capture passwords; do not copy secrets into clipboard, logs, screenshots or provider requests | **Met** — credential surfaces are blocked from the inventory; typed text is never logged |
| Verify a mouse/keyboard workflow in a safe test app | **Partial** — proven against the deterministic simulator in the live server and in the test suite; the UI Automation and Playwright code paths are unit-tested but were not exercised live on this machine (`import pywinauto` fails here), so the live desktop run is outstanding |
| Browser fixture: navigate, type, select, scroll, submit only after approval, verify result | **Partial** — the adapter and the origin allow-list are implemented and tested; a real submission needs owner approval |
| Test target/focus mismatch, stale screen, unauthorised URL/window, malicious on-screen instructions, DPI/multi-display, owner interference, emergency stop, key/button release, uncertain external effect | **Met** — `tests/security/test_control_safety.py` |

## DEV-SELF-01 acceptance detail

| Blueprint requirement | State |
|---|---|
| Compare approved ids with read-only source, tests and capability inventory; select a bounded low-risk task; exclude credentials, private runtime data and the old JARVIS project | **Met** — `selfdev/gaps.py`, `docs/TRACEABILITY.json` |
| Generate provider-specific prompts with minimal approved context | **Met** — `selfdev/prompts.py`, with approval, policy, audit, sandbox, credential and config source excluded and the prompt capped |
| Adapters using official APIs, CLIs, SDKs or permitted browser workflows; no undocumented interface or automatic installation | **Met** as adapters that report their own capability; **blocked** at the live step for want of an authorised credential |
| Collect responses as untrusted data; record provenance, model, usage and request ids | **Met** — `ProviderResponse` |
| Extract patches and reject unexpected files, path escape, secret requests, arbitrary commands and malicious instructions | **Met** — `selfdev/sanitize.py` |
| Second reviewer when available; independent deterministic tests remain mandatory | **Partial** — the deterministic suite is mandatory; a second AI reviewer is not wired |
| Per-task isolated workspace/worktree outside the running app and owner data, with the prescribed layout | **Met** — `selfdev/workspace.py` |
| Scoped file editing, not blind paste-and-run | **Met** — patches are applied with `git apply --check` first, into the worktree only |
| Execute only in an isolated environment with limited filesystem, network, CPU, time and credentials; stop if isolation is unavailable | **Partial** — fail-closed refusal implemented; no generated subprocess is launched. The OS isolation backend remains unimplemented. See `docs/KNOWN_ISSUES.md` and the new regression test. |
| Apply only to allowed paths; test, inspect failures, ask for a targeted correction, retest under bounded retries | **Met** — one bounded retry after a worktree reset |
| Record commands, exit codes, evidence, diff, dependency/license/SBOM and secret/security scan results | **Partial** — commands, exit codes, diff and the secret scan are recorded; SBOM is not generated |
| Produce a verified bundle with a rollback plan; owner reviews and approves; never self-merge or self-activate | **Met** — `activated: false`, `merged: false`, a written rollback plan |
| Cannot modify its active runtime, approval mechanism, execution policy, sandbox, emergency stop, credentials, permissions or deployment controls | **Met** — those paths are rejected as forbidden targets, and the worktree is outside the source tree |
| HUD panels for both engines with real backend data | **Met** — `ControlPanel.tsx`, `SelfDevPanel.tsx` |
| Test provider failure, malicious output, unauthorised file writes, forbidden tool/permission changes, cost and retry limits, cancellation, review denial and rollback | **Met** — `tests/security/test_selfdev_isolation.py` |
| Mock tests do not establish live AI integration | **Honoured** — every non-mock provider reports `not_authorised` |

## Phase 1 exit gate

| Gate item | Result |
|---|---|
| Mock end-to-end task | **Pass** — live in the HUD, task SUCCEEDED, file verified |
| Negative and security tests | **Prior baseline pass** — 344 backend tests + 25 HUD tests, 0 failed, 0 skipped. New sandbox regressions require latest branch CI. |
| Restart proven | **Pass** — QUEUED survives; in-flight reconciles |
| Stop proven | **Pass** — blocks dispatch; releases held input |
| Audit integrity | **Pass** — chain intact |

## Not yet accepted

- Any live provider credential, entitlement or budget.
- An owner-observed live desktop mouse and keyboard workflow. Blocked by the owner's
  authorisation **and** by a missing native dependency on this machine (`mfc140u.dll`), so
  the CTRL-01 Windows adapter cannot send input here.
- One authorised real browser submission.
- A `LICENSE`.
