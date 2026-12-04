# JARVIS M-CORE 2.0 | Phase 1 safe core + HUD

A new standalone project. The existing JARVIS-AI project is not used, read for reuse, or
modified.

**Phase 1 scope:** durable task queue, owner-controlled policy, single-use approvals, audit
with tamper detection, cancellation and emergency stop, real system statistics, safe
workspace file creation, a loopback API and a local HUD.

**Not in Phase 1:** no live AI provider, no microphone, no browser automation, no Windows UI
Automation, no memory, no MCP, no scheduler. The `mock` provider label means exactly that —
a deterministic rule-based planner, no inference. The single system report uses real local
measurements.

No installer, no EXE, no automatic installation, no repository.

## Requirements

Python 3.12+ for the backend. The backend dependencies Phase 1 needs (`psutil`,
`fastapi`, `uvicorn`, `pydantic`, `websockets`, `httpx`, `pytest`) were already present on
the build machine and are pinned in `pyproject.toml` extras.

The HUD is a React 19 + TypeScript + Vite project and **does** need `npm install` in
`apps/hud`; its resolved versions are locked in `apps/hud/package-lock.json`. The backend
serves the built `apps/hud/dist/` output and never serves source.

Run `run_jarvis.cmd doctor` to see exactly what is present and what is missing, with the
install command for each. It writes nothing. `run_jarvis.cmd` itself installs nothing.

## Build the HUD

```bat
cd apps\hud
npm install
npm run build
```

If `apps/hud/dist` is missing, `/` returns HTTP 503 with the exact build command rather than
a blank page. The CLI remains fully usable meanwhile.

## Run (Windows CMD)

```bat
run_jarvis.cmd doctor
run_jarvis.cmd serve
```

`serve` prints a **one-time bootstrap URL**. Open it in a browser to start an owner
session. The token is single-use and expires in 10 minutes; opening
`http://127.0.0.1:8765/` without a session shows only a "No owner session" notice, so
restart `serve` to get a fresh URL.

The server binds loopback only and refuses any other address.

### Command line

The CLI is the local owner's direct channel: it runs as the OS user and needs no session.
It is not a network security boundary. Every state change goes through the same policy
engine, approval service and tool broker as the API.

```bat
run_jarvis.cmd submit "check my PC and create a system report"
run_jarvis.cmd status
```

Review the printed plan, including each action's exact destination and `action_hash`. Then,
with the real values from that output:

```bat
run_jarvis.cmd approve ACTION_ID ACTION_HASH
run_jarvis.cmd run TASK_ID
run_jarvis.cmd show TASK_ID
```

Other commands:

| Command | Effect |
|---|---|
| `doctor` | Non-destructive preflight; writes nothing |
| `capabilities` | Registered tools, providers and limits |
| `status` | Provider, profile, stop state, tasks, audit chain |
| `deny ACTION_ID` | Deny one action and cancel its task |
| `cancel TASK_ID` | Cancel a task that has not finished |
| `stop` | Emergency stop: immediate, no confirmation |
| `resume` | Reopen planning; never resurrects a cancelled task |
| `recover` | Startup scan; never re-dispatches an interrupted task |
| `audit [--limit N]` | Recent events and chain verification |
| `serve [--host] [--port] [--no-hud]` | Loopback API and HUD |

Global options: `--root PATH`, `--provider mock`, `--profile auto|lite|hybrid|ultra`.

### A goal the mock planner understands

The mock planner recognises only three intents, always emitted in a fixed order:

1. system statistics (read-only, runs without approval)
2. a JSON system report in the approved workspace (needs your exact approval)
3. a named text file in the approved workspace (needs your exact approval)

Anything else is reported as `unsupported_intent` and the task is BLOCKED. It does not
guess.

## Safety model in one paragraph

R0 read-only actions run within scope and are logged. R1 and R2 need an exact, single-use,
expiring approval bound to a normalised action hash, so an approval cannot be moved to a
different destination, tool or argument set. R3 is denied by default. Any non-zero cost is
denied in Phase 1. Files are created exclusively, fsynced, read back and byte-compared
before an action may be reported as succeeded. A claimed action that was interrupted is
never re-dispatched. Emergency stop blocks new dispatch immediately and reports in-flight
work it cannot undo. The audit chain detects tampering; it does not prevent it.

Read `docs/THREAT_MODEL.md` for the full model and the explicit non-guarantees.

## Layout

```text
run_jarvis.cmd              launch only; installs nothing
pyproject.toml              pinned optional extras, pytest and ruff config
config/default.toml         safe defaults; startup fails if an unimplemented feature is on
scripts/doctor.py           non-destructive preflight
apps/hud/                   React 19 + TypeScript + Vite HUD; backend serves dist/
src/jarvis/
  core/        errors, clock, canonical hashing, ids, redaction, safe paths
  storage/     SQLite (WAL, savepoint transactions), migrations, repositories, mapping
  policy/      risk table, pinned tool registry, decision engine
  approvals/   single-use, hash-bound, expiring approvals
  audit/       append-only log with a SHA-256 hash chain
  tasks/       typed records, bounded state machine, orchestrator
  providers/   adapter contract, deterministic mock planner, explicit router
  tools/       tool contract, create-and-verify helper, three tools, execution broker
  verification/ evidence producers
  diagnostics/ real system stats, doctor
  api/         loopback FastAPI app, session auth, event hub
  config.py    safe defaults and feature-flag refusal
tests/unit/  tests/integration/  tests/security/
docs/         blueprint, threat model, acceptance matrix, evidence, ADRs, dev report
```

## Data location

By default `%LOCALAPPDATA%\JarvisMCore2`, deliberately separate from the old project. Do
not point `--root` at a directory belonging to the existing JARVIS or at a shared or
untrusted directory. A pre-existing Phase 0A database is refused rather than migrated; see
ADR-0004.

## Tests

```bat
python -m ruff check src tests scripts
python -m pytest -q

cd apps\hud
npm run typecheck
npm run build
npm run test
```

263 backend tests: 116 unit, 71 integration, 76 security. Zero failures, zero skips.
Plus 25 HUD tests: 18 pure-derivation and 7 component.

## Documentation

| Document | Contents |
|---|---|
| `docs/MASTER_BLUEPRINT.md` | The specification this implements |
| `docs/DEV_REPORT.md` | Hardware, starter baseline, what was built, errors fixed, remaining tasks |
| `docs/THREAT_MODEL.md` | Controls, non-guarantees, OWASP ASI coverage, known gaps |
| `docs/ACCEPTANCE_MATRIX.md` | Requirement-by-requirement state and the Phase 1 exit gate |
| `docs/TEST_EVIDENCE.md` | Commands, exit codes, live-run observations, what was not tested |
| `docs/ADR/` | Recorded architecture decisions, including `ADR-0002-react-typescript-vite-hud.md` |
| `docs/legacy/PHASE0A_STARTER_TEST.md` | The original starter test, preserved for traceability |

## Known limitations

- `WIN-01` is partial: app launch and semantic UI Automation are Phase 3.
- Approval is per-action only; narrowly scoped session permission for R1 is not implemented.
- No backup, restore or retention workflow yet.
- No Python lockfile; versions are pinned in `pyproject.toml` extras. The HUD has a real
  lockfile.
- `.github/workflows/ci.yml` is the starter's file, still references the removed Phase 0A
  API, and has never run on GitHub. It needs rewriting.
- No Playwright end-to-end test for the HUD.
