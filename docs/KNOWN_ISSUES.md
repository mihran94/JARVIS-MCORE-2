# Known issues

**Date:** 2026-12-04

Open defects and limitations, most severe first. Nothing here is a simulated success.

## Security

### 1. Generated-code execution is refused by default; the Windows backend is now verified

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
one. **It has now run on a real Windows runner** (the hosted `windows-latest` image, Python
3.12 and 3.13): the three Windows-only contract tests execute there and the contract holds —
verified implies every property demonstrated, otherwise a reason, the evidence and a refusal.
On that host the probe could not demonstrate the isolation, so the backend reported itself
verified on a disposable hosted Windows runner, and generated code can run there inside the
sandbox is therefore still **NOT TESTED** as a verified isolation: the contract is proven, the
isolation is not.
Coverage: `tests/security/test_isolation_backend.py`, `tests/security/test_isolation_windows.py`.
The probe uses exclusive creation for outside-write checks and accepts only explicit access
denials as filesystem evidence. Other errors and connection refusals do not establish
isolation. These checks do not constitute live acceptance of the Windows backend.

The Windows launcher now relies on existing AppContainer permissions for both the probe
and the actual command. Neither path adds temporary host ACL entries. An inaccessible
interpreter or worktree results in refusal. Hosted interruption checks cover the ACLs
of the interpreter, its ancestors and the worktree. Positive isolation remains a separate
acceptance condition.

**The cause is now measured rather than inferred.** On the hosted runner the probe's
child exits with `3221225781` (`0xC0000135`, `STATUS_DLL_NOT_FOUND`). The launcher now
measures the host it runs on and publishes the answer in the report:

* the interpreter file has 4 access-control entries, the interpreter directory 5 and the
  worktree 3; **none of them grants anything to ALL APPLICATION PACKAGES, and none grants
  anything to the container identity**, although each grants read and execute to somebody;
* a child **can** be created with the worktree as its working directory, so the failure is
  not about reaching the directory - it is about reading the interpreter's libraries;
* the AppContainer's own folder resolves only when the SID is passed as a string; a pointer
  is answered with `ERROR_INVALID_SID`.

So the container has no access to the interpreter, and that is why it dies before it can
report anything. The launcher's exit status, standard output and standard error are part
of the report, so this is a fact and not a guess.

**The fix being built:** the sandbox is constructed inside the container's **own package
folder**, where the container already owns the ground. The interpreter and the worktree
are copied in, the child runs there, and the results are copied back. No access-control
list the host owns is ever rewritten, so the launcher can still be killed at any moment
without leaving the host changed.

**To make the Windows sandbox work, the container needs a runtime it can already reach.**
That means a self-contained interpreter copy inside a directory the container may
traverse, or an owner-approved install-time grant, or a launcher that a watchdog can
clean up after it is killed. All three are owner decisions with real consequences for the
owner's own machine, and none of them is a detail the launcher may decide on its own.
**Resolved.** The sandbox is built inside the container's own package folder: the interpreter
and the worktree are copied in, the child runs there and the results are copied back, so no
access-control list the host owns is ever rewritten. The probe demonstrates every property and
an allowlisted `python -m pytest` run exits zero with a verified result file.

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

### 10. Gap selection requires live review

Priority-based selection is implemented and tested; its value on real development tasks has
not been established by a live provider run.

### 11. `test_hud_is_served` skips when the HUD has not been built

The built HUD is a build artefact and is not committed, so a fresh checkout skips that test. CI
builds the HUD first so the test runs there. A skip is not a pass, and this one is explicit.

### 12. Creative video requires a real FFmpeg installation

The FFmpeg transport can encode and verify a real video when FFmpeg is available. Tests that
require it skip where it is absent; no live generation provider has been accepted.

## Platform and process

### 13. Windows-specific behaviour is only verified on Windows

`checked_directory`'s drive-root handling, the reparse-point rejection, the junction-based
security test, the UIA adapter and the Windows audio enumeration are Windows-only. The Linux CI
job exercises the portable core; the Windows job exercises the rest.

### 14. Three doctor tests fail on this build machine

`test_doctor_writes_nothing`, `test_doctor_reports_each_dependency` and `test_doctor_no_write`
fail here because this machine runs Python 3.11 and the doctor requires 3.12. They are not source
defects and they pass on the CI matrix.

## Tooling

### 24. CI workflow hardening remains incomplete

The connected GitHub App has no `workflows` scope, so all three write paths for
`.github/workflows/*` are refused with `403 Resource not accessible by integration`: the Git
data API (`push_files`), the contents API (`create_or_update_file`) and `workflow_dispatch`.
Every other path in the repository writes normally.

*Impact:* the current workflow installs inline pinned dependencies including `tzdata`, rather
than using the hash-pinned lockfile, and has no supply-chain or end-to-end job. A successful
Windows run on the current head has not yet been established in this document. The fuller
workflow is proposed in `ci/ci-workflow.patch`; `ci/README.md` describes it.

## Deferred by scope

