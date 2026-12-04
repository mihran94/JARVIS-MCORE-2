# Known issues

**Date:** 2026-12-04

Open defects and limitations, most severe first. Nothing here is a simulated success.

## Security

### 1. Generated-code execution is blocked pending a reviewed OS isolation backend

A linked Git worktree is not a security sandbox. The executor now fails closed:
it does not launch a subprocess and returns `isolation_ok=False` when no verified
filesystem, process and network isolation backend is configured. This applies to
mock and real provider output. Normal developer and hosted CI tests are unaffected.

*Impact:* self-development may prepare a patch in its separate worktree, but it
cannot produce an accepted test result on this executor. Do not activate that patch.
*Next:* implement and independently verify a least-privilege isolation backend, including
filesystem scope, network denial, credential isolation and process-tree resource limits.
Until then execution must remain blocked. Regression coverage was added in
`tests/security/test_selfdev_isolation.py`; consult the latest branch CI for its result.

### 2. Live providers are unauthenticated and therefore unreachable

MiniMax, OpenAI, Gemini, Codex and Ollama adapters exist and report capability status, but
no credential, entitlement or spending cap has been authorised, so every one reports
`not_authorised`. The self-development engine therefore cannot yet perform the
"submit to one authorised real AI provider" step of section 8B.

*Next:* the owner authorises one provider and a cap; the credential is entered locally
into the vault and never into chat, source, logs or a URL.

### 3. The CTRL-01 Windows adapter cannot send input on this machine

`import pywinauto` fails here, so the adapter's mouse and keyboard input stack is
unavailable. The failure is not import-order dependent: it reproduces identically in a bare
Python process, inside the test suite, and in the running server.

The cause is a missing native dependency, not a broken package. `win32ui.pyd`, which
`pywinauto` imports for its UIA wrapper, links against **`mfc140u.dll`** — the Unicode MFC
runtime — and that file is not installed on this machine. The Visual C++ 2015-2022
redistributable's MFC component is therefore absent, and the DLL load fails with
`ImportError: DLL load failed while importing win32ui`.

*Impact:* the CTRL-01 Windows adapter cannot send keyboard or mouse input here, so the
owner-observed live desktop acceptance for CTRL-01 is blocked by this in addition to the
owner's authorisation. Window enumeration through pywin32 still works, and `pyautogui` is
installed, but no alternative input backend is wired in — adding one would be new scope and
would need its own review.
*Mitigation:* the adapter probes each dependency separately and reports itself `UNAVAILABLE`
with the reason, so the HUD never shows a capability that is not there. The default adapter
is still the deterministic simulator, and no input can reach the real desktop by accident.
*Next:* install the Visual C++ Redistributable with the MFC component, or approve
installing it. **No package was installed for this.** Nothing on the machine was changed.

### 4. The audit chain detects tampering, it does not prevent it

The SHA-256 chain over the audit log reveals edits, deletions and reordering. A process
with the owner's filesystem privileges can rewrite the database and recompute the chain.
This is stated in the blueprint as an explicit non-guarantee.

### 5. Path checks are not a race-proof sandbox

`exists()` then `mkdir()`, and `abspath()` then `lstat()`, are not atomic against a
hostile local process. Exclusive file creation and the reparse-point check reduce the
window but do not close it.

### 6. Registry application ids can collide on a shared uninstaller

Windows registers most applications with a `DisplayIcon` pointing at a shared uninstaller
such as `uninst.exe`, so an id derived from that executable would collapse many different
programs onto one id. The inventory therefore keys each program on its display name and
uses the executable only as a secondary alias. Generic stems (`uninst`, `setup`, `installer`,
`update`, …) are excluded from that alias map so they never shadow a real program. Two
programs that share a display name would still collapse; that was not observed here.

## Correctness

### 7. The mock self-development provider generates a stub, not a real feature

With `provider_id='mock'` the engine produces a placeholder module that records which
requirement it was generated for. It demonstrates the full pipeline — prompt, response,
sanitisation and worktree preparation — but it does not implement a capability. Generated-test execution is blocked until verified isolation exists.
The requirement it currently selects is a roadmap bookkeeping task (F0-01), not a
product capability.

### 8. The gap selector prefers the lowest alphabetical requirement id

`select_bounded_task` sorts by status then requirement id, so the choice is repeatable
but not necessarily the most valuable. A scoring rule is needed once several gaps are
actionable.

### 9. `test_hud_is_served` skips when the HUD has not been built

The built HUD is a build artefact and is not committed, so a fresh checkout skips that
test. The CI job builds the HUD first so the test runs there. A skip is not a pass, and
this one is explicit and reported.

## Platform and process

### 10. The HUD panel browser renders at 1280×720 CSS pixels

The layout was verified at that viewport. A 1920×1080 viewport was not available in the
verification browser, so it is not claimed.

### 11. Windows-specific behaviour is only verified on Windows

`checked_directory`'s drive-root handling, the reparse-point rejection, the junction-based
security test and the UIA adapter are Windows-only. The Linux CI job exercises the
portable core.

### 12. OCR is unavailable on this machine

`pytesseract` is not installed, so the screen adapter captures images and reports that
the text was not read, rather than pretending it read the screen.

### 13. No application is reported as `supported`

`supported` is reserved for an application whose adapter was exercised against it on this
machine, and the exercise set is empty, so the live inventory reports `not_tested` for every
entry. This is deliberate: the blueprint requires that an untested application is never
reported as working. It does mean the matrix will read `not_tested` until a real
owner-observed run fills the exercise set.

### 14. The Computer control action row starts below the fold at 1280×720

The Computer control panel begins 456 px down the page at a 1280×720 viewport, so 264 px of
it is visible above the fold and 156 px lies below it. Its action row (`Start scoped
session / Stop session / List targets / Emergency stop`) therefore sits at document y
730 → 762 on first paint and is not visible without scrolling. The row is **not**
viewport-pinned: it lives inside `section.panel.block`, which is `overflow-y: auto`, so its
`position: sticky; bottom: 0` rule resolves against the panel's own scrollport and never
engages.

Consequences, all measured in `docs/TEST_EVIDENCE.md`:

- The row is fully visible from page scrollY ≈ 42 and clear of the sticky command bar
  from scrollY ≈ 92 onward.
- Between scrollY 10 and 92 it passes behind the command bar, which is the normal
  behaviour of a sticky footer over scrolling content.
- The command bar itself is pinned to the viewport bottom at every scroll position.

The panel's own internal scroll area is a second axis of scrolling: the panel's content is
569 px in a 418 px scrollport. A layout that keeps the action row visible without
scrolling — for example by taking the row out of the scrolling panel — has not been done
and is not claimed.

## Deferred by scope

15. No live voice provider, wake word, VAD or barge-in.
16. No owner memory, MCP registry or scheduler.
17. No Playwright end-to-end suite for the HUD.
18. No Python dependency lockfile; no SBOM.
19. CI actions are not pinned to immutable SHAs and still target Node 20.
20. No `LICENSE` file.
21. No backup, restore or retention workflow.
