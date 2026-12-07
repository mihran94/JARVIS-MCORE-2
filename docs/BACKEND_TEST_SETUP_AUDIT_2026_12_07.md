# Isolated backend test setup audit — 7 December 2026

## Scope and baseline

The immutable starting snapshot was local branch `feature/owner-mediated-dot-handoff`,
commit `71d3b0afe36a5b5f5e5c572ae1a66d52dc84e8e5`. No newer local branch commit was
present when the audit started. Validation used a separate worktree, preserving the
running application and all unrelated dirty files. No install, system setting change,
live provider request, app restart, push, merge or PR creation was performed.

Python: existing project virtual environment, CPython 3.12.4 x64; pytest 9.2.0,
pytest-asyncio 1.4.1.post1, tzdata 2026.6. `PYTHONPATH` points to this worktree's `src`
so CLI subprocesses import the audited checkout rather than another installation.

Before edits, the focused Dot suite passed all 94 tests (64.99 seconds). The full
committed backend snapshot produced **2435 passed, 6 failed, 35 skipped** in 349.52
seconds. Two failures occurred while creating file symlinks, with Windows error 1314.
Four native-shell backend tests failed with `desktop_hud_missing`: a clean checkout
has no untracked frontend build. These four are additional test-setup defects, not
explained by timezone data or symlink privileges.

The system interpreter had no tzdata: 12 scheduler failures and one integration
briefing failure reproduced the explicit unknown-timezone refusal. A fourteenth test
failed because its premise ('host can already resolve a timezone') was not modelled
and depended on the host's actual optional dependency. No package was installed to
investigate or fix this.

## Changes

* Add the already-pinned timezone package to the test extra, and verify its pin agrees
  with the scheduler declaration and CI provisioning. Model timezone availability in
  the specific CI-helper test rather than assuming it exists on every developer PC.
* Keep both real file-symlink refusal assertions. Attempt creation and skip only for
  Windows privilege 1314 or ENOSYS/EOPNOTSUPP. Unrelated permission, IO, collision and
  missing-path errors still fail. Tests cover each classification. Additional
  controlled-metadata tests verify document and credential refusal before any IO even
  on a host that cannot create real file symlinks. Those are not live filesystem proof.
* Give native-shell backend tests their own temporary HTML fixture. They still use
  the real loopback server, bootstrap session, CSRF check, ownership and teardown;
  the response must match the exact fixture. The missing-build refusal remains tested.
  This is backend lifecycle coverage, not compiled-HUD/browser acceptance.
* The source audit removed one identical duplicate `/api/voice/capabilities`
  registration found by full lint (F811). PR #7 already had exactly one original
  handler, so conflict resolution retains its server file unchanged and excludes
  the Dot-only duplicate cleanup. The unique-route regression is retained. No
  voice transport or provider behavior changes.

## Reproduction

Use the existing environment with the pinned test dependencies; do not install as part
of this audit. In PowerShell, with `$testPython` set to that environment's python.exe:

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
& $testPython -m pytest -q tests/unit/test_dot_destination.py tests/unit/test_dot_fallback_status.py tests/integration/test_dot_handoff.py tests/integration/test_dot_api.py tests/security/test_dot_collaboration.py
& $testPython -m pytest -q -rs
& $testPython -m ruff check src tests scripts
& $testPython scripts/secret_scan.py
```

Set `JARVIS_PYTEST_REPORT` to an external output path to retain exact failure/skip reasons.
Final validation is run after committing the changes so the reports name an immutable
SHA, and stored outside the worktree to keep that tested commit clean. Skips are not
passes. Real file-symlink coverage still requires a host with creation permission;
existing platform/isolation and optional-feature skips remain explicit.

## Integration boundary

At read-only inspection, main was `ea8bc1ba175bdfefe7bcef96b06ca3dba13cfcac`.
PR #7 was open, head `dev/blueprint-completion-2026-12-06` at
`0f5f20dfa3144046bdba27436fd375337d0183f7`; it is not the audited Dot branch. The
small audit fix commit can be reviewed and cherry-picked onto the intended integration
head. These results do not validate PR #7 or a future combined head: rerun required CI
there. Do not merge the Dot parent or the dirty HUD/voice/Computer Use tree as part of
this test-setup fix. The integration owner handles that separate gate.

## PR #7 integration

The owner authorised integration into the existing PR #7. The fix was replayed on
its verified head `0f5f20dfa3144046bdba27436fd375337d0183f7` in a separate clean
worktree. The server conflict was resolved by retaining that head's original server
file: no Dot endpoints or unfinished HUD/voice/Computer Use code is introduced.
The resulting server file is byte-identical to the existing PR head, and the new
regression requires exactly one capability GET registration. This document's earlier
Dot-suite numbers are historical source-audit evidence; the combined PR head needs
its own full suite and CI. The running PC app and unrelated local edits are preserved.
