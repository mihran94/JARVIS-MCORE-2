# Windows live acceptance, in small steps

**Date:** 2026-12-05
**Scope:** what only the owner can check, because it needs the owner's own Windows
session, screen, audio hardware and applications.

Do the steps **in order**. Each one is small, each one can be stopped after it, and
each one has an exact command and an exact "what to send back". Nothing here is
installed by the launch command, and every step is reversible.

Before the first step, open a normal (non-elevated) Command Prompt and start JARVIS:

    run_jarvis.cmd serve

Open the one-time URL it prints. Do not run any of this against your old JARVIS data
or repository.

---

## Step 1 - HUD display scaling (do this first)

The review sheets were rendered at 1280x720, 1366x768, 1920x1080, 2560x1440 and
390 CSS px. Those are **browser viewports**, not Windows display scaling, and the
sheets say so. This step supplies the missing evidence.

For each of 100 %, 125 %, 150 % and 200 %:

1. Settings -> System -> Display -> Scale. Set the scale.
2. Sign out and back in if Windows asks for it; some scales only apply after that.
3. Reload the HUD.
4. Look at the Mission Workspace and at the compact corner. The "Compact corner"
   button in the header switches between them.
5. Write down anything wrong: a clipped label, a hidden button, overlapping panels,
   text that scrolls sideways, a control that does not fit.

Capture the evidence from the project directory, with the port and the one-time URL
of your running JARVIS:

    python scripts/hud_ui_review.py --out docs/evidence/ui-review --server-url http://127.0.0.1:8765 --bootstrap-url "<the one-time URL>"

**Pass means:** no unintended horizontal scroll, no clipped label, no hidden action
button, no overlapping panel, the emergency stop visible, the compact corner inside
the work area.

**Send back:** the ui-review.md file and its screenshots, once per scale.

---

## Step 2 - Microphone

The HUD says **no audio is captured**, because no microphone is configured and no
provider is authorised. That is deliberate: nothing is recorded today.

This step needs Step 4 first, because capture only exists once a provider is
authorised. When it is:

1. The device list shows your microphone and you can select one.
2. Mute stops capture: no audio reaches the provider while muted.
3. Unplugging the device is reported, not silently ignored, and capture stops.
4. The HUD state word changes only from real capture, never from an animation.
5. Barge-in stops the spoken reply, and "Stop speaking" stays separate from
   "Cancel task" and from the emergency stop.

**Send back:** the device name, the state words you saw, and whether mute stopped
capture.

---

## Step 3 - Scoped desktop control (CTRL-01)

Live desktop control is blocked by a missing native dependency, not by the project:
win32ui.pyd links against **mfc140u.dll**, and that file is not installed. The full
diagnosis, the exact Microsoft package and the reversible steps are in
docs/CTRL01_MFC140U_DIAGNOSIS.md. Installing it is your decision and your action.

After the DLL is present:

1. Start JARVIS and open the Computer control panel.
2. Start a scoped session for one approved application.
3. Check the actions: a text editor receives typed text and saves it; a page
   scrolls; a keyboard shortcut works; the clipboard round-trips.
4. Check the refusals: a target that is not the approved application is refused, a
   stale screen is refused, and your own interaction stops the run.
5. Check the emergency stop: it ends the session and releases every held key and
   button.

**Send back:** the application and version, each action you tried, whether it was
verified, and every refusal you saw. A refusal is a pass when it is the right
refusal.

---

## Step 4 - One browser workflow

The Playwright browser adapter does not depend on MFC, so this step can run before
Step 3 if you prefer.

1. Open the browser panel and start a session scoped to one origin you approve.
2. Navigate to a page on that origin and confirm the origin check refuses anything
   else.
3. Perform one action that submits exactly once, and confirm the submission ledger
   shows a single submission.
4. Cancel mid-flight and confirm nothing is submitted afterwards.

**Send back:** the origin, the action, the ledger entry and the cancel result.

---

## Step 5 - The live provider

Choose one provider and a monthly spending cap, then enter the credential locally.
docs/LIVE_PROVIDER_SETUP.md lists the supported options, what each one needs and the
exact entry command. Nothing is submitted to a provider until the credential and the
authorisation flag are both present.

---

## What to send back

- The ui-review.md file and screenshots from each scaling run.
- The microphone notes, once a provider is authorised.
- The desktop-control notes, if you installed the MFC runtime.
- The browser-workflow notes.
- Anything that looked wrong, even if you are not sure it is a defect.
