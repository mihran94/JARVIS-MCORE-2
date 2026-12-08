# HUD UI review sheet

**Build commit:** `1a3893e05bbae2b83d92feb9b3dabd1abb4abc4c`
**Rendered against:** http://127.0.0.1:51346/
**Source of the data:** the real JARVIS backend, started by this script

**Checks:** 31 passed, 9 failed, 40 total.

## Uncommitted changes at build time

The tree was not clean when this review was captured:

- ` M .gitignore`
- ` M apps/hud/src/App.tsx`
- ` M apps/hud/src/__tests__/App.test.tsx`
- ` M apps/hud/src/__tests__/ControlPanel.test.tsx`
- ` M apps/hud/src/__tests__/ProviderSettings.test.tsx`
- ` M apps/hud/src/__tests__/VoiceControls.test.tsx`
- ` M apps/hud/src/__tests__/derive.test.ts`
- ` M apps/hud/src/api.ts`
- ` M apps/hud/src/components/BottomBar.tsx`
- ` M apps/hud/src/components/CapabilitiesPanel.tsx`
- ` M apps/hud/src/components/ChatTranscript.tsx`
- ` M apps/hud/src/components/ControlPanel.tsx`
- ` M apps/hud/src/components/LeftPanel.tsx`
- ` M apps/hud/src/components/ProviderSettings.tsx`
- ` M apps/hud/src/components/SelfDevPanel.tsx`
- ` M apps/hud/src/components/SettingsDialog.tsx`
- ` M apps/hud/src/components/TopBar.tsx`
- ` M apps/hud/src/components/VoiceDialog.tsx`
- ` M apps/hud/src/components/VoiceSettings.tsx`
- ` M apps/hud/src/derive.ts`
- ` M apps/hud/src/styles.css`
- ` M apps/hud/src/types.ts`
- ` M docs/KNOWN_ISSUES.md`
- ` M docs/LEGACY_CAPABILITY_PORT.md`
- ` M docs/TEST_EVIDENCE.md`
- ` M docs/voice-interface.md`
- ` M scripts/hud_ui_review.py`
- ` M src/jarvis/api/schemas.py`
- ` M src/jarvis/api/server.py`
- ` M src/jarvis/control/adapters/windows.py`
- ` M src/jarvis/control/runtime.py`
- ` M src/jarvis/control/sdk.py`
- ` M src/jarvis/control/session.py`
- ` M src/jarvis/control/tools.py`
- ` M src/jarvis/desktop.py`
- ` M src/jarvis/memory/index.py`
- ` M src/jarvis/memory/models.py`
- ` M src/jarvis/memory/prompt.py`
- ` M src/jarvis/memory/store.py`
- ` M src/jarvis/providers/gemini_free_tier.py`
- ` M src/jarvis/selfdev/providers.py`
- ` M src/jarvis/voice/settings.py`
- ` M tests/e2e/test_hud_e2e.py`
- ` M tests/integration/test_api_extensions.py`
- ` M tests/integration/test_computer_use_sdk.py`
- ` M tests/integration/test_control_app_open.py`
- ` M tests/integration/test_dot_api.py`
- ` M tests/integration/test_gemini_free_tier.py`
- ` M tests/security/test_windows_target_identity.py`
- `?? apps/hud/src/components/AttachmentPanel.tsx`
- `?? apps/hud/src/components/IntelligenceNavigation.tsx`
- `?? apps/hud/src/components/MemoryNotes.tsx`
- `?? apps/hud/src/components/NewsPanel.tsx`
- `?? apps/hud/src/components/VoicePlayback.ts`
- `?? apps/hud/src/components/Workbench.tsx`
- `?? docs/MARK58_PARITY_MATRIX.md`
- `?? docs/MCORE_CAPABILITY_ROADMAP.md`
- `?? docs/design/`
- `?? native/`
- `?? src/jarvis/control/adapters/wgc.py`
- `?? src/jarvis/control/agent.py`
- `?? src/jarvis/control/pilot.py`
- `?? src/jarvis/dot/coding_approval.py`
- `?? src/jarvis/providers/coding_draft.py`
- `?? src/jarvis/providers/reply_probe.py`
- `?? src/jarvis/studio_episode.py`
- `?? src/jarvis/workbench.py`
- `?? tests/integration/test_computer_use_engine_native.py`
- `?? tests/integration/test_mark58_first_slice.py`
- `?? tests/security/test_native_pointer_scope.py`
- `?? tests/security/test_wgc_boundary.py`
- `?? tests/unit/test_cloud_coding_provider_readiness.py`
- `?? tests/unit/test_coding_approval.py`
- `?? tests/unit/test_computer_use_agent.py`
- `?? tests/unit/test_studio_episode.py`

