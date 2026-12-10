# JARVIS M-CORE 2.0 | local-first personal AI and agent operating platform

A standalone M-CORE project with its own HUD and private runtime data. At the owner's
request, selected planning and automation patterns from JARVIS-AI are adapted through
the existing M-CORE broker. See `docs/LEGACY_CAPABILITY_PORT.md` for exact provenance
and scope. The original repository and its runtime data are unchanged.

**Core (Phases 0–1):** durable task queue, owner-controlled policy, single-use approvals,
audit with tamper detection, cancellation and emergency stop, real system statistics, safe
workspace file creation, a loopback API and a local HUD.

**Delivered engines (Phases 2, 4, 5, 6):** a voice architecture on deterministic fixtures,
owner-controlled memory with a trusted MCP host and a durable scheduler, a creative studio
and a ten-stage YouTube workflow with a publish guard, and hardware profiles, an offline
registry, mobile pairing, a central agent gateway, an office assistant and a paper-trading
simulation. Every one of them reports honestly what is authorised, what is fixture-backed
and what is deliberately disabled. See `docs/DEVELOPMENT_PROGRESS.md` and
`docs/ACCEPTANCE_MATRIX.md`.

**CTRL-01 Universal Computer Control:** typed broker tools for mouse, keyboard, clipboard
and window control, plus browser DOM control. Every action is scoped to an owner-approved,
time-limited session and is verified against a fresh observation of the target.
See `docs/ADR/ADR-0006-universal-computer-control-engine.md`.

**DEV-SELF-01 Autonomous Self-Development:** JARVIS can find a missing capability, ask an
authorised AI provider for code, apply it in an isolated Git worktree and prepare a
reviewable change bundle. Generated-code tests require a verified OS isolation backend and refuse without it. It never activates, merges or deploys anything. See `docs/ADR/ADR-0007-autonomous-self-development-engine.md`.

**Live acceptance outstanding:** no owner-observed live AI provider session, no live microphone or speaker
hardware, no Windows UI Automation acceptance, no authorised Google, weather, news, YouTube,
creative or broker integration, and no model download. Cloud transports require an injected credential **and** explicit authorisation.
The optional local planner needs explicit `--provider ollama-local --local-model <installed-model>`
selection, uses loopback only and never downloads or starts anything. The
`mock` provider label means exactly that — a deterministic rule-based planner, no inference.
The single system report uses real local measurements.

### Optional local intelligence

