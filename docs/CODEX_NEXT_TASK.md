# Next task | Phase 2 and beyond

**Repository:** `mihran94/JARVIS-MCORE-2` (public).
**Development branch:** `dev/master-development`. Never merge to `main` without owner approval.
**Existing `mihran94/JARVIS-AI`:** out of scope. Do not read it for reuse, modify it, or copy
its secrets or runtime data.

The Phase 0 and Phase 1 **core deliverables** are implemented and tested. A small number of
Phase 0 hardening items are still open and are listed under "Phase 0 residual" below; read
them before treating Phase 0 as fully closed. Read `MASTER_BLUEPRINT`, `ACCEPTANCE_MATRIX`,
`THREAT_MODEL`, `DEV_REPORT` and `TEST_EVIDENCE` before continuing. Do not recreate working
code. No installer, EXE, APK, automatic software installation, paid API calls, or
keyboard/mouse simulation.

## Delivered in Phase 0/1 — do not redo

- `src/jarvis` modular monolith with typed records, versioned SQLite migrations, durable
  queue, policy engine, single-use hash-bound approvals, audit hash chain, cancellation and
  emergency stop.
- Loopback FastAPI API with session cookie, CSRF header, Origin and Host allow-lists, and a
  WebSocket event stream.
- React 19 + TypeScript + Vite HUD in `apps/hud`, served from the built `dist/`.
- Real system statistics and a safe workspace file tool with byte-verified read-back.
- 263 backend tests and 25 HUD tests, all passing; CI covers Windows, Linux and the HUD.

## Next: Phase 2, live voice

1. **Owner authorisation first.** One live provider, one credential entered locally into the
   vault, and an explicit spending cap. No provider account, entitlement or budget is
   assumed. Do not enrol several providers at once.
2. Implement the provider adapter behind the existing contract in
   `src/jarvis/providers/base.py`: capabilities, health, streaming, structured actions,
   deadlines, cancellation, usage estimates and typed errors. The mock must remain
   available at zero cost.
3. Audio streaming, VAD, wake word, mute that actually stops capture, barge-in, device-change
   detection, session reconnect, and a bridge from a spoken request to a proposed task. A
   spoken request may propose a task; it must never bypass policy.
4. Verify Tamil, Tanglish, English and French with **real owner speech**, not only synthetic
   samples. Report per-language intent accuracy and failures honestly.
5. Measure and report first-audio latency, interruption latency and failure rate. The
   blueprint's targets are proposed thresholds, not measurements.
6. Extend `tests/security` for the new surface. Every ASI control that the voice path could
   weaken needs a regression test before the phase is accepted.

## Phase 0 residual — still open

- **No `LICENSE` file.** The repository is unlicensed until the owner chooses one. Record
  the choice in `docs/DEV_REPORT.md`.
- **CI actions are not pinned to immutable SHAs.** `actions/checkout@v4`,
  `actions/setup-node@v4`, `actions/setup-python@v5` and `actions/upload-artifact@v4` target
  Node 20 and are force-run on Node 24. Pin to reviewed SHAs or move to newer majors.
- **No Python dependency lockfile.** Versions are pinned in `pyproject.toml` extras. The
  HUD has a real one (`apps/hud/package-lock.json`).
- Backup, restore and retention workflow.
- Narrowly scoped R1 session permission (currently approval is per-action only).
- Per-profile concurrency limits (profile currently affects reporting only).
- A Playwright end-to-end test for the HUD.
- Summarise the `system.stats` output in the task-detail panel.

Note on CI coverage: the `secret scan` job greps the **checked-out tree**, not the Git
history. A credential that existed in an earlier commit and was later removed would not be
caught by that job.

## Standing rules

- Stop at each phase gate for owner review. No merge to `main` without approval.
- A skip is not a pass. Do not mark a mock or a planned integration as live.
- Report exact commands, exit codes, commit SHA, failures and unresolved blockers.
- Record a scope change with its reason and acceptance test.
