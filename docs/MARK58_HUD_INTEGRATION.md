# Mark 58 HUD integration

The existing M-CORE app remains the runtime. No Mark launcher, Python modules,
provider code, models, or account/runtime data is loaded.

- **LOOK → Mark 58 accents** adds the seven original swatches. Selecting one
  uses the existing local custom-colour preference and contrast check. It
  does not alter status or Emergency Stop semantics.
- **Tasks → Main Agent** shows the next task that needs attention from the
  existing task feed. Inspect selects the existing task; only those existing
  controls can approve or act. The card reports actual specialist names and
  recorded evidence, and hides stale task data when disconnected or stopped.

## Credit and license

The seven accent names and RGB values come from [Mark LVIII by
FatihMakes, pinned source](https://github.com/FatihMakes/Mark-LVIII/blob/87ae1c6c50acbbee19020fe646b0f04512a70635/gui/look.py#L437-L439),
copyright © 2026 FatihMakes, under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
The names' capitalization and the integration into React are adapted; RGB values
are unchanged. That material is for non-commercial use under its original terms;
this notice is not a license grant for unrelated M-CORE code.

See [the parity matrix](MARK58_PARITY_MATRIX.md) for the broader comparison.
These changes do not port Mark's PyQt entry point or establish full parity
with its voice, desktop, security, or companion workflows.
