# M-CORE HUD integration

The existing M-CORE app remains the runtime. No Mark launcher, Python modules,
provider code, models, or account/runtime data is loaded.

- **LOOK → M-CORE accents** adds seven independently selected swatches. They use
  the existing local preference and contrast check and do not alter status or
  Emergency Stop colours.
- **Core → Show news** opens the local cached headlines under the hologram.
  Hide news returns that space to the hologram. Network refresh still needs
  a distinct button press, and the camera remains on its own control.
- **Tasks → Main Agent** shows the next task that needs attention from the
  existing task feed. Inspect selects the existing task; only those existing
  controls can approve or act. The card reports actual specialist names and
  recorded evidence, and hides stale task data when disconnected or stopped.

## Reference and provenance

[Mark LVIII by FatihMakes](https://github.com/FatihMakes/Mark-LVIII) served as a
behavioral reference. Its license is [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
An earlier preview used seven attributed Mark accent values; its original
notice remains in that version. This update replaces those values with M-CORE
selections. It does not change rights in any past version or third-party code.

See [the parity matrix](MARK58_PARITY_MATRIX.md) for the broader comparison.
These changes do not port Mark's PyQt entry point or establish full parity
with its voice, desktop, security, or companion workflows.

## Voice controls

F4 applies to the actual voice session and blocks a fresh microphone turn
while muted. An in-flight turn can report closing or closure unconfirmed;
only the backend acknowledgement confirms closure. Unmuting does not restart
capture. Speaker mute also silences the local studio readback. A completed
Gemini WAV can play if no streamed PCM was playable. These safeguards do not
establish live Gemini audio or wake-word acceptance on the owner's PC.
