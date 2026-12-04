# Known issues

**Date:** 2026-12-04

Open defects and limitations, most severe first. Nothing here is a simulated success.

## Security

### 1. Generated-code execution is refused by default; the Windows backend is unverified

The executor still fails closed: with no isolation backend configured it does not launch a
subprocess and returns `isolation_ok=False`. That default has not changed.

A verified backend now exists for Linux. `src/jarvis/selfdev/isolation.py` runs the command
inside new user, mount, PID and network namespaces and `pivot_root`s into a minimal tmpfs, and
it **proves** the isolation with a probe before it will run anything: the probe must fail to
reach a real loopback listener, fail to write outside the worktree, fail to see the host
repository, run as PID 1, show applied resource limits and show a scrubbed environment.

*Impact:* self-development may prepare a patch in its separate worktree. On Linux, an owner who
explicitly selects the backend gets a verified, isolated test run. On Windows, execution stays
blocked: a job object bounds processes and resources but does **not** isolate the filesystem or
the network, so the Windows backend never reports itself verified.
*Update:* a Windows backend now exists (`src/jarvis/selfdev/isolation_windows.py` and its
trusted launcher): an AppContainer with **no network capability**, a Job Object with
kill-on-close, memory, active-process and CPU limits, a scrubbed environment and an
allowlisted argv with no shell. Its probe must demonstrate the same properties as the Linux
one. **It has never run on Windows from this environment**, so its kernel-facing behaviour is
**NOT TESTED**; the three Windows-only contract tests are written to assert the contract
(verified implies every property demonstrated; otherwise a reason and a refusal).
Until a Windows runner demonstrates the probe, generated-code execution stays blocked there.
Coverage: `tests/security/test_isolation_backend.py`, `tests/security/test_isolation_windows.py`.

### 2. Live providers are unauthenticated and therefore unreachable

MiniMax, OpenAI, Gemini, Codex, Groq and Ollama adapters exist and report capability status, but
no credential, entitlement or spending cap has been authorised, so every remote one reports
`not_authorised`. The voice, creative, YouTube and self-development stacks therefore cannot
perform a real provider round trip.

*Next:* the owner authorises one provider and a cap; the credential is entered locally and never
into chat, source, logs or a URL.

### 3. The CTRL-01 Windows adapter cannot send input on this machine

`import pywinauto` fails here, so the adapter's mouse and keyboard input stack is unavailable.
The cause is a missing native dependency, not a broken package: `win32ui.pyd` links against
**`mfc140u.dll`** — the Unicode MFC runtime — and that file is not installed. The full diagnosis,
the evidence and the owner-side options are in `docs/CTRL01_MFC140U_DIAGNOSIS.md`.

*Impact:* the owner-observed live desktop acceptance for CTRL-01 is blocked by this in addition
to the owner's authorisation.
*Mitigation:* the adapter probes each dependency separately and reports itself `UNAVAILABLE` with
the reason. The default adapter is still the deterministic simulator, so no input can reach the
real desktop by accident. **No package was installed and nothing on the machine was changed.**

### 4. An agent's gateway approval does not satisfy the broker approval

Agent requests are now connected to the typed tool broker (`src/jarvis/agents/action_runner.py`),
so an agent proposal becomes a normal typed action and passes the same policy gateway, approval
service, broker and audit log.

What is deliberate: the gateway's approval authorises the agent's *intent*, not the effect. The
broker's action hash covers fields that do not exist until the action is created, so a
consequential agent action lands as `proposed` and waits for the owner's exact approval in the
normal task list. The runner reports `executed: false` with the task and action ids rather than
claiming an effect that did not happen.

*Impact:* an agent can propose a fully typed action, and the owner approves it once, in one place.
An agent can never cause an effect without the owner's exact approval.
*Next:* nothing is required for safety. A future convenience could let the owner approve the
gateway intent and the broker action in a single UI gesture, which would still bind to the exact
broker action hash.