## Measured results

| Viewport | Mode | Check | Result | Detail |
| --- | --- | --- | --- | --- |
| 1280x720 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1280 against clientWidth 1280 |
| 1280x720 | workspace | the emergency stop is rendered | PASS | found |
| 1280x720 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1280x720 | workspace | the command input is reachable | PASS | visible |
| 1280x720 | workspace | no control is clipped | PASS | nothing clipped |
| 1280x720 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 1280x720 | workspace | the page raised no script error | PASS | no error |
| 1280x720 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |
| 1366x768 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1366 against clientWidth 1366 |
| 1366x768 | workspace | the emergency stop is rendered | PASS | found |
| 1366x768 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1366x768 | workspace | the command input is reachable | PASS | visible |
| 1366x768 | workspace | no control is clipped | PASS | nothing clipped |
| 1366x768 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 1366x768 | workspace | the page raised no script error | PASS | no error |
| 1366x768 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |
| 1920x1080 | workspace | no unintended horizontal overflow | PASS | scrollWidth 1920 against clientWidth 1920 |
| 1920x1080 | workspace | the emergency stop is rendered | PASS | found |
| 1920x1080 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 1920x1080 | workspace | the command input is reachable | PASS | visible |
| 1920x1080 | workspace | no control is clipped | PASS | nothing clipped |
| 1920x1080 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 1920x1080 | workspace | the page raised no script error | PASS | no error |
| 1920x1080 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |
| 2560x1440 | workspace | no unintended horizontal overflow | PASS | scrollWidth 2560 against clientWidth 2560 |
| 2560x1440 | workspace | the emergency stop is rendered | PASS | found |
| 2560x1440 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 2560x1440 | workspace | the command input is reachable | PASS | visible |
| 2560x1440 | workspace | no control is clipped | PASS | nothing clipped |
| 2560x1440 | workspace | no element escapes its panel | FAIL | span.core-orbit |
| 2560x1440 | workspace | the page raised no script error | PASS | no error |
| 2560x1440 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |
| 390x844 | workspace | no unintended horizontal overflow | PASS | scrollWidth 390 against clientWidth 390 |
| 390x844 | workspace | the emergency stop is rendered | PASS | found |
| 390x844 | workspace | the emergency stop is inside the viewport | PASS | inside |
| 390x844 | workspace | the command input is reachable | PASS | visible |
| 390x844 | workspace | no control is clipped | PASS | nothing clipped |
| 390x844 | workspace | no element escapes its panel | PASS | nothing clipped out of its panel |
| 390x844 | workspace | the page raised no script error | PASS | no error |
| 390x844 | compact | compact_view | FAIL | this build has no view-mode toggle, so the corner view could not be driven |

## Rendered screens

![Every rendered screen](contact-sheet.svg)

| Screen | File |
| --- | --- |
| workspace at 1280x720 | `workspace-1280x720.png` |
| workspace at 1366x768 | `workspace-1366x768.png` |
| workspace at 1920x1080 | `workspace-1920x1080.png` |
| workspace at 2560x1440 | `workspace-2560x1440.png` |
| workspace at 390x844 | `workspace-390x844.png` |
## Remaining visual defects

- 1280x720 (workspace): no element escapes its panel - span.core-orbit
- 1280x720 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven
- 1366x768 (workspace): no element escapes its panel - span.core-orbit
- 1366x768 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven
- 1920x1080 (workspace): no element escapes its panel - span.core-orbit
- 1920x1080 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven
- 2560x1440 (workspace): no element escapes its panel - span.core-orbit
- 2560x1440 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven
- 390x844 (compact): compact_view - this build has no view-mode toggle, so the corner view could not be driven

## Accessibility notes

- Every control carries a text label; the destructive control says "Emergency stop", not only red.
- The compact assistant states that no audio is captured, because no microphone is configured.
- The command input keeps a visible focus ring and is reachable by keyboard.
- Status is never carried by colour alone: every state also carries a word.

## Windows scaling

NOT RUN. The viewports above are browser emulations. Windows display scaling at 100%,
125%, 150% and 200% needs the owner's own screen and is recorded as not run.