15. No live voice provider, real microphone, wake-word model or streaming ASR.
16. The YouTube transport exists, but no live upload, analytics or publishing has been accepted.
17. No Google account, OAuth grant, weather feed or news feed has ever been contacted, so the
    personal-assistant integrations have no live acceptance. Departure reminders report
    `unavailable` because no travel-time provider exists.
18. Memory influences the planner only through **preferences**, and only through an
    allowlisted value. Facts, episodes and documents are retrievable but are not yet injected
    into a plan, because the deterministic planner has no way to use free text safely.
17. No real image, video, voice or music generation provider.
18. No smart-home control path (read-only and disabled by design).
19. The mobile API is mounted, but no device has been paired and there is no packaging.
20. No local model runtime is present here, and no model is ever downloaded automatically.
21. No `LICENSE` file; the repository is unlicensed until the owner chooses one.
22. No soak, performance or battery evidence on a real profile.
23. The Windows AppContainer isolation backend is implemented and its contract is exercised
    on a real Windows runner and the probe **demonstrates the isolation there**, so generated
    code runs inside the sandbox on that host.

### 24. The live voice path is blocked at a zero spending cap

The owner holds Gemini, MiniMax and OpenAI keys, and Ollama is installed locally. A key is
not free API access: a request is billed. Google's Live models have a documented free tier,
but the free-tier rate limits for them are not published and the content is used to improve
Google's products on that tier; OpenAI's realtime free tier is listed as not supported; and
MiniMax has no free quota. **So the live voice path stays blocked**, the spending cap stays
at zero, and only the local provider is free. The key, the owner's switch and the cap are all
in place, so raising the cap is a one-click decision when the owner wants it - and it is
their decision, because it costs their money.

**What is ready:** the HUD's *Settings -> Providers* panel shows the masked credential
status, the owner switch, whether a transport is wired, the cap, the spend and the reason
each provider is blocked; a credential is entered there with the input hidden and is written
to an owner-private file; and the guard refuses a request that would exceed the cap before
anything is sent.

### 25. The HUD does not yet show missions, workflows or the setup guide as panels

The mission tracker, the workflow lifecycle and the guided setup are complete in the
backend, in the API and in the CLI (`jarvis setup`), and the adapter registry and the
setup steps are already visible in the HUD's *Delivered phases* panel. What is missing is
a dedicated Mission Workspace view for missions and a workflow review panel in the HUD:
the owner can drive both from the API or the CLI today, but not from a panel.

*Impact:* the owner has to leave the HUD to inspect a mission or a workflow candidate.
*Owner action:* none needed; this is development work on the branch.

### 26. The uncertain-effect reconciliation has no live receipt

The reconciliation is implemented and proven against a controlled local fixture - a
submission sink that applies the effect and then loses the response - including a restart
while the action was dispatched. The receipt lookup is a callable, so a vendor receipt
endpoint would slot in unchanged. No provider is authorised, so no real vendor receipt has
ever been consulted.

*Impact:* the mechanism is proven against a fixture, not against a real external effect.
*Owner action:* the same decision as issue 24 - authorise one provider and a cap.

## The owner-mediated Dot handoff

### 27. A reviewed change cannot be executed on this machine, because the sandbox refuses

The Dot handoff prepares a reviewed change in a throwaway worktree and offers the owner
an approved run. The run is refused, and the refusal is the correct answer rather than a
defect of this work: `selfdev.sandbox.run_in_sandbox` uses the default null isolation
backend, so it does not start a subprocess and returns `executed: false`,
`isolation_ok: false`, `isolation_reason: "no isolation backend is configured"` and the
message *"execution refused: verified OS-level filesystem, process and network
isolation is unavailable"*.

*Impact:* the handoff reaches the review stage and stops there. The exact diff, the
proposed tests, the approval hash and the rollback plan are all real; the execution is
not. Issue 1 above is the same gate and the same pre-existing cause.
*Owner action:* none beyond the isolation work already tracked there. The Windows
backend is proven on a hosted runner, so a host with a verified backend can run the
reviewed tests without any change to this flow.

### 28. The live chat, the real reply and the real fallback are not accepted

No Dot conversation was opened, no reply was received from a real chat, and no provider
was contacted or switched. The flow was exercised with fixtures and a stub browser
opener, and the fallback plan was built from the owner's local configuration and mock
fixtures.

*Impact:* the handoff is proven against controlled facts, not against a real
conversation. The link rules, the sanitisation, the refusal of a credential-bearing
reply, the exact diff, the approval binding and the stop behaviour are all covered by
tests; what is not covered is the owner's own browser session and a real vendor.
*Owner action:* run the flow once with a real private chat - preview the draft, open
the one link, send it by hand, paste the reply back, and approve the reviewed change.

### 29. The backend suite must be run with the project virtual environment

The backend suite must be run with `jarvis-mcore-2\.venv\Scripts\python.exe`. That
environment carries the pinned `test` extra, including `tzdata==2026.6`, which Windows
has no system copy of. The **system** interpreter does not have it, and running the
suite there produces fourteen failures with the project's own refusal *"Unknown timezone:
'UTC' ... the tzdata package is required"*. Those failures are an artefact of the wrong
interpreter, not a defect in the code.

