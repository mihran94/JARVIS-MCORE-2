# Windows live test - the verified Notepad save

**Date:** 2026-12-06
**Branch:** the revision under review (merged main `b3c69cf` plus this change)
**Scope:** what only the owner can check, because it needs the owner's own Windows
session, the owner's own Notepad, and the owner's own eyes on the screen.

This is the checkpoint for the claim that JARVIS can type a UTF-8 string into a
*verified* Notepad window, save it to a *fresh* file in the approved test workspace,
and *independently* compare the saved bytes with what was typed.

## What this proves, and what it does not

**Proves (once the owner runs it):** the system Notepad received the exact string,
the file was created at the requested path, the saved bytes match the expected UTF-8
content, the save was never an overwrite, and the emergency stop still blocks work.

**Does not prove, and must never be claimed from it:** that the text was entered one
key at a time (it is written into the window's own document control, not typed), that
Windows would behave the same way on a different build, or anything at all about
another application.

The automated suite in `tests/integration/test_control_notepad_save.py`,
`tests/security/test_windows_clipboard.py`,
`tests/security/test_windows_notepad_dialog.py` and
`tests/security/test_windows_notepad_save.py` runs against controlled facts.
It proves the guards, the refusals and the byte comparison. It never touches a real
Notepad, a real clipboard or a real window. **A simulated run is not a live run.**

---

## Step 0 - prerequisites, read only

Do this first, in a normal (non-elevated) Windows CMD, from a checkout of the exact
revision. Nothing here installs anything.

    set "JARVIS_PY=C:\path\to\existing\python.exe"
    set "PYTHONPATH=%CD%\src"
    git rev-parse HEAD
    "%JARVIS_PY%" scripts\windows_dependency_probe.py --out "%CD%\..\notepad-live-test-evidence.md"

The probe answers the one question that decides everything else: **is the Unicode MFC
runtime the desktop control needs present, and does this interpreter match it?**

* If the runtime is missing, the flow stops with `input_runtime_unavailable`
  and **nothing is typed and nothing is installed**. The exact, reversible fix, with the
  official Microsoft permalink, the signature check, the install, the verification and
  the uninstall, is in `docs/CTRL01_MFC140U_DIAGNOSIS.md`. Applying it is
  the owner's decision and the owner's action.
* If the probe fails for any other reason, stop and report it. Do not install anything
  as part of this test.

**Send back:** the revision SHA and the probe report.

---

## Step 1 - the one-command run

From the checkout root:

    notepad_save_live_test.cmd

or, with a data root of your own choosing:

    set "JARVIS_PY=C:\path\to\existing\python.exe"
    notepad_save_live_test.cmd --root D:\jarvis-notepad-live-test

The launcher installs nothing, downloads nothing and changes no PC setting. It uses
its own data root, so the real JARVIS installation is not touched, and the saved file
lands in `<data root>\workspace\notepad-live\`.

The run asks for the owner's approval twice, by typing `approve`. **There is
no flag that skips the approval.** It is the point of the test, so it cannot be handed
to a script or a default.

1. **open the system Notepad** - the tool launches the system `notepad.exe` and
   observes exactly one new window that belongs to the launched process;
2. **type the string and save it** - the tool writes the UTF-8 test string into that
   verified window's own document control and saves it to a fresh file.

The string is deliberately not ASCII:

    JARVIS M-CORE 2.0 — தமிழ் ✓ 🚀

Read the printed result. A run that ends in `NOT RUN` with a reason is a valid
and useful outcome; it is the reason that is the result.

**Send back:** the whole console output, or at least the five sections and the Summary.

---

## Step 2 - what to watch on screen

Run the command and watch the actual desktop while it runs.

| # | What to observe | Expected |
|---|---|---|
| 1 | The Notepad window that opens | Exactly one new window, owned by the process JARVIS launched. No second editor, no reuse of an open one. |
| 2 | The text in the document | The full string appears, including the em dash, the Tamil text, the tick and the emoji. It is **written into the document control**, not typed, so no keyboard layout and no IME are involved. |
| 3 | The clipboard | **Untouched.** The Notepad flow never reads or writes it. Copy something to the clipboard before the run and check that it is still there afterwards. |
| 4 | The window that receives the text | The same window that was observed. If another window takes the focus, the run must stop and say `target_not_foreground`. |
| 5 | The Save As dialog | It opens from **Save As**, never from a plain save, so a document that already had a name is never written back over its own file. |
| 6 | The file name field | It holds the **absolute** path that was printed in the preflight. The field is then **read back** and compared with that exact path; if Windows changed it, the run stops and nothing is saved. |
| 7 | The Save button | The save is committed by the dialog's own **Save** button, not by an Enter keystroke. If the button cannot be bound to that dialog, the run stops. |
| 8 | The overwrite prompt | It must **not** appear. The destination never existed, so there is nothing to confirm. If a confirmation appears, the run stops with `uncertain_effect` and confirms nothing. |
| 9 | The file on disk | One new file in `<data root>\workspace\notepad-live\`, and **no** file anywhere else. |
| 10 | The printed comparison | `content match` is `True`. `exact bytes` may be `False` when Windows wrote a UTF-8 byte-order mark or CRLF line endings; both are reported. |

Check the file yourself, in a second window, with the owner's own tools:

    dir "<data root>\workspace\notepad-live"
    powershell -NoProfile -Command "Get-FileHash -Algorithm SHA256 '<file>'"

The SHA-256 must equal the `saved sha256` line in the output. The byte count
must equal the `saved bytes` line.

---

## Step 3 - the refusals worth seeing once

These are covered by the automated suite, but three of them are worth seeing on a real
desktop, because they are the ones that protect the owner's machine.

| # | What to do | Expected |
|---|---|---|
| 1 | Press the **Emergency Stop** in the HUD, or send `Ctrl+C` to the CMD, while a run is in flight | The run stops. No further keystroke is sent. |
| 2 | Run the command again with the same file name still present | The run refuses with `destination_exists`. The existing file keeps its original content. **No overwrite.** |
| 3 | Move the mouse or click another window while the save is in flight | The run aborts with `owner_intervened` or `target_not_foreground`. The keystroke is not sent to the other window. |
| 4 | Close the Notepad window before the save | The run refuses. Nothing is saved, and nothing is retried. |
| 5 | Type something into the Notepad window before the save starts | The run refuses with `notepad_document_not_empty`. This flow never replaces content the owner can see. |

**Send back:** which of these you actually ran, and the exact status line for each.

---

## What was NOT tested

State this honestly in the report that comes back:

* **Nothing in this checklist has been run.** Every Windows path in this change -
  the document control write, the UI Automation binding of the file name field, the
  binding of the Save button, and the overwrite-confirmation guard - is **untested on
  a real desktop** until the owner runs Step 1.
* The automated coverage is **simulated**. It proves the guards, the refusals, the
  never-overwrite rule, the never-replay rule, the focus re-checks, the exact filename
  readback and the byte comparison. It does not prove that Windows Notepad behaves as
  the code expects.
* Whether the document control can be written at all is **untested**. The adapter
  tries the UI Automation value pattern first and the native text message second, and
  it verifies every write by reading the control back. If neither works on your
  Windows build, the run stops with `target_input_unavailable` and **nothing
  is typed and the clipboard is not used**. That refusal is the expected outcome of
  an unsupported build, not a crash.
* The clipboard round trip is tested against a **fake** clipboard, not the Windows one.
  The rule it proves is that the clipboard is either preserved completely or not
  touched at all. The Notepad flow does not use the clipboard at all.
* The Save As dialog is bound by window class, by process, by UI thread and by owner.
  A future Windows build that changes that dialog would make the save refuse rather
  than type into the wrong window - which is the intended failure direction, but it is
  still untested.
* **No** camera, HUD or camera-preview file was touched by this change.
* No push, no pull request, no merge, no installer, no paid provider call and no
  change to the owner's PC was made.
