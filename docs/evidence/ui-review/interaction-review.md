# HUD interaction review

**Build SHA:** `fc30bacc91de064f7c6361f40e48cc2ad06855a9`
**Backend:** http://127.0.0.1:45591/
**Source of the data:** the real JARVIS backend, started by this script

**Checks:** 23 passed, 0 failed, 23 total.

## Uncommitted changes at build time

The tree was not clean when this review was captured:

- ` M apps/hud/src/App.tsx`
- ` M apps/hud/src/api.ts`
- ` M apps/hud/src/components/BottomBar.tsx`
- ` M apps/hud/src/components/CapabilitiesPanel.tsx`
- ` M apps/hud/src/styles.css`
- ` M apps/hud/src/types.ts`
- ` M docs/ACCEPTANCE_MATRIX.md`
- ` M docs/KNOWN_ISSUES.md`
- ` M docs/LIVE_PROVIDER_SETUP.md`
- ` M docs/TEST_EVIDENCE.md`
- ` M docs/WINDOWS_ACCEPTANCE_STEPS.md`
- ` M scripts/hud_interaction_review.py`
- ` M src/jarvis/__main__.py`
- ` M src/jarvis/api/schemas.py`
- ` M src/jarvis/api/server.py`
- ` M src/jarvis/app.py`
- ` M src/jarvis/core/credential_file.py`
- ` M src/jarvis/integrations/registry.py`
- ` M src/jarvis/memory/schema.py`
- ` M src/jarvis/memory/workflows.py`
- ` M src/jarvis/providers/router.py`
- ` M src/jarvis/tools/base.py`
- ` M src/jarvis/tools/broker.py`
- ` M src/jarvis/voice/service.py`
- `?? apps/hud/src/__tests__/ProviderSettings.test.tsx`
- `?? apps/hud/src/components/ProviderSettings.tsx`
- `?? docs/evidence/uncertain-effect.md`
- `?? scripts/local_ai_probe.py`
- `?? scripts/uncertain_effect_report.py`
- `?? scripts/windows_dependency_probe.py`
- `?? src/jarvis/adapters/`
- `?? src/jarvis/core/json_file.py`
- `?? src/jarvis/missions/`
- `?? src/jarvis/setup/`
- `?? src/jarvis/verification/fixtures.py`
- `?? src/jarvis/verification/reconciler.py`
- `?? src/jarvis/voice/settings.py`
- `?? tests/integration/test_api_extensions.py`
- `?? tests/integration/test_missions.py`
- `?? tests/integration/test_provider_settings.py`
- `?? tests/integration/test_uncertain_effect.py`
- `?? tests/integration/test_workflow_lifecycle.py`
- `?? tests/unit/test_adapter_contract.py`
- `?? tests/unit/test_setup_guide.py`

## Results

| Check | Result | Detail | Screenshot |
| --- | --- | --- | --- |
| the HUD loads against the real backend | PASS | the provider is reported as mock, which is the real backend value |  |
| the page raised no script error | PASS | no error |  |
| an approval is offered for a consequential action | PASS | 2 approval button(s) rendered |  |
| the exact approval is accepted and bound to its action | PASS | the action moved to approved; the approval is single-use and bound to the action hash | [approval-approved.png](approval-approved.png) |
| the approved action executes and is verified | PASS | the task reached SUCCEEDED and the backend recorded the evidence | [approval-executed.png](approval-executed.png) |
| the approval is single-use and bound to its action hash | PASS | the detail shows the approval record and the action hash it is bound to |  |
| a denial is honoured and nothing runs | PASS | the action was denied and no effect was produced | [approval-denied.png](approval-denied.png) |
| the emergency stop is reachable from the command bar | PASS | the stop engaged and the HUD reported it | [emergency-stop-engaged.png](emergency-stop-engaged.png) |
| new work is refused while the emergency stop is engaged | PASS | the HUD still reports the stopped state after a new goal was submitted | [emergency-stop-blocks.png](emergency-stop-blocks.png) |
| execution can be resumed | PASS | the command bar offers the normal state again |  |
| Tamil, Tanglish, English and French goals are rendered | PASS | every goal is in the task queue |  |
| the multilingual queue is captured | PASS | four languages in the rendered queue | [multilingual-queue.png](multilingual-queue.png) |
| a very long multilingual goal is rendered whole | PASS | the goal is in the queue and the item overflows: False | [long-multilingual-goal.png](long-multilingual-goal.png) |
| a long goal does not push the queue into horizontal scroll | PASS | scrollWidth 248 against clientWidth 248 |  |
| the settings panel shows the masked provider status | PASS | the primary provider shows its credential presence, its cap and why it is blocked | [settings-providers.png](settings-providers.png) |
| the credential field is masked | PASS | the credential field is a password field |  |
| the compact corner shows the same task state as the workspace | PASS | the compact panel shows "எனது கணினியின் நிலையை சரிபார்த்து ஒரு அறிக்கையை ", which is in the workspace queue | [compact-multilingual.png](compact-multilingual.png) |
| the emergency stop is reachable in the compact corner | PASS | the destructive control is rendered in the corner panel | [compact-emergency-stop.png](compact-emergency-stop.png) |
| the emergency stop works from the compact corner | PASS | the compact corner reports the stopped state | [compact-stopped.png](compact-stopped.png) |
| execution resumes after a compact-corner stop | PASS | the command bar offers the normal state again |  |
| the state survives a backend restart | PASS | the task queue is still there after the server on port 45591 was restarted | [recovery-after-restart.png](recovery-after-restart.png) |
| the owner session is re-established with the one-time URL | PASS | the restarted server issued a new one-time URL and the HUD opened with it |  |
| the audit chain is intact after the restart | PASS | the audit chain reports no break |  |

## Not run

- Windows display scaling at 100%, 125%, 150% and 200%: NOT RUN. It needs the
  owner's own screen, and browser emulation is not the same thing.
