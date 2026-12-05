# Windows acceptance steps for the owner

**Date:** 2026-12-05
**Scope:** what only the owner can check, because it needs the owner's own Windows
session, screen, audio hardware and applications.

Nothing here is installed by the launch command, and every step is reversible. The
launch stays `run_jarvis.cmd`; there is no EXE, no installer, no service and no
automatic startup change.

## Before anything else

1. Open a normal (non-elevated) Command Prompt.
2. Start JARVIS: `run_jarvis.cmd serve`
3. Open the one-time URL it prints. The HUD opens in your browser.

Do not run these steps against your old JARVIS data or repository.

---

## 1. Display scaling (currently NOT RUN in every report)

The review sheets were rendered at 1280x720, 1366x768, 1920x1080, 2560x1440 and
390 CSS px. Those are **browser viewports**, not Windows display scaling, and the
sheets say so. This step is the missing evidence.

For each of 100 %, 125 %, 150 % and 200 %:

1. Settings -> System -> Display -> Scale. Set the scale.
2. Sign out and back in if Windows asks for it. Some scales only apply after that.
3. Reload the HUD.
4. Look at the Mission Workspace and the compact corner (the "Compact corner"
   button in the header switches between them).
5. Write down anything that is wrong: clipped labels, hidden buttons, overlapping
   panels, text that has to be scrolled sideways, controls that do not fit.

To capture the evidence, from the project directory:

    python scripts/hud_ui_review.py --out docs/evidence/ui-review --server-url http://127.0.0.1:8765 --bootstrap-url "<the one-time URL>"

Send the `ui-review.md` file and the screenshots. Repeat the review at each scale.

**Pass means:** no unintended horizontal scroll, no clipped label, no hidden action
button, no overlapping panel, the emergency stop visible, and the compact corner
inside the work area.

---

## 2. Microphone (blocked until a voice provider is authorised)

The HUD states that **no audio is captured**, because no microphone is configured
and no provider is authorised. That is deliberate: nothing is recorded today.

Once a provider is authorised (see the live-provider step), check:

1. The device list shows your microphone, and you can select one.
2. Mute stops capture: no audio reaches the provider while muted.
3. Unplugging the device is reported, not silently ignored, and capture stops.
4. The HUD state word changes only from real capture, never from an animation.
5. Barge-in stops the spoken reply within the measured budget, and "Stop speaking"
   is separate from "Cancel task" and from the emergency stop.

Record: the device name, the state words you saw, and whether mute stopped capture.

---

## 3. Desktop control (CTRL-01)

Live desktop control is blocked on this machine by a missing native dependency, not
by the project: `win32ui.pyd` links against **`mfc140u.dll`**, the Unicode MFC
runtime, and that file is not installed. The full diagnosis is in
`docs/CTRL01_MFC140U_DIAGNOSIS.md`.

If you want live control:

1. Install the Visual C++ redistributable **with the MFC component** from Microsoft.
   That is a system change, so it is your decision and your action.
2. Start JARVIS again and open the Computer control panel.
3. Start a scoped session for one approved application.
4. Check: a text editor receives typed text and saves it; a page scrolls; a
   keyboard shortcut works; the clipboard round-trips.
5. Check the safety rules: a target that is not the approved application is
   refused, a stale screen is refused, your own interaction stops the run, and the
   emergency stop releases every key and button.

Record: the application and version, each action you tried, whether it was
verified, and every refusal you saw. A refusal is a pass when it is the right
refusal.

---

## 4. What to send back

- The `ui-review.md` file from each scaling run, with its screenshots.
- The microphone notes from section 2, if a provider has been authorised.
- The desktop-control notes from section 3, if you installed the MFC runtime.
- Anything that looked wrong, even if you are not sure it is a defect.

---

## 5. The one decision that unblocks the Windows sandbox

The sandboxed child cannot load the interpreter, so generated code stays blocked on
Windows. The launcher will not rewrite the host's access-control lists, because a
launcher that can be killed must not leave the host changed. Choose one:

1. **A self-contained runtime copy** the container can already traverse. No host
   change at all; the cost is a copy per launch.
2. **An install-time access grant** you apply yourself, once, outside the launcher.
3. **A launcher with a watchdog** that revokes the grant if the launcher is killed.

Until one of these is chosen, the Windows backend reports itself unverified and
nothing is executed. That is the designed behaviour, not a failure.

