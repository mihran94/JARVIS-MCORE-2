# Windows live acceptance, in small steps

**Date:** 2026-12-05
**Scope:** what only the owner can check, because it needs the owner's own Windows
session, screen, audio hardware and applications.

Do the steps in order from a separate checkout of the exact PR revision, in a
normal (non-elevated) Windows CMD. Do not use the old JARVIS checkout or data.
The mock HUD preview needs no provider credential, paid API, installer or Node
build if the matching, verified CI `hud-dist` artifact is already placed in
`apps/hud/dist` in the preview checkout. Do not mix assets and source revisions.

## Step 0 - Read-only probes

Choose an existing Python 3.12+ installation or virtual environment with the backend
dependencies. Use its absolute path for both the probe and preview: `python` and
the CMD launcher's `py -3` need not select the same interpreter. Run from the
preview checkout root. Replace the illustrative `JARVIS_PY` path and use a
previously unused preview name and free loopback port:

    set "JARVIS_PY=C:\path\to\existing\python.exe"
    set "JARVIS_PREVIEW=%LOCALAPPDATA%\JarvisMCore2-HUD-Preview"
    set "PYTHONPATH=%CD%\src"
    git rev-parse HEAD
    "%JARVIS_PY%" -c "import sys, fastapi, uvicorn; print(sys.executable); print(sys.version)"
    "%JARVIS_PY%" scripts/windows_dependency_probe.py --out "%JARVIS_PREVIEW%\evidence\windows-dependencies.md"
    "%JARVIS_PY%" scripts/local_ai_probe.py --out "%JARVIS_PREVIEW%\evidence\local-ai-probe.md"
    "%JARVIS_PY%" -m jarvis --root "%JARVIS_PREVIEW%\data" --provider mock setup

Record the executable, launched checkout path, exact Git SHA, and matching HUD
artifact/build together. The window title or protocol number does not identify a
checkout. `JARVIS_PROJECT_ROOT` selects a self-development checkout; it does not
change which dashboard the desktop launcher serves. If an import is missing, stop and
report it; do not install anything as part of this test. Store the reports outside
the checkout.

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

## Step 1 - Native window and display scaling

Start the same mock-only preview in CMD:

    "%JARVIS_PY%" -m jarvis --root "%JARVIS_PREVIEW%\data" --provider mock desktop --port 18765

Expect one visible, resizable JARVIS window. No browser tab, separate webpage or
Compact Corner should open. WebView2 helper processes are expected and do not
count as separate windows. If the HUD or WebView2 is missing, record the error
and stop this check rather than opening a browser workaround.

For each available Windows scale (100%, 125%, 150% and 200%):

1. Change Windows **Settings > System > Display > Scale**. If it requires signing
   out while other work is open, record that scale as NOT RUN.
2. Start the same preview. Resize it down, maximize and restore it. Check that
   the panel text wraps, there is no horizontal page overflow, and the composer,
   Settings and Emergency Stop remain reachable.
3. Close the window. Confirm the preview CMD returns to its prompt; relaunch on
   the same port to verify the previous backend released it. The microphone
   should remain off throughout this mock-only check.
4. Record PASS, FAIL with the exact control, or NOT RUN. Restore the original
   Windows scale. If sharing a capture, crop unrelated content and omit secrets.

**Send back:** exact source SHA, scaling/window results, and whether re-launch
on the same port worked. A passing Chromium fixture or hosted CI job does not
replace this Windows check. This step does not verify live voice or Computer Use.

---

## Optional camera preview check (local, no API key)

In the same isolated preview, select **Start camera** only when ready to allow
the desktop window to use the webcam. Verify that it stays off before the click,
never asks for microphone access, and shows **Camera on** only when video plays.
Test permission denial, **Stop camera**, minimizing or closing the window,
and camera removal. Restoring the window must not restart the camera. Record
statuses only; do not capture or share images of the camera feed. This is a local
preview, not AI vision, recording, or a call. Camera permission and track
lifecycle follow the [W3C Media Capture and Streams specification](https://www.w3.org/TR/mediacapture-streams/).

---

## Step 2 - Microphone

The microphone starts closed. **Settings → Voice & devices** has two separate checks:

1. **Windows default microphone** measures the Windows-default input locally.
   A signal here does not prove that the input used for Gemini is available.
2. **Gemini input (local check)** displays JARVIS's chosen device. **Test** briefly
   reads and discards two frames and verifies mute, fresh capture and closure.
   This uses no provider, credential, or spending cap. If no device appears,
   first check the owner-local audio opt-in. The Windows desktop setup installs
   the hash-pinned sounddevice backend in the launcher venv; setup never opens
   a microphone. In **Settings → Voice & devices → JARVIS microphone setup**,
   choose **Enable on next launch**, close JARVIS and start it again. The
   setting changes no live or scheduled capture. Then select the desired
   Gemini microphone in Settings.
   Do not retry the Windows meter or change the Gemini key to diagnose a
   missing JARVIS input.

Only after the local input check, verify the current billing-disabled project
and matching saved credential as described in [Voice interface](voice-interface.md).
A local pass or a transcript does not prove the owner can hear a live Gemini
reply. In an authorized live test, verify audible speech, mute, disconnect, and
interrupt without changing the Emergency Stop behavior.

**Send back:** the selected Gemini input name, local capture closure result,
and separately whether a live reply was audible (or not tested).

---

## Step 3 - Scoped desktop control (CTRL-01)

**Open-only checkpoint:** in an isolated current preview, start a control session
scoped to Notepad and Window, then enter `Open Notepad` (or `Notepad open pannu`)
in the mock planner. Review and approve the separate `control.app_open` action
and run the queued task. No other executable or arguments are allowed. The
result passes only if JARVIS observes one new window owned by the launched
process. On a packaged Notepad that hands off to another process, the launch may
be unverified. If status is uncertain, inspect it; do not retry blindly or close
an existing editor. This check is not proof of keyboard/mouse or saved content.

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
- The Step 1 SHA, native window scale results, and same-port re-launch result.
- The microphone notes, once a provider is authorised.
- The desktop-control notes, if the MFC runtime was installed.
- The browser-workflow notes.
- Anything that looked wrong, even if you are not sure it is a defect.
