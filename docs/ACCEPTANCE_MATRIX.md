# Acceptance matrix | Phase 1

Status on 2026-12-04. "Met" means implemented **and** covered by a passing test or a live
run on this PC. A skip is not a pass, and a mock is not a live integration.

| Requirement | State | Evidence / remaining work |
|---|---|---|
| CORE-01 Task orchestration | **Met** | Typed task, bounded steps, durable state, enforced limits. `tests/integration/test_orchestrator.py` |
| CORE-02 Persistent queue and recovery | **Met** | Restart preserves QUEUED; in-flight becomes NEEDS_RECONCILIATION and is never re-dispatched. `tests/integration/test_durability.py` |
| SEC-01 Owner-controlled policy | **Met** | R0 allow; R1/R2 exact single-use approval; R3 denied. 11 explicit denial reasons in `policy/engine.py` plus the derived `R3_deny`. `tests/unit/test_policy.py`, `tests/security/test_asi_regressions.py` |
| SEC-02 Emergency stop | **Met** | Immediate, no confirmation; cancels eligible work; reports in-flight; resume never resurrects. Audio is `not_configured` because Phase 1 has no audio |
| WIN-01 Windows operator | **Partial** | Real CPU/RAM/disk/GPU read from this PC. Allowlisted app launch and semantic UIA are Phase 3 |
| FILE-01 File workspace | **Met** | Fresh file, byte-verified read-back, checksum, exact path reported; traversal, overwrite and reparse points rejected. `tests/security/test_workspace_escape.py` |
| UI-01 M-CORE HUD | **Met** | React 19 + TypeScript + Vite HUD, built and served from `apps/hud/dist`. Live backend state only; approval preview with exact action hash; stop/resume; unavailable controls labelled "not configured". Verified in a real browser |
| VOI-01 Live multilingual voice | Not started | Phase 2. No provider, microphone, VAD or language test |
| MEM-01 Owner memory | Not started | Phase 4. `/api/memory` returns 501 `not_configured` |
| BROW-01 Authorized browser task | Not started | Phase 3 |
| MCP-01 Tool integration | Not started | Phase 4 |
| PA-01 Personal assistant | Not started | Phase 4 |
| DEV-01 Developer studio | Not started | Phase 5 |
| CRE-01 Creative studio | Not started | Phase 5 |
| YT-01 YouTube workflow | Not started | Phase 5 |
| OFF-01 Offline fallback | Not started | Phase 6 |
| MOB-01 Phone companion | Not started | Phase 6 |
| EXT-01 Business, smart home, market research | Not started | Phase 6 |

## Phase 1 exit gate

Blueprint gate: *"Mock end-to-end task and negative/security tests pass; restart and stop
proven."*

| Gate item | Result |
|---|---|
| Mock end-to-end task | **Pass** — live in the HUD on this PC, two tasks SUCCEEDED, files verified |
| Negative and security tests | **Pass** — 263 backend tests + 25 frontend tests, 0 failed, 0 skipped |
| Restart proven | **Pass** — QUEUED survives; in-flight reconciles; nothing re-dispatched; a completed task and its evidence survived two restarts |
| Stop proven | **Pass** — blocks submit, run and broker dispatch; resume does not resurrect |
| Audit integrity | **Pass** — chain intact (27 checked) after the live demos |

## Blueprint section 12 demo script

| Step | Result |
|---|---|
| 1. Start from CMD in mock mode; HUD shows actual stats and mock provider | **Done** — `Backend: online (live)`, `Provider: mock (no AI inference)`, real CPU/RAM/GPU |
| 2. Submit the system-report goal | **Done** — planned 2 actions, 1 needing approval |
| 3. Display planned actions with the exact destination | **Done** — exact path and action hash shown before approval |
| 4. Execute, validate content, existence and checksum | **Done** — `file pass: 981 bytes read back and byte-identical (sha256 5b55c64a…)`, and `react-check.txt` verified at 15 bytes on disk |
| 5. Deny a second file action; out-of-scope path and expired approval blocked | **Covered by tests** — not replayed live |
| 6. Restart with a queued task; simulate an uncertain effect | **Covered by tests** — `tests/integration/test_durability.py` |
| 7. Stop all tasks; no further dispatch; accurate in-flight status | **Covered by tests** — `test_asi10_*`, `test_stop_and_resume` |
| 8. Record automated tests and Windows evidence | **Done** — this matrix, `TEST_EVIDENCE.md`, `DEV_REPORT.md` |

Steps 5–7 are proven by automated tests rather than a live replay; that is stated rather
than implied.

## Not yet accepted

- Any live provider, credential or budget.
- Any repository or branch. None was created.
- Playwright end-to-end coverage for the HUD. Its coverage is 25 vitest tests plus the live
  browser verification recorded in `TEST_EVIDENCE.md`.
