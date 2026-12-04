# Next task | Phase 2, and the live acceptance still owed

**Repository:** `mihran94/JARVIS-MCORE-2` (public).
**Development branch:** `dev/master-development`. Never merge to `main` without owner approval.
**Existing `mihran94/JARVIS-AI`:** out of scope. Do not read it for reuse, modify it, or copy
its secrets or runtime data.

The Phase 0 and Phase 1 core, the **CTRL-01** computer control engine and the
**DEV-SELF-01** self-development engine are implemented and tested. Read
`MASTER_BLUEPRINT.md`, `COMPLETE_EXECUTION_ROADMAP_v1_3.md`, `DEVELOPMENT_PROGRESS.md`,
`KNOWN_ISSUES.md`, `SECURITY_REPORT.md` and `TEST_EVIDENCE.md` first. Do not recreate
working code. No installer, EXE, APK, automatic software installation, paid API calls
without approval, or keyboard/mouse input outside an approved control session.

## 1. Close the live acceptance gaps

These live acceptance items need owner participation. Offline engineering may proceed in parallel; the verified isolation backend is also required before executing generated code.

- **A live provider.** Authorise exactly one provider and a spending cap. The credential is
  entered locally into the credential store; it must never appear in chat, in source, in a
  URL or in a log. Then run one real `SelfDevPipeline.run(provider_id='<provider>')` and
  record the request id, model, usage and cost. Until then the adapters keep reporting
  `not_authorised`, and a mock pass does not establish the live integration.
- **An owner-observed desktop workflow.** Open a safe test application and type, select,
  copy, paste and save into the approved workspace using the real Windows adapter. Record
  the resulting file and its checksum.
- **One authorised browser workflow.** The Playwright fixture first, then one real site
  with an explicit approval, one submission and a verified result. No MFA, CAPTCHA or
  payment.

## 2. Then, in dependency order

- **Phase 2, live voice.** Gemini Live candidate first, behind the existing provider
  contract. Mute must actually stop capture. Barge-in, device loss and reconnect tested.
  Four languages with real owner speech, accuracy reported per language.
- **Phase 3 completion.** Semantic UIA workflows for supported applications and the
  per-application compatibility matrix filled in with real evidence rather than guesses.
- **Phase 4.** Reviewable memory with deletion, a trusted MCP registry, a durable
  scheduler, and scoped Google read access.
- **Phase 5 completion.** The creative studio and a real DEV-SELF-01 round trip.

## 3. Phase 0 and Phase 1 residual

- **No `LICENSE` file.** The repository is unlicensed until the owner chooses one.
- **CI actions are not pinned to immutable SHAs** and still target Node 20.
- **No Python dependency lockfile or SBOM.**
- **No Playwright end-to-end suite** for the HUD.
- **OS isolation backend pending.** Generated-code execution now refuses to run on the host. Implement and independently test a genuine filesystem/process/network isolation backend before enabling it.
- **No backup, restore or retention workflow.**
- **A stricter gap-selection rule**: score candidates by value, not alphabetically.
- **A second AI reviewer** for generated patches, when an authorised provider exists.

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

## 5. Previously recorded baseline (before fail-closed sandbox regressions)

| Check | Result |
|---|---|
| `python -m ruff check src tests scripts` | exit 0 |
| `python -m pytest -q` | 344 passed, 0 failed, 0 skipped |
| `npm run typecheck` | exit 0 |
| `npm run test` | 25 passed |
| `npm run build` | exit 0 |
| `python scripts/doctor.py` | exit 0, writes nothing |
