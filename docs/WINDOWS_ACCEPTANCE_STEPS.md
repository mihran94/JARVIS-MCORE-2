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

## Step 0 - Read-only probes

Two probes read the machine and change nothing. Run them first: their answers decide
which of the later steps are even possible.

    python scripts/windows_dependency_probe.py --out docs/evidence/windows-dependencies.md
    python scripts/local_ai_probe.py --out docs/evidence/local-ai-probe.md
    jarvis setup

The first answers whether the Unicode MFC library the desktop control needs is
present, whether the interpreter matches it, and whether the VC++ runtimes are
installed. The second answers whether Ollama is running, **which models are already
installed**, screens their file sizes against measured available RAM/VRAM, and -
separately - detects local speech recognition and speech output components. A
file-size candidate is not verified runtime fit: context/KV cache and other overhead
need extra memory. An installed speech package is not proof of working audio; the
probe labels inference, recognition and playback readiness **NOT VERIFIED**. It never downloads a
model: if one is missing it says so and asks. The Ollama URL must be a loopback
HTTP origin; redirects, inherited proxies and oversized responses are refused.

The third is the **guided setup**: it measures this installation right now and prints
each step with its state, the reason and the exact command that moves it forward. It
reads; it installs nothing and spends nothing. It is the shortest answer to "what is
still missing?".

**Send back:** both probe reports, and the setup output if a step surprises you.

---

## Step 1 - HUD display scaling (do this next)

The review sheets were rendered at 1280x720, 1366x768, 1920x1080, 2560x1440 and
390 CSS px. Those are **browser viewports**, not Windows display scaling, and the
sheets say so. This step supplies the missing evidence.

For each of 100 %, 125 %, 150 % and 200 %:

1. Settings -> System -> Display -> Scale. Set the scale.
2. Sign out and back in if Windows asks for it; some scales only apply after that.
3. Reload the HUD.
4. Look at the Mission Workspace and at the compact corner. The "Compact corner"
   button in the header switches between them, and **Settings -> Providers** shows
   the masked credential status, the owner switches and the spending caps.
5. Open the **Delivered phases** panel and pick **Adapters** and **Setup**: every
   adapter answers one versioned contract, and the setup steps show what is ready
   and what is not. Both are read-only.
6. Write down anything wrong: a clipped label, a hidden button, overlapping panels,
   text that scrolls sideways, a control that does not fit.

Capture the evidence into a **separate folder per scale**, so the four runs can be
compared and none of them overwrites another:

    python scripts/hud_ui_review.py --out docs/evidence/ui-review/scale-100 --server-url http://127.0.0.1:8765 --bootstrap-url "<the one-time URL>"
    python scripts/hud_ui_review.py --out docs/evidence/ui-review/scale-125 --server-url http://127.0.0.1:8765 --bootstrap-url "<the one-time URL>"
    python scripts/hud_ui_review.py --out docs/evidence/ui-review/scale-150 --server-url http://127.0.0.1:8765 --bootstrap-url "<the one-time URL>"
    python scripts/hud_ui_review.py --out docs/evidence/ui-review/scale-200 --server-url http://127.0.0.1:8765 --bootstrap-url "<the one-time URL>"

**Pass means:** no unintended horizontal scroll, no clipped label, no hidden action
button, no overlapping panel, the emergency stop visible, the compact corner inside
the work area.

**Send back:** the four ui-review.md files and their screenshots, one folder per
scale.

---

## Step 2 - Microphone

The HUD says **no audio is captured**, because no microphone is configured and no
provider is authorised. That is deliberate: nothing is recorded today, and a
credential alone does not change it - the provider also needs the owner's switch, a
wired transport and a spending cap above zero.

When a provider is authorised:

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

Live desktop control needs the Unicode MFC runtime. The read-only probe in Step 0
says whether it is there. If it is missing, the exact Microsoft package, the
architecture, the official download and the reversible steps are in
docs/CTRL01_MFC140U_DIAGNOSIS.md. Installing it is your decision and your action.

After the library is present:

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

**The spending cap is zero, so no live request is made.** Gemini Live is the primary
voice provider, and MiniMax and OpenAI are configurable as owner-enabled
alternatives; whichever you choose, the data only goes there after you have enabled
it yourself. The supported options, what each one needs, and the cost question are
in docs/LIVE_PROVIDER_SETUP.md.

**Send back:** nothing yet - this step waits for your decision.

---

## What to send back

- The two probe reports from Step 0.
- The four ui-review.md files and their screenshots, one folder per scale.
- The microphone notes, once a provider is authorised.
- The desktop-control notes, if the MFC runtime was installed.
- The browser-workflow notes.
- Anything that looked wrong, even if you are not sure it is a defect.