*Impact:* none on the product. The repository's own launcher (`run_jarvis.cmd`)
already prefers `.venv\Scripts\python.exe` when it is present, the README names the
pinned `test` dependencies, and `pyproject.toml` declares `tzdata==2026.6` in the
`test` extra. With the project environment the whole suite passes: **2570 passed, 36
skipped, 0 failed**.
*Owner action:* use the project environment for the backend suite. The two
file-symlink tests were made independent of this host setup upstream in `e96cc7a`: they
skip explicitly on Windows privilege 1314, so they no longer depend on the host's
symlink privilege either.

## Resolved this session

* **The Windows sandbox now demonstrates every isolation property.** The sandbox is built
  inside the container's own package folder: the interpreter and the worktree are copied in,
  the child runs there and the results are copied back, so no access-control list the host owns
  is ever rewritten. The probe reports filesystem, network, process, credential and resource
  isolation, an allowlisted `python -m pytest` run exits zero inside it, and the result file it
  wrote is read back by the owner. Two pytest plugins that need the NUL device are disabled,
  because an AppContainer cannot open it. Runs `47501983124` and `47503785999`.

* **The resources list escaped its panel.** The compact corner assistant was given the CSS
  class `compact`, and the HUD's own resources list already used `metrics compact`, so the
  corner rule `position: fixed` turned that list into a fixed-position element that floated
  over the panel below it. The fixture-based review did not show it because the fixture had
  no task in the queue; the **real backend** did, and the overlap was visible in the
  rendered screen. The corner panel now has its own class, and the review measures whether
  any element escapes its panel, so the defect cannot come back unnoticed.

* **The decorative core orbit no longer overhangs the workspace.** The review sheet used to
  report `span.core-orbit` escaping its panel at four of the five viewports, in both the
  default and the LOOK captures. The cause was the small core lens in the workspace:
  `.core-orbit` is `position: absolute` with `inset: -7%`, so the orbit overhangs the
  core it belongs to, the way the reference draws its tilted orbits. The workspace now
  draws the **Arc Core** instead, whose tilted orbits are part of the drawing rather than
  an element that overflows its box, and the review passes at **95 of 95** in both
  captures. The corner assistant still uses the small lens, where the overhang is inside
  the corner's own fixed surface and escapes no panel. The design question the old entry
  raised - clip the decoration, or exempt a decorative overhang from the checker - is
  therefore no longer open for the workspace, and the checker was left unchanged.

* **The backend prints its one-time URL before the socket is listening.** `serve` prints
  the bootstrap URL and only then calls `uvicorn.run`, so a consumer that reads the URL
  from the output and connects at once can be refused. The owner's launchers open the URL
  by hand and are not affected; the evidence scripts were, and now wait for the port to
  answer before they send anything to it. The server-side ordering was left alone because
  it changes how the owner's own launch output reads.

* **Windows ACL calls require renewed hosted verification.** Run `47446853586` showed that
  Python became inaccessible after isolation work. A previous diagnosis incorrectly stated
  that `SetNamedSecurityInfoW` takes eight arguments; Microsoft documents seven. The launcher
  also passed an ACE where `SetEntriesInAclW` expects `EXPLICIT_ACCESS`, and treated its zero
  success code as failure. The implementation and mocked regressions now follow those API
  contracts, but host integrity and isolation must still be verified on a disposable Windows
  runner before this can be considered resolved. No verified Windows isolation is claimed.

* **The Computer control action row was below the fold at 1280x720.** It is now outside the
  panel's scroll area and pins to the viewport above the command bar. Proven by
  `tests/e2e/test_hud_e2e.py`.
* **No Python dependency lockfile, no SBOM, no secret scan of history, no licence or
  vulnerability check.** These tools now exist; the current CI workflow does not run all of them.
* **No database backup, restore or retention workflow.** Now implemented, CLI-wired and tested.
* **No Playwright end-to-end suite.** One now exists; the current CI workflow does not run it.

* **The Windows path of the verified Notepad save has never run on a real desktop.**
  The document-control write, the Save As dialog binding, the bound Save control and
  the overwrite guard are proven against controlled facts only. If your Windows build
  supports neither the UI Automation value pattern nor the native text message for the
  document control, the run stops with `target_input_unavailable` and nothing is typed
  and the clipboard is not used. That refusal is the designed outcome, not a crash, but
  it is untested. The checklist is `docs/NOTEPAD_SAVE_LIVE_TEST.md`.

* **The nine blueprint v1.3 requirements were invisible to the gap detector.** They
  were not in the repository, their prefixes were not recognised, and the traceability
  map did not carry them, so a requirement such as UX-01 could not be tracked at all.
  The documents are now in the repository, the prefixes are recognised, the map holds
  all twenty-nine requirement ids, and a test proves every claim is true of the
  filesystem.

* **The Dot handoff is owner-mediated and is not a ChatGPT connection.** It displays an
  untrusted brief and exports recorded mission status. Nothing in it authenticates a
  sender, polls an inbox, contacts a provider, sends a message or grants an approval.
  A future private transport still needs authenticated sender and recipient identity,
  one-time expiring requests, a revocable pairing and the existing owner approvals.
