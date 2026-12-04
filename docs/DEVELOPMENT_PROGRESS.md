# Development progress

**Date:** 2026-12-04
**Project:** `%USERPROFILE%\Documents\MiniMax\JARVIS M-CORE 2.0\jarvis-mcore-2`
**Repository:** `mihran94/JARVIS-MCORE-2` (public)
**Branches:** `main` is the published baseline; `dev/master-development` carries the new work.
**No merge to `main` has been performed.**

## Phase status against Master Blueprint v1.2

| Phase | Blueprint deliverables | State | Evidence |
|---|---|---|---|
| 0 | Local preflight and foundation | **Complete** | `docs/DEV_REPORT.md` records the actual hardware, the starter baseline and the Windows drive-root fix |
| 1 | Safe core and HUD | **Complete** | 344 backend tests, 25 HUD tests, live browser verification |
| 2 | Live voice | **Not started — BLOCKED** | Needs an authorised provider credential, an account entitlement and a spending cap |
| 3 | Windows operator and browser agent | **Partial** | CTRL-01 engine exists and is tested; live desktop and browser acceptance outstanding |
| 4 | Memory, MCP, personal assistant | Not started | — |
| 5 | Developer, creative, self-development | **Partial** | DEV-SELF-01 engine exists and is tested; a real authorised AI request is outstanding |
| 6 | Mobile, offline, extensions | Not started | — |
| 7 | Security, reliability, release | Not started | — |
| 8 | GitHub source sync and CI | **Complete** | Public repository, repaired CI, real runs reported in `docs/TEST_EVIDENCE.md` |

## What was built this session

### CTRL-01 — Universal Computer Control Engine (`src/jarvis/control/`)

- 19 typed broker tools registered in the pinned registry, each with a declared effect list
  and a strict argument schema. There is no free-form action string.
- Owner-approved, time-limited **control sessions**. A session narrows risk; it never grants
  it. An empty scope allows nothing, and a session must declare at least one application and
  one operation category.
- One **exclusive desktop input lease**, so two workflows cannot fight over the mouse and
  keyboard.
- **Target verification** before every effect: application, process id, window handle, DPI,
  foreground focus and observation freshness. A stale or mismatched observation refuses.
- **Re-observation** after every meaningful action.
- **Owner takeover detection** — the owner's own input aborts the action.
- **Emergency stop** ends the session, releases the lease and releases every pressed key
  and mouse button.
- Adapters: a deterministic **simulator** (used by CI, so the suite never touches the real
  mouse), **Windows UI Automation** via pywinauto, **Playwright** for browser DOM control,
  and a **screen capture** adapter with optional local OCR.
- An installed-application inventory with a per-application capability status:
  `supported` / `limited` / `blocked` / `not_tested`. An application that was never
  exercised is never reported as working.
- `R2` actions, such as a browser form submission, are **never** satisfied by a session
  grant; they always need an exact, single-use approval.

### DEV-SELF-01 — Autonomous Self-Development Engine (`src/jarvis/selfdev/`)

- **Gap detection** against the blueprint's requirement ids, cross-checked against
  `docs/TRACEABILITY.json`, which is itself verified against the filesystem. A claim of
  "implemented" with no test file on disk is downgraded to `unverified` rather than
  trusted.
- **Provider-specific prompt generation** with minimal, filtered context. Approval, policy,
  audit, sandbox, credential and configuration source are never carried to a provider, and
  the total prompt is capped.
- **Adapters** for MiniMax, OpenAI, Gemini, Codex and Ollama. Each reports its own
  capability status. No credential or authorisation exists, so every one of them reports
  `not_authorised` rather than pretending to have called an AI.
- **Response sanitisation**: path escape, forbidden target paths, credential requests,
  arbitrary commands and instruction injection are all rejected, with the reason recorded.
- **Isolated Git worktree** outside the running source tree, on its own branch, with the
  blueprint's `plan/ prompts/ responses/ workspace/ tests/ reports/ patches/ rollback/`
  layout and a written rollback plan.
- **Sandboxed test execution**: an allowlisted command, a scrubbed environment with no
  credentials, a wall-clock ceiling, and a hard refusal to accept a run that cannot be
  isolated.
- **Bounded correction retry** that resets the worktree before re-applying.
- A **reviewable change bundle**: diff, test results, secret scan, rollback plan, and
  `activated: false` / `merged: false` always.

### HUD

Two new panels with real backend data: **Computer control** (controller state, approved
applications and operation categories, adapter status, observable targets) and
**Self-development** (gap list, provider status, latest change bundle).

## Verification

| Check | Command | Result |
|---|---|---|
| Lint | `python -m ruff check src tests scripts` | exit 0 |
| Backend tests | `python -m pytest -q` | **344 passed**, 0 failed, 0 skipped |
| Backend suites | unit 117, integration 71, security 156 | — |
| HUD typecheck | `npm run typecheck` | exit 0 |
| HUD tests | `npm run test` | **25 passed** |
| HUD build | `npm run build` | exit 0, 259 kB JS / 10 kB CSS |
| Doctor | `python scripts/doctor.py` | exit 0, writes nothing |
| Live server | `run_jarvis.cmd serve` | `/health` 200, `/api/*` 401 without a session |
| Live control round trip | simulator-backed | session 201, action `QUEUED` → run → **SUCCEEDED** |

## Honest gaps

1. **No live provider.** No credential, entitlement or budget has been authorised. Every
   non-mock provider adapter reports `not_authorised`. A mock pass does not establish the
   live AI integration that section 8B's acceptance requires.
2. **No owner-observed live desktop workflow.** The control engine is exercised against the
   deterministic simulator. The UI Automation and Playwright code paths exist and are
   unit-tested, but they were **not** exercised live on this machine: the CTRL-01 Windows
   adapter cannot send input here because `import pywinauto` fails on a missing native
   dependency (`mfc140u.dll`, the Unicode MFC runtime), and the Playwright browser was never
   launched against a real page. Two separate blockers sit in front of the desktop
   acceptance: the owner's authorisation, **and** that missing runtime. The Windows adapter
   reports itself `UNAVAILABLE` for exactly that reason and says so in the HUD.
3. **No authorised real browser submission.** The DOM adapter exists and the origin
   allow-list is enforced; a real submission still needs owner approval.
4. **No application is reported as `supported`.** The blueprint requires that an untested
   application is never reported as working, so `supported` is reserved for an application
   whose adapter was exercised against it here. On this machine the live inventory reports
   `not_tested` for every entry.
5. **Network isolation is not enforced at the OS level** in the sandbox. The environment is
   scrubbed and the command is allowlisted, but a firewall rule was not configured.
6. **No Playwright end-to-end suite** for the HUD.
7. **No Python dependency lockfile**; the HUD has one.
8. **CI actions are not pinned to immutable SHAs** and still target Node 20.
9. **No `LICENSE` file**; the repository is unlicensed until the owner chooses one.
10. **The Computer control action row starts below the fold at 1280×720** and is not
    viewport-pinned, because it sits inside the panel's own scroll container. It is fully
    visible once the page is scrolled (from scrollY ≈ 42) and clear of the sticky command
    bar from scrollY ≈ 92 onward. Measured in `docs/TEST_EVIDENCE.md`; recorded in
    `docs/KNOWN_ISSUES.md`.
