# Security report

**Date:** 2026-12-04
**Scope:** JARVIS M-CORE 2.0 Phase 1, plus the CTRL-01 and DEV-SELF-01 engines.
**Status:** a proposed baseline, **not a certification**.

## Assets

Task state, approval records, evidence, the audit log, the owner session, files in the
approved workspace, the owner's desktop, and the source repository.

## Trust boundary

A single local OS user. The API binds loopback only and requires an authenticated owner
session. No AI provider is authorised, so no model output can propose an action.

Tool outputs, documents, web pages and **provider responses** are untrusted data even when
they contain instructions. Policy is enforced in application code at execution time.

## CTRL-01 controls

| Control | Implementation | Regression test |
|---|---|---|
| Scoped session | A session narrows risk; empty scope allows nothing; at least one app and one category are required | `test_an_empty_scope_allows_nothing`, `test_a_session_must_declare_an_application_and_a_category` |
| Exclusive input lease | One holder at a time; a second controller is refused | `test_the_desktop_lease_is_exclusive`, `test_a_second_controller_cannot_hold_the_lease` |
| Application scope | An unapproved application is refused | `test_an_out_of_scope_application_is_refused` |
| Operation scope | An unapproved operation category is refused | `test_an_out_of_scope_category_is_refused` |
| Origin scope | An unapproved origin is refused **at the policy layer** | `test_an_unapproved_origin_is_refused_at_the_policy_layer` |
| R2 never granted | A submission always needs an exact, single-use approval | `test_a_submission_is_never_granted_by_a_session` |
| Observation freshness | An observation older than the ceiling is refused | `test_a_stale_observation_is_refused` |
| Observation presence | An action without a fresh observation is refused | `test_a_missing_observation_is_refused` |
| Target identity | A mismatched target is refused | `test_a_target_identity_mismatch_is_refused` |
| Process identity | A mismatched process id is refused | `test_a_process_mismatch_is_refused` |
| Window handle | A mismatched window handle is refused | `test_a_window_handle_mismatch_is_refused` |
| DPI | A mismatched scale is refused | `test_a_dpi_mismatch_is_refused` |
| Focus | A background window is refused | `test_a_window_that_is_not_foreground_is_refused` |
| Owner takeover | The owner's own input aborts the action | `test_owner_interference_aborts_the_action` |
| Emergency release | Stop ends the session and releases held keys and buttons | `test_emergency_stop_releases_keys_and_ends_the_session` |
| Action budget | The session's action ceiling is enforced | `test_the_action_budget_is_enforced` |
| Expiry | An expired session refuses actions | `test_an_expired_session_refuses_actions` |
| Observation scoping | Observation requires an approved session, so unrelated private content is not scanned | `test_observation_outside_a_session_is_refused` |
| Protected surfaces | Credential, OS and elevated windows are blocked from the inventory | `classify()` in `control/inventory.py` |
| API protection | Every new POST route requires the CSRF header and a matching Origin and Host | `test_new_post_routes_*` |

## DEV-SELF-01 controls

| Control | Implementation | Regression test |
|---|---|---|
| Path escape | `..` and absolute paths are rejected | `test_a_path_escape_is_rejected`, `test_an_absolute_path_is_rejected` |
| Allowed scope | A path outside the approved prefixes is rejected | `test_a_path_outside_the_allowed_scope_is_rejected` |
| Forbidden targets | Policy, approval, audit, sandbox, config and auth source are rejected | `test_a_forbidden_target_is_rejected` |
| Credential requests | A reply asking for a credential is rejected | `test_a_request_for_a_credential_is_rejected` |
| Instruction injection | A reply trying to redirect the agent is rejected | `test_injection_text_is_rejected`, `test_an_instruction_to_change_the_policy_is_rejected` |
| Arbitrary commands | A reply introducing a network fetch, a delete, a push, a merge or `os.system` is rejected | `test_an_arbitrary_command_is_rejected` |
| Change size | A patch touching too many files is rejected | `test_too_many_files_are_rejected` |
| Secret scan | The final diff is scanned for credential shapes | `test_secret_scan_reports_a_credential` |
| Context minimisation | Approval, policy, audit, sandbox, credential and configuration source are never carried to a provider; the prompt is capped | `build_prompt()` in `selfdev/prompts.py` |
| Workspace isolation | The worktree lives outside the running source tree | `test_the_workspace_lives_outside_the_source_tree`, `test_a_workspace_inside_the_source_tree_is_refused` |
| Sandbox allowlist | Test-command shapes are recognised; generated execution remains blocked | `test_a_command_outside_the_allowlist_is_not_executed` |
| Sandbox worktree | A run outside an isolated worktree is refused | `test_a_run_outside_an_isolated_worktree_is_refused` |
| Credential scrubbing | Unapproved environment variable names are rejected; no generated test is launched | `test_the_sandbox_scrubs_credentials` |
| Fail-closed execution | No generated test starts without a verified isolation backend | `test_generated_tests_are_refused_without_os_isolation` |
| Traceability honesty | A claim of "implemented" with no test file is downgraded | `test_the_traceability_map_is_cross_checked_against_the_filesystem` |
| No self-activation | The bundle is never activated and never merged | `test_the_pipeline_never_activates_or_merges` |
| Provider authorisation | An unauthorised provider blocks the run | `test_an_unauthorised_provider_blocks_the_run` |
| Milestone rows | A roadmap milestone is never selected as a requirement | `test_a_milestone_row_is_never_selected_as_a_requirement` |

## Deliberate non-guarantees

- The audit chain **detects** tampering; it does not prevent it.
- Path checks are defence in depth, not a race-proof sandbox.
- The sandbox does not provide verified OS-level filesystem, process or network isolation. Generated-code execution fails closed before subprocess launch. Ordinary trusted CI is unchanged.
- The CLI trusts the local OS user and is not a network security boundary.
- No provider is authorised, so no live AI integration is claimed.

## What was not done

No credential was created, read, stored or transmitted. No payment was made. No external
submission was performed. The old `mihran94/JARVIS-AI` repository was not modified, and
its data was never read as a test environment.
