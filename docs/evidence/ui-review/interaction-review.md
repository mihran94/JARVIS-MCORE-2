# HUD interaction review

**Build SHA:** `69dc5db790664ba9594970c98ac69d6f31095024`
**Backend:** http://127.0.0.1:55109/
**Source of the data:** the real JARVIS backend, started by this script

**Checks:** 27 passed, 0 failed, 27 total.

## Uncommitted changes at build time

The tree was not clean when this review was captured:

- ` M apps/hud/src/__tests__/VoicePanel.test.tsx`
- ` M apps/hud/src/components/VoicePanel.tsx`
- ` M apps/hud/src/styles.css`
- ` M apps/hud/src/types.ts`
- ` M scripts/hud_interaction_review.py`
- ` M src/jarvis/__main__.py`
- ` M src/jarvis/voice_console.py`
- ` M tests/integration/test_voice_turn_api.py`
- ` M tests/unit/test_voice_console.py`

## Results

| Check | Result | Detail | Screenshot |
| --- | --- | --- | --- |
| the HUD loads against the real backend | PASS | the provider is reported as mock, which is the real backend value |  |
| the page raised no script error | PASS | no error |  |
| an approval is offered for a consequential action | PASS | 2 approval button(s) rendered |  |
| the approval button is visible without scrolling | PASS | the button sits at 456..496 in a panel of 59..513 |  |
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
| a typed voice turn runs the task and shows the answer | PASS | the panel showed the task status and that the wake phrase was typed | [voice-turn.png](voice-turn.png) |
| the voice panel claims no microphone and no audio output | PASS | the panel states what it did not do |  |
| the settings panel shows the masked provider status | PASS | the primary provider shows its credential presence, its cap and why it is blocked | [settings-providers.png](settings-providers.png) |
| the settings dialog fits the window and clears the command bar | PASS | the dialog sits at 58..650 in a viewport of 720 |  |
| the credential field is masked | PASS | the credential field is a password field |  |
| the compact corner shows the same task state as the workspace | PASS | the compact panel shows "எனது கணினியின் நிலையை சரிபார்த்து ஒரு அறிக்கையை ", which is in the workspace queue | [compact-multilingual.png](compact-multilingual.png) |
| the emergency stop is reachable in the compact corner | PASS | the destructive control is rendered in the corner panel | [compact-emergency-stop.png](compact-emergency-stop.png) |
| the emergency stop works from the compact corner | PASS | the compact corner reports the stopped state | [compact-stopped.png](compact-stopped.png) |
| execution resumes after a compact-corner stop | PASS | the command bar offers the normal state again |  |
| the state survives a backend restart | PASS | the task queue is still there after the server on port 55109 was restarted | [recovery-after-restart.png](recovery-after-restart.png) |
| the owner session is re-established with the one-time URL | PASS | the restarted server issued a new one-time URL and the HUD opened with it |  |
| the audit chain is intact after the restart | PASS | the audit chain reports no break |  |

## Not run

- Windows display scaling at 100%, 125%, 150% and 200%: NOT RUN. It needs the
  owner's own screen, and browser emulation is not the same thing.
