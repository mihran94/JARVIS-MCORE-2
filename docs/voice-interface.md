# Native Chat and Voice workspace

The main HUD is one resizable desktop window. Voice and conversation share that
window; microphone selection and local diagnostics live in Settings → Voice &
devices. Existing compatibility components remain in source but are not an
alternative app surface. Provider credentials remain in the existing private data
directory. A session transcript is held in memory; this change adds no persistent
conversation memory.

Opening the HUD or selecting a microphone never starts capture. The Mic button
in the command dock opens a hands-free session. A natural pause ends an utterance, and capture closes
while JARVIS replies. After playback ends, the active session opens a fresh capture.
Idle listening and unusually long utterances have internal safety limits. Each
utterance uses its own Gemini turn with explicit speech boundaries. The speech
starts streaming once detected. The HUD plays reply PCM as it arrives and opens
the microphone again only after the completed reply drains from playback and
the reported Windows speaker latency has elapsed.
Interrupt stops the queued speaker output and discards buffered PCM.
The transcript shows estimated reply latency from the last detected speech to
the first audio buffer scheduled for the speaker. This is measured in memory.
Turning Mic off or selecting Interrupt closes capture and discards pending output;
a new turn remains blocked until cancellation is acknowledged. A failed
cancellation requires another successful mute or Emergency Stop. Reconnect,
Resume and unmuting either control never start capture or replay buffered audio.
Mute replies independently pauses spoken output.

The signal animation represents observed listening/speaking states, not measured
audio amplitude. Core task activity remains separate from voice activity. Reduced
motion disables signal animation. At small sizes only content panes scroll; the
command dock and global Emergency Stop remain accessible.

## Free-tier transport

The ordinary paid-provider spending guard is unchanged. The bounded Gemini path
requires explicit provider enablement plus an existing local owner verification
record in `gemini-free-tier.json`, bound by SHA-256 to the saved credential and
the exact model. Missing verification or a changed key fails closed. Source code
and CI contain neither owner credentials nor a verification record. There is no
automatic fallback and no provider call on startup or configuration inspection.

Before the first local live test, check three things in order:

1. **Key saved:** Saving the masked key changes only local settings.
2. **Project confirmed:** In Google AI Studio, confirm that the same key belongs
   to your billing-disabled project, and check its active Gemini 4 Live limits.
   Settings only reports whether its local record matches the saved key.
3. **Audio heard:** Select the microphone, then verify actual speech is heard
   on the intended speaker. Stop the test if playback or microphone close fails.
   A transcript or a green local status is not proof of audio playback.

This local record is an owner attestation, not a Google billing-status API check.
It cannot detect a later billing change in AI Studio. Use it only with an
independently verified billing-disabled project, and disable the provider if that
status changes. A cap of zero on the ordinary paid path does not itself verify
the separate project's billing state.

Wake-word listening, continuous duplex, echo cancellation and offline STT/TTS are
not connected to this HUD. A six-second turn must not be presented as those
features. Real provider voice playback and an owner-spoken full conversation are
separate live acceptance work.

## Validation

Run the full backend suite, HUD component tests and production build. With the
built HUD, `JARVIS_E2E=1 python -m pytest -q tests/e2e/test_hud_e2e.py` exercises
the real loopback backend and Chromium. Provider/device responses in the Chat,
Voice and microphone UI cases are explicit fixtures; they never contact Google
or open real audio hardware. The separate local microphone diagnostic can verify
hardware stream closure and fresh capture, discarding both frames on the PC.
