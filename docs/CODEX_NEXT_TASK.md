# Next task | Codex and any other implementation agent

**Date:** 2026-12-04
**Baseline:** Master Blueprint v1.2, Complete Execution Roadmap v1.3.
**Repository:** `mihran94/JARVIS-MCORE-2` (public).
**Branch:** `dev/master-development`. `main` is the published baseline and is **not** merged into
without separate owner approval.

Read `MASTER_BLUEPRINT.md`, `COMPLETE_EXECUTION_ROADMAP_v1_3.md`, `DEVELOPMENT_PROGRESS.md`,
`KNOWN_ISSUES.md`, `SECURITY_REPORT.md`, `ACCEPTANCE_MATRIX.md` and `TEST_EVIDENCE.md` before
continuing. Do not recreate the project, do not re-extract the starter archive, and do not modify
`mihran94/JARVIS-AI`.

## 0. Apply the CI workflow (owner action, one command)

The connected GitHub App has no `workflows` scope, so the new workflow could not be pushed. It is
complete and verified to apply:

```cmd
git apply ci/ci-workflow.patch
git add .github/workflows/ci.yml
git commit -m "ci: pin actions to immutable SHAs and add supply-chain and end-to-end gates"
git push origin dev/master-development
```

Until that lands, the repository keeps running the previous workflow, which is green but does not
run the history secret scan, the SBOM check, the licence/vulnerability audit or the browser
end-to-end job.

## 1. What is already done

Phases 0, 1, 2, 4, 5 and 6 engines exist and are tested, together with the P0 foundation work:
hash-pinned lockfiles, a deterministic SBOM, a tree-and-history secret scan, a licence and
vulnerability audit, a verified Linux isolation backend for generated code, database
backup/restore/retention, crash recovery, a real-browser end-to-end suite, and the fixed Computer
control action row.

## 2. Close the live acceptance gaps (owner participation required)

1. **Live provider.** Authorise exactly one provider and a spending cap. Enter the credential
   locally; it must never appear in chat, source, a URL or a log. Then run one real request and
   record the request id, model, usage and cost.
2. **Owner-observed desktop workflow.** Blocked by the owner's authorisation **and** by
   `mfc140u.dll`; see `docs/CTRL01_MFC140U_DIAGNOSIS.md`.
3. **One authorised browser workflow.** Fixture first, then one real site with an explicit
   approval, one submission and a verified result. No MFA, CAPTCHA or payment.
4. **Windows PC update.** Follow `docs/PC_UPDATE_PREPARATION.md`. Do not apply it until the owner
   authorises it.

## 3. Then, in dependency order

- **Wire memory into the planner.** The memory store exists and is poisoning-protected, but no
  conversation reads it yet.
- **Review an agent executor adapter.** A gateway request carries no typed arguments, so agent
  side effects are recorded and refused rather than executed.
- **Phase 3 completion.** Semantic UIA workflows for supported applications, a restricted CMD
  tool, verified downloads, a Firefox/Edge engine selection and a compatibility matrix filled in
  with real evidence.
- **A Windows isolation backend.** Until one exists and passes the same probe, generated-code
  execution stays blocked on Windows.
- **A second AI reviewer** for generated patches, once an authorised provider exists.
- **A scoring rule for gap selection** that prefers value over alphabetical order.

## 4. Standing rules

- Every input action and every generated change passes the same policy gateway, broker and audit
  trail as everything else.
- Never treat a mock or a planned integration as working.
- Never modify the running runtime, the approval mechanism, the execution policy, the sandbox,
  the emergency stop, credentials, permissions or the deployment controls.
- Never commit to the runtime branch, merge, push, activate or deploy without the owner.
- Never bypass UAC, MFA, CAPTCHAs or site controls.
- Do not scan unrelated private content; observation requires an approved session.
- Record exact commands, exit codes, evidence paths and remaining blockers.

## 5. Current verified state

| Check | Result |
|---|---|
| `python -m ruff check src tests scripts` | exit 0 |
| `python -m pytest -q` | 1263 passed, 3 failed (local Python 3.11 vs the required 3.12), 0 skipped |
| `npm run typecheck` | exit 0 |
| `npm run test` | 25 passed |
| `npm run build` | exit 0 |
| `JARVIS_E2E=1 python -m pytest -q tests/e2e` | 6 passed |
| `python scripts/secret_scan.py --root .` | clean, tree and history |
| `python scripts/generate_sbom.py --check` | current |
| `python scripts/dependency_audit.py` | no denied licence, no known vulnerability |
