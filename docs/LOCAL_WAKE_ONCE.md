# Local wake cue (code draft)

The desktop has no continuous wake listener in this draft. The command-line
operation is a single explicit listening attempt using the same installed local
Whisper assets as local WAV transcription. It neither launches an assistant
session nor confers consent for a provider, command, or tool.

With JARVIS local audio already opted in and the local speech engine and model
already installed, select the exact ID of a 16 kHz mono microphone displayed in
the local audio inventory. In the project's normal Python environment, invoke:

```cmd
python -m jarvis voice wake-once --device <DEVICE_ID> --listen-locally
```

Replace the placeholder with the selected device ID. Do not start a parallel
desktop voice session. After the listening cue, say only **Hey Jarvis** or
**Hi Jarvis**. The attempt holds up to three seconds of audio in memory, closes
the microphone, then runs local transcription. It returns only a ready or
not-detected result, not a transcript. Ctrl+C cancels the command; a JARVIS
Emergency Stop in the same data root invalidates the attempt even after Resume.

It saves and uploads no audio. The code does not install a runtime or model,
start listening on launch, or open a second listening window. The device and
speech threshold still need normal Windows acceptance before this can be relied
on. This is phrase matching over local speech recognition, not an always-on
acoustic keyword model or owner authentication.

## Desktop HUD handoff

The local draft also adds **Settings → Voice & devices → Arm local wake once**.
It uses the displayed input, the local audio opt-in, and existing installed
speech assets. A short owner-session token is single-use; the UI discards it on
mute, settings close, device change or window blur. Emergency Stop invalidates
the token and local capture, even if Resume follows. The cue does not open a
Gemini conversation or authorize actions. Continuous background wake remains
a separate feature.
