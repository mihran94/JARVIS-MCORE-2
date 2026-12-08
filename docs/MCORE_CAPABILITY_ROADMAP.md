# M-CORE 2.0 capability roadmap

Reference: https://github.com/FatihMakes/Mark-LVIII#-capabilities (behavior only, no code, assets, credentials, or Academy plugin files imported).

| Capability | M-CORE starting point | Acceptance before release |
| --- | --- | --- |
| Main chat and separate coding provider | Owner-reviewed text coding draft, using the existing saved provider preference; Gemini conversation remains separate | Preview exact destination and payload; one authorized send; don't substitute providers; distinguish draft from applied work. Add an exact-diff review in an isolated project before any optional apply. |
| Live voice and audio-reactive HUD | Existing Gemini Live and Core states; default device checks available | Prove playback, interruption, mute and reconnect on Windows in Tamil, Tanglish and English. Drive indicators from actual audio/session data. |
| Window observation and desktop control | Existing scoped Windows target inventory and UIA; native adapter code is under development | Inspect one explicitly chosen window read-only first; distinguish unreadable from empty. Reuse scoped owner confirmation and verify exact window/action afterward. No broad desktop grant. |
| Browser and screen/camera | Existing browser and camera surfaces with separate readiness checks | Prove app-scoped observation first; show capture source, keep local by default, show any transfer before consent. Browser workflows must use supported sites and permissions. |
| Research, weather and files | Existing cached news, weather, local file and attachment functions | Track source and freshness; do not call cached responses live; preview any file shared externally; no following instructions from pages automatically. |
| Background tasks, routines and remote dashboard | Mission/task controls exist, remote and scheduling require separate qualification | Verify cancellation, restart checkpoints, no duplicate execution, and authenticated scoped owner review. Keep remote controls off until separately configured. |
| Memory, undo, user experience | Existing memory and HUD shells | Verify review/delete and privacy boundaries; offer undo only for actions proven reversible. Keep one window and readable chat. |
| Optional biometric / gestures / third-party plugins | Not part of this release | Do not copy unavailable plugins. Any future biometric feature must be separately opted in, reviewed for privacy and lockout recovery. |

Windows acceptance is not established by README claims or a green frontend test. Keep Emergency Stop, per-action approval, secure credential storage, and no unapproved live calls or installations.
