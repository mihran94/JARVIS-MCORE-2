# Windows setup and testing

## What the desktop control needs

* Windows 10 or 11, a normal (non-elevated) desktop session.
* Python 3.12 or 3.13 with the pinned dependency set installed.
* pywin32, for the window API, and pywinauto, for UI Automation.
* The Unicode MFC runtime, for the UI Automation stack. Without it the import fails
  and the control engine reports the input runtime as unavailable. The exact,
  reversible install, with the official Microsoft permalink, the signature check, the
  verification and the uninstall, is in docs/CTRL01_MFC140U_DIAGNOSIS.md.

Nothing here installs anything by itself. The launcher installs no EXE, no APK and no
service, and it changes no startup entry.

## The read-only probe

From the checkout root:

    "%JARVIS_PY%" scripts\windows_dependency_probe.py --out "%CD%\..\windows-dependencies.md"

It reports what is present and what is missing. It installs nothing.

## Running the control engine

    "%JARVIS_PY%" -m jarvis --root "%LOCALAPPDATA%\JarvisMCore2" --provider mock serve

Then, in the HUD, start a control session that names the applications and the
categories that may be used. The desktop input lease is exclusive: only one
controller may drive the desktop at a time.

## The Notepad live test

    notepad_save_live_test.cmd --root D:\jarvis-notepad-live-test

It asks for the owner approval at every step, it uses its own data root, and it
refuses with a reason instead of typing when the input runtime is unavailable. The
full checklist is docs/NOTEPAD_SAVE_LIVE_TEST.md.

## How to tell a simulated run from a real one

* A simulated run uses the simulator adapter, writes a one pixel image and records
  the exercise as simulated.
* A live run uses the windows adapter, captures a real window and records a live
  exercise.
* The compatibility register says which is which, per application. A skip is never a
  pass, and the owner PC acceptance is the only evidence that counts for the owner
  PC.