Before real inference at zero API spend, verify cloud features are disabled on
the running Ollama daemon. The [Ollama FAQ](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
describes the setting and the startup-log confirmation. An inventory entry or a
loopback address alone does not establish local execution. Select the exact already
installed local model name:

```bat
run_jarvis.cmd --provider ollama-local --local-model "<exact-installed-model>" serve
```

This authorises local planning on `127.0.0.1:11434`; it does not authorise tool effects.
The model proposes one registered tool call, with at most two bounded generation requests.
The HUD shows the actual selected provider. Existing exact approvals, scoped control
sessions, emergency stop, fresh-target checks and verification still govern execution.
Remote-backed or ambiguous model inventory entries block the task before any prompt
is sent, as do missing models. Missing/ambiguous targets and malformed replies also
block the task. Owner-reviewed checkpoint missions can sequence these proposals with
durable approval waits and verified prior-result context; see `docs/MISSION_EXECUTION.md`.
This is not general chat or an open-ended dynamic ReAct loop. Model quality, real owner
audio and actual desktop automation still need live acceptance. Do not enable paid
providers for this acceptance.

No installer, no EXE, no automatic installation.

## Requirements

Python 3.12+ for the backend. Dependencies are pinned in `pyproject.toml` extras and
resolved with hashes in `requirements.lock` (product, tests and lint) and
`requirements-dev.lock` (adds the browser end-to-end and audit tooling). Install with
`python -m pip install --require-hashes -r requirements.lock`. `docs/SBOM.cdx.json` is the
generated CycloneDX SBOM for that set.

The HUD is a React 19 + TypeScript + Vite project and **does** need `npm install` in
`apps/hud`; its resolved versions are locked in `apps/hud/package-lock.json`. The backend
serves the built `apps/hud/dist/` output and never serves source.

Run `run_jarvis.cmd doctor` to see exactly what is present and what is missing, with the
install command for each. It writes nothing. `run_jarvis.cmd` itself installs nothing.

Run `run_jarvis.cmd setup` for the guided setup: it measures this installation now
and prints each step with its state, the reason and the exact command that moves it
forward. It reads only - it installs nothing, downloads nothing and spends nothing.

## Build the HUD

```bat
cd apps\hud
npm install
npm run build
```

If `apps/hud/dist` is missing, `/` returns HTTP 503 with the exact build command rather than
a blank page. The CLI remains fully usable meanwhile.

## Run (Windows CMD)

### Native desktop window

With a built HUD (included in the desktop ZIP), run:

```bat
setup_desktop.cmd
start_jarvis.cmd
```

The explicit setup creates `.venv` and installs the core and optional desktop
hash-pinned lockfiles. It requires Python 3.12+ and internet. The desktop ZIP
includes the built HUD, so this path needs no Node.js. Source checkouts must build
the HUD first using Node.js 22.

`start_jarvis.cmd` opens the same M-CORE interface in a native Windows WebView2
window. It owns its loopback server and redeems the usual one-time owner bootstrap
inside that window. No URL copy, separate browser tab or custom Python/tool bridge
is needed. Normal startup installs nothing. Close the window or press Ctrl+C in
CMD to stop the server and end the control session. Queued work is never replayed
by the desktop shell.

Microsoft Edge WebView2 Runtime and .NET Framework 4.6.2+ are native prerequisites;
the Python setup does not install them. See the [pywebview engine prerequisites](https://pywebview.flowrl.com/guide/web_engine)
and [Microsoft WebView2](https://developer.microsoft.com/en-us/microsoft-edge/webview2/).
The shell forces `edgechromium`, uses private session storage, and disables
file-URL access and downloads. It does not configure providers or desktop/audio
dependencies. Real Windows rendering and owner voice/app workflows still need
acceptance on the target PC.

Normal desktop startup uses real local workflows, not the test mock. Try
`/snapshot` for the actual approval and verification workflow. Without an explicit
task model, unsupported requests report that limitation rather than returning demo
results. Configure Gemini Live in Settings for voice; starting the app never calls
a provider, downloads a model, or opens the microphone.

Advanced use: `run_jarvis.cmd --provider ollama-local --local-model "<installed-model>" desktop`.
The explicit mock mode remains available for development and tests outside the desktop.
`run_jarvis.cmd desktop --port 8766` selects another owned loopback port. A busy port
is refused rather than attaching owner authentication to an existing service.

### Owner control from CMD, existing SSH, or a bot adapter

Use `run_jarvis.cmd control status` for the recorded task and Stop states
or `run_jarvis.cmd control --help` for the coding preview and local bot
interface. Pass the same `--root` as the desktop before `control` if you
chose an isolated data folder. See [Owner control](docs/MCORE_OWNER_CONTROL.md)
for usage and limits. Nothing enables remote access by itself.

### Browser HUD

For a fresh checkout, install Python 3.12+ and Node.js 22, open CMD in
the project folder, and run the explicit setup once:

```bat
setup_jarvis.cmd
```

Setup checks prerequisites, creates `.venv`, installs the hash-pinned Python
dependencies and builds the HUD with `npm ci`. It stops on the first failure.
It does not start the server, configure credentials, install native desktop/audio
dependencies or download models. An incomplete existing `.venv` is reported
instead of deleted. Re-running setup after an update refreshes dependencies and
the HUD; review the update before doing so.

The launcher prefers `.venv\Scripts\python.exe` when present. Without a local
environment it retains the existing `py -3`/`python` fallback. Ordinary startup
never installs anything. From any current directory you can also call the launcher
by its full, quoted path.

```bat
run_jarvis.cmd doctor
run_jarvis.cmd serve
```

Keep CMD open while using JARVIS; press Ctrl+C there to stop the server. A passing
setup is not live voice, model or Windows application acceptance: use the doctor
and the Windows acceptance runbook for those checks.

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

Use an environment with the pinned `test` dependencies, including `tzdata==2026.6`:
backend scheduler tests require timezone data on Windows. Set `PYTHONPATH=src` so
CLI subprocesses use the same checkout without an editable install. Desktop backend
lifecycle tests serve test-owned HTML; this does not replace the separate built-HUD
browser checks. Real file-symlink refusal cases run when creation is supported and
report an explicit skip for Windows privilege 1314 or unsupported filesystem errors;
metadata-driven refusal-before-IO regressions still run without that privilege.

```bat
set PYTHONPATH=src
python -m ruff check src tests scripts
python -m pytest -q

cd apps\hud
npm run typecheck
npm run build
npm run test
```

Prior recorded baseline: 344 backend tests (117 unit, 71 integration, 156 security), zero failures or skips; plus 25 HUD tests. Check latest branch CI for the new regression coverage.

## Documentation

| Document | Contents |
|---|---|
| `docs/MASTER_BLUEPRINT.md` | The specification this implements |
| `docs/DEV_REPORT.md` | Hardware, starter baseline, what was built, errors fixed, remaining tasks |
| `docs/THREAT_MODEL.md` | Controls, non-guarantees, OWASP ASI coverage, known gaps |
| `docs/ACCEPTANCE_MATRIX.md` | Requirement-by-requirement state, including CTRL-01 and DEV-SELF-01 |
| `docs/TEST_EVIDENCE.md` | Commands, exit codes, live-run observations, what was not tested |
| `docs/DEVELOPMENT_PROGRESS.md` | Phase status, what was built, verification summary, honest gaps |
| `docs/KNOWN_ISSUES.md` | Open defects and deferred items, most severe first |
| `docs/SECURITY_REPORT.md` | Controls for both engines and the deliberate non-guarantees |
| `docs/MINIMAX_NEXT_TASK.md` | The next agent's instructions |
| `docs/ADR/` | Recorded architecture decisions |
| `docs/legacy/PHASE0A_STARTER_TEST.md` | The original starter test, preserved for traceability |

## Known limitations

- **No live AI provider.** No credential, entitlement or spending cap has been authorised,
  so every non-mock provider adapter reports `not_authorised` and a self-development run
  reports *blocked*. A mock pass does not establish the live integration.
- **No owner-observed live desktop workflow.** The control engine is proven against the
  simulator and against the real UI Automation and Playwright code paths; the live desktop
  acceptance run is outstanding, as is one authorised real browser submission.
- `WIN-01` is partial: an owner-observed live desktop workflow is still outstanding, and it
  is additionally blocked by a missing `mfc140u.dll` runtime on the owner's machine.
- Approval is per-action, with one narrow exception: an owner-approved, time-limited control
  session grants **R1 only**, inside its declared application, origin and operation-category
  scope. R2 consequences are never satisfiable by a session grant.
- Generated-code execution is **fail-closed**: with no isolation backend selected nothing is
  launched. A Linux backend proves its isolation with a probe; the Windows AppContainer backend
  is implemented but has not been verified on a Windows runner, so Windows stays blocked.
- Backup, restore and retention exist (`jarvis backup`, `verify-backup`, `restore`,
  `prune-backups`).
- Python dependencies are hash-pinned in `requirements.lock` and `requirements-dev.lock`, and
  `docs/SBOM.cdx.json` is the generated CycloneDX SBOM for that set.
- `.github/workflows/ci.yml` still uses Node-20-era actions; they are not pinned to
  immutable SHAs.
- No Playwright end-to-end test for the HUD.
- No `LICENSE` file; the repository is unlicensed until the owner chooses one.

See `docs/KNOWN_ISSUES.md` for the full list.
- No Playwright end-to-end test for the HUD.