### 5. The audit chain detects tampering, it does not prevent it

The SHA-256 chain over the audit log reveals edits, deletions and reordering. A process with the
owner's filesystem privileges can rewrite the database and recompute the chain.

### 6. Path checks are not a race-proof sandbox

`exists()` then `mkdir()`, and `abspath()` then `lstat()`, are not atomic against a hostile local
process. Exclusive file creation and the reparse-point check reduce the window but do not close
it. This applies to the backup and restore paths too.

### 7. Registry application ids can collide on a shared uninstaller

The inventory keys each program on its display name and uses the executable only as a secondary
alias, with generic stems excluded. Two programs that share a display name would still collapse.

## Correctness

### 8. No application is reported as `supported`

`supported` is reserved for an application whose adapter was exercised against it on this
machine, and the exercise set is empty, so the live inventory reports `not_tested` for every
entry. This is deliberate.

### 9. OCR is unavailable on this machine

`pytesseract` is not installed, so the screen adapter captures images and reports that the text
was not read, rather than pretending it read the screen.

### 10. The gap selector prefers the lowest alphabetical requirement id

`select_bounded_task` sorts by status then requirement id, so the choice is repeatable but not
necessarily the most valuable. A scoring rule is still needed.

### 11. `test_hud_is_served` skips when the HUD has not been built

The built HUD is a build artefact and is not committed, so a fresh checkout skips that test. CI
builds the HUD first so the test runs there. A skip is not a pass, and this one is explicit.

### 12. The creative video adapter produces a fixture container, not an encoded stream

FFmpeg argv building, detection and refusal are tested, but no test produces a real encoded
video, and the fixture artifact is never described as a codec stream.

## Platform and process

### 13. Windows-specific behaviour is only verified on Windows

`checked_directory`'s drive-root handling, the reparse-point rejection, the junction-based
security test, the UIA adapter and the Windows audio enumeration are Windows-only. The Linux CI
job exercises the portable core; the Windows job exercises the rest.

### 14. Three doctor tests fail on this build machine

`test_doctor_writes_nothing`, `test_doctor_reports_each_dependency` and `test_doctor_no_write`
fail here because this machine runs Python 3.11 and the doctor requires 3.12. They are not source
defects and they pass on the CI matrix.

## Deferred by scope

15. No live voice provider, real microphone, wake-word model or streaming ASR.
16. No real YouTube upload transport, no analytics, no publishing.
17. No Google account, OAuth grant, weather feed or news feed has ever been contacted, so the
    personal-assistant integrations have no live acceptance. Departure reminders report
    `unavailable` because no travel-time provider exists.
18. Memory influences the planner only through **preferences**, and only through an
    allowlisted value. Facts, episodes and documents are retrievable but are not yet injected
    into a plan, because the deterministic planner has no way to use free text safely.
17. No real image, video, voice or music generation provider.
18. No smart-home control path (read-only and disabled by design).
19. No mobile transport is exposed by the API, and no packaging.
20. No local model runtime is present here, and no model is ever downloaded automatically.
21. No `LICENSE` file; the repository is unlicensed until the owner chooses one.
22. No soak, performance or battery evidence on a real profile.
23. The Windows AppContainer isolation backend is implemented but **not verified on a Windows
    runner**, so generated-code execution stays blocked there.

## Resolved this session

* **The Computer control action row was below the fold at 1280x720.** It is now outside the
  panel's scroll area and pins to the viewport above the command bar. Proven by
  `tests/e2e/test_hud_e2e.py`.
* **No Python dependency lockfile, no SBOM, no secret scan of history, no licence or
  vulnerability check.** All four now exist and run in CI.
* **No database backup, restore or retention workflow.** Now implemented, CLI-wired and tested.
* **CI actions were not pinned to immutable SHAs.** They are now pinned, with version comments.
* **No Playwright end-to-end suite.** One now exists and runs in its own CI job.
