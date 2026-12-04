# CTRL-01 — the `mfc140u.dll` blocker: diagnosis and owner options

**Date:** 2026-12-04
**Status:** diagnosed and documented. **Nothing was installed and nothing on the owner's PC was
changed.**

## Symptom

`import pywinauto` fails on the owner's Windows PC, so the CTRL-01 Windows adapter cannot send
keyboard or mouse input. The failure reproduces identically in a bare Python process, inside the
test suite and in the running server, so it is not import-order dependent.

## Root cause

`pywinauto`'s UI Automation wrapper imports `win32ui`, which ships as `win32ui.pyd`. That
extension links against **`mfc140u.dll`** — the *Unicode* Microsoft Foundation Classes runtime
that ships with the MFC component of the Visual C++ 2015–2022 redistributable. The DLL is not
present on the machine, so the loader fails:

```text
ImportError: DLL load failed while importing win32ui
```

This is a missing native dependency, not a broken Python package, and not a JARVIS defect.

## What still works, and what does not

| Capability | State | Why |
|---|---|---|
| Window enumeration | works | uses `pywin32` directly, which does not need MFC |
| UI Automation *reading* through pywinauto | blocked | needs `win32ui` |
| Mouse and keyboard **input** through the Windows adapter | blocked | needs `win32ui` |
| `pyautogui` | installed | not wired in; adding it would be new scope needing its own review |
| The deterministic simulator adapter | works | used by CI and by the default runtime |
| The Playwright browser adapter | works | independent of MFC |

Because the input stack is unavailable, the adapter probes each dependency separately and
reports itself `UNAVAILABLE` **with the reason**, so the HUD never shows a capability that is not
there. The default adapter remains the deterministic simulator, so no input can reach the real
desktop by accident.

## How to confirm it on the owner's PC (read-only, changes nothing)

Run these in a CMD window. They only read.

```cmd
python -c "import win32ui"
python -c "import pywinauto"
where mfc140u.dll
reg query "HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" /v Version
```

Expected: the first two raise `ImportError`, `where` finds nothing, and the runtime key either
is absent or reports a version whose MFC component was not installed.

## Owner options (none performed here)

1. **Install the Visual C++ Redistributable with the MFC component.** This is the supported fix.
   It is an installation on the owner's PC, so it needs the owner's explicit approval, and the
   owner must obtain the installer from Microsoft directly.
2. **Approve wiring an alternative input backend** (for example `pyautogui`, which is already
   installed). This is new scope: it would need its own review, its own target/focus verification
   tests and its own emergency-release behaviour.
3. **Defer.** The engine, the policy gates, the simulator and the browser adapter all work; only
   the live desktop acceptance stays outstanding.

## What is still required after the DLL is present

Even with `mfc140u.dll` available, the live desktop acceptance is a separate owner-observed step:

1. Start JARVIS in mock mode and open the HUD.
2. Open a safe test application.
3. Start a scoped control session naming that application and the `pointer`, `keyboard` and
   `text` categories.
4. Type, select, copy, paste and save a file into the approved workspace.
5. Record the resulting file, its SHA-256 and the audit events.
6. Prove manual takeover: move the mouse during an action and confirm the action aborts.
7. Prove emergency stop: press the emergency control and confirm the session ends and every held
   key and button is released.

Until that run happens, no application may be reported as `supported` in the compatibility
matrix.
