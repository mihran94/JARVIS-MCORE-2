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
extension links against **`mfc140u.dll`** — the *Unicode* Microsoft Foundation Classes DLL of the
**v14** runtime, which Microsoft redistributes inside the ordinary `vc_redist.*.exe` package
(there is no separate MFC installer for v14). The DLL is not present on the machine, so the
loader fails:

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

Paste this into a CMD window. It only reads, and it prints every fact the decision needs in
one go:

```cmd
python -c "import struct; print('python bits:', struct.calcsize('P') * 8)"
python -c "import win32ui; print('win32ui ok')"
python -c "import pywinauto; print('pywinauto ok')"
where mfc140u.dll
reg query "HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" /v Version
```

Expected today: the two imports raise `ImportError`, `where` finds nothing, and the runtime
key may still be present - the v14 package can be installed without the MFC DLL being on the
machine.

**The bitness line decides the package.** `win32ui.pyd` is loaded by the Python that imports
it, so a 64-bit Python needs the **x64** redistributable. Install the x86 package as well only
when a 32-bit component is involved.

## Owner options (none performed here)

### Option 1 — install the official Visual C++ v14 redistributable (recommended)

`mfc140u.dll` is the Unicode MFC DLL of the **v14** runtime, and Microsoft redistributes the MFC
DLLs inside the ordinary `vc_redist.*.exe` package — there is no separate "MFC component"
installer for v14. One package is therefore enough.

Official sources:

* Microsoft, *Latest supported Visual C++ Redistributable downloads*:
  <https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist>
* Microsoft, *Download Visual C++ Redistributable for Visual Studio 2015* — states that the
  packages install the run-time components of the C Runtime, Standard C++, **MFC**, C++ AMP and
  OpenMP: <https://www.microsoft.com/en-us/download/details.aspx?id=48145>
* Microsoft, *Redistribute the MFC Library* (confirms `mfc140u.dll` belongs to the v14 runtime):
  <https://learn.microsoft.com/en-us/cpp/windows/redistributing-the-mfc-library>

Microsoft's own permalinks to the latest supported build:

| Architecture | Official permalink |
|---|---|
| x64 | <https://aka.ms/vc14/vc_redist.x64.exe> |
| x86 | <https://aka.ms/vc14/vc_redist.x86.exe> |
| ARM64 | <https://aka.ms/vc14/vc_redist.arm64.exe> |

For a 64-bit Python the **x64** package is the one that matters. Install the x86 package as well
only if a 32-bit component is involved.

**Exact, reversible steps — nothing here has been performed:**

1. Download `vc_redist.x64.exe` from the Microsoft permalink above. Do not use a third-party
   DLL site.
2. Check the signature before running it. In File Explorer: right-click → Properties → Digital
   Signatures → the signer must be **Microsoft Corporation**. From CMD:

   ```cmd
   powershell -NoProfile -Command "Get-AuthenticodeSignature .\vc_redist.x64.exe | Format-List Status,SignerCertificate"
   ```

   `Status` must be `Valid`.
3. Run the installer (it needs administrator rights). Microsoft documents the silent
   command as `vc_redist.x64.exe /install /passive /norestart` in *Redistribute Visual C++
   Files* (<https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files>);
   an interactive install shows the licence.
4. Verify, read-only:

   ```cmd
   where mfc140u.dll
   python -c "import win32ui; print('win32ui ok')"
   python -c "import pywinauto; print('pywinauto ok')"
   ```

5. **How to undo it.** The package is a normal installed program: Settings → Apps →
   *Microsoft Visual C++ 2015–2022 Redistributable (x64)* → Uninstall. Removing it restores
   the previous state; no JARVIS file is involved, and JARVIS itself needs no change.

### Option 2 — approve an alternative input backend

`pyautogui` is already installed on the machine. Wiring it in is **new scope**: it would need its
own review, its own target/focus verification tests and its own emergency-release behaviour.

### Option 3 — defer

The engine, the policy gates, the deterministic simulator and the browser adapter all work; only
the live desktop acceptance stays outstanding. Nothing else in the project is blocked by this.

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
