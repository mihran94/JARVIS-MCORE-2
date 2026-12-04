# Next task for the implementation agent

**Date:** 2026-12-04
**Baseline:** Master Blueprint v1.2, Complete Execution Roadmap v1.3.
**Working tree:** `%USERPROFILE%\Documents\MiniMax\JARVIS M-CORE 2.0\jarvis-mcore-2`
**Repository:** `mihran94/JARVIS-MCORE-2` (public).
**Branch:** `dev/master-development`. `main` is the published baseline and is **not**
merged into without separate owner approval.

Read `MASTER_BLUEPRINT.md`, `COMPLETE_EXECUTION_ROADMAP_v1_3.md`, `DEVELOPMENT_PROGRESS.md`,
`KNOWN_ISSUES.md`, `SECURITY_REPORT.md`, `ACCEPTANCE_MATRIX.md` and `TEST_EVIDENCE.md`
before continuing. Do not recreate the project, do not re-extract the starter archive, and
do not modify `mihran94/JARVIS-AI`.

## 1. Close the two verification gaps first

Both engines are implemented and unit-tested, but neither has been accepted against a live
dependency. That is the honest next step, and it needs the owner, not more code.

1. **Live provider.** The owner authorises exactly one provider and a spending cap. The
   credential is entered locally into the credential store; it must never appear in chat,
   in source, in a URL or in a log. Then run
   `SelfDevPipeline.run(provider_id='<provider>')` once and record the real request id,
   model, usage and cost. Until then the adapters keep reporting `not_authorised`, and a
   mock pass does not establish the live integration.
2. **Owner-observed desktop workflow.** Open a safe test application, type, select, copy,
   paste and save into the approved workspace, using the real Windows adapter. Record the
   screenshots or the recorded session, the focused control and the resulting file.
3. **One authorised browser workflow.** Use the Playwright adapter against a fixture page
   first, then one real site with an explicit approval, one submission, and a verified
   result. No MFA, CAPTCHA, payment or protected surface.

## 2. Then, in dependency order

4. **Phase 2, live voice.** Gemini Live candidate first, behind the existing provider
   contract. Mute must actually stop capture. Barge-in, device loss and reconnect must be
   tested. Four languages with real owner speech, accuracy reported per language.
5. **Phase 3 completion.** Semantic UIA workflows for supported applications, and the
   per-application compatibility matrix filled in with real evidence rather than guesses.
6. **Phase 4.** Reviewable memory with deletion, a trusted MCP registry, a durable
   scheduler, and scoped Google read access.
7. **Phase 5 completion.** The creative studio, and a real DEV-SELF-01 round trip against
   an authorised provider.

## 3. Engineering debt to close

- Pin the CI actions to reviewed immutable SHAs, or move to newer majors. The current
  references target Node 20 and are force-run on Node 24.
- Generate a Python dependency lockfile and an SBOM.
- Add a `LICENSE`. The repository is unlicensed until the owner chooses one.
- Add a Playwright end-to-end suite for the HUD.
- Enforce OS-level network isolation in the self-development sandbox, or refuse to execute
  when the platform cannot guarantee it.
- Add backup, restore and retention.
- Add a stricter gap-selection rule: score candidates by value, not alphabetically.

## 4. Standing rules

- Every input action and every generated change passes the same policy gateway, broker and
  audit trail as everything else.
- Never treat a mock or a planned integration as working.
- Never modify the running runtime, the approval mechanism, the execution policy, the
  sandbox, the emergency stop, credentials, permissions or the deployment controls.
- Never commit to the runtime branch, merge, push, activate or deploy without the owner.
- Never bypass UAC, MFA, CAPTCHAs or site controls.
- Do not scan unrelated private content; observation requires an approved session.
- Record exact commands, exit codes, evidence paths and remaining blockers.

## 5. Current verified state

| Check | Result |
|---|---|
| `python -m ruff check src tests scripts` | exit 0 |
| `python -m pytest -q` | 337 passed, 0 failed, 0 skipped |
| `npm run typecheck` | exit 0 |
| `npm run test` | 25 passed |
| `npm run build` | exit 0 |
| `python scripts/doctor.py` | exit 0, writes nothing |
