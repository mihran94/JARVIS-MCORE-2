# Native Python desktop parity

The Windows Main launcher runs the Tk/ttk frontend and existing Python
backend without a browser renderer, Node, or a compiled HUD. It uses
the same loopback session and task-policy API. The web HUD stays as a
rollback and for surfaces not yet migrated; it is not the native launcher.

Native: system status; cached/public headline controls; local private note
read/search/create; local one-time reminder creation/view; tasks and exact
approval review; activity; plugin catalog and Dot draft; Camera and Gemini
controls with their existing availability gates; emergency stop and resume.
The optional personal theme adds a native perspective-projected dashboard
hologram. F4 toggles voice mute; F11 toggles fullscreen; Escape exits
fullscreen or interrupts voice, without granting or cancelling task approvals.
Approval dialogs keep their own Escape handling.

Partial: local provider credential settings are masked; activity and mission
tracking do not automate execution; creative review/export does not control
external editors; phone pairing is read-only. Recurring reminder editing,
note editing/export, network graphs, and complete phone and web-specific
workflows are not yet native. Camera requires a supported local capture backend.
Gemini Live requires confirmed Free Tier configuration and an explicitly
requested test. Neither hardware path is verified by local automated tests.

Do not remove the desktop fallback before the remaining launch and rollback
checks pass. Third-party personal theme attribution stays outside public source.

Local Voice on the Windows development build uses a checked local Whisper
bundle. WAV transcription was exercised through the real authenticated
loopback server with a public Tamil clip. The manual three-second microphone
mode requires the existing saved Local Audio opt-in and a matching input
device; F4 or Escape while on Local Voice cancels instead of submitting.
A transcript is only a draft in the same main input and never a voice reply
or automatic task. The single-use lease, cancellation, and Emergency Stop
were verified with a fixture, not physical hardware. No audio was uploaded.

### Windows source ZIP acceptance

After the approved changes have merged and passed CI, export that exact main
commit to the source ZIP. Extract it, run setup_desktop.cmd once, then open
Start JARVIS Native.cmd. No private profile, credentials, personal palette,
original Mark implementation, model, virtual environment, or caches belong
in the archive. The included original default palette does not require the
personal theme. Keep start_jarvis.cmd as the existing fallback.

Reference parity: left navigation and live CPU, memory, and disk gauges;
central layered Arc Core with pointer movement and reply audio waveform;
right-side communications, command, file/folder selection, and mute;
date/time; closable News; appearance, plugins, and memory entry points.
Windows file/folder pickers and the native Explorer drop target show the
selected basename only. One item at a time; it is not opened, uploaded,
or automatically used by a task. The chooser remains available if native
drop registration fails.
A one-shot Local Voice capture can now drive the microphone waveform and
listening indicator with real peak levels. The loopback API exposes at most
18 recent levels, only during capture and only to its authenticated owner
and matching attempt; it never exposes raw audio. Windows loopback was
verified with simulated input; physical mic and offline spoken replies are
not verified. Mark plugins, contact data, credentials, and runtime are not
imported.

The prominent Interrupt button stops local/cloud voice and camera and calls
the durable Emergency Stop endpoint for execution. The native window remains
latched until explicit Resume in Controls; a failed/unknown Stop never
re-enables task submission. About, including optional palette attribution,
is in Settings. No private-profile changes are needed for these controls.
