# The Windows Computer Use Engine

**Date:** 2026-12-06. **Branch:** dev/blueprint-completion-2026-12-06.

This is the audit of the existing automation modules and the record of what this
change adds. Nothing here is a second automation system: the engine is a vocabulary
over the control engine that was already in the tree.

## The audit

| Capability | Before this change | Now |
|---|---|---|
| Typed desktop actions | control.click, control.double_click, control.scroll, control.drag, control.type_text, control.hotkey, control.key_press, control.key_release, control.clipboard_copy, control.clipboard_paste, control.window | unchanged |
| Scoped permission model | one session, one exclusive desktop lease, app and category scope, time limit, action budget | unchanged |
| Target verification | live PID, process name, window handle, reviewed title, DPI, focus, observation freshness, re-observation before input | unchanged, and the focus is now re-checked before every step of a save |
| Owner takeover | mouse movement and focus change abort the action and release held input | unchanged |
| Emergency Stop | stops dispatch, cancels eligible work, releases held keys and buttons, reports in-flight work | unchanged |
| Evidence | every action records an evidence row; the exercise ledger separates a simulated run from a live one | unchanged, and the ledger now keeps the tested actions and the adapter version |
| Downloads | staged to an exact fresh destination, content type, size and checksum verified | unchanged |
| Browser | Playwright adapter with an isolated context and an origin allow-list, one submission per approval | unchanged |
| Machine inspection | an allow-listed command broker with fixed programs, arguments and limits | unchanged |
| Application register | one row per known application with the evidence behind its status | unchanged, and the row now publishes the app version, the adapter version, the tested actions, the date and the limits |
| Accessibility tree | none | added |
| Element targeting | none | added |
| Window restore, virtual desktop, point mapping | none | added |
| Native SendInput structures | pywinauto only | added, as a tested native layer |
| Target window capture | a screen region capture with optional OCR | added, and it says plainly what it cannot do |
| A reusable automation vocabulary | the broker tools only | added, as the Computer Use SDK |
| Application workflows | none | added, as declarations |
| Native skill documentation | none | added |

## The SDK

eighteen operations over the existing engine: list_windows, get_active_window,
inspect_window, capture_window, get_ui_tree, find_element, ground_element, click,
double_click, type_text, press_keys, scroll, drag, launch_app, focus_window,
wait_for_element, verify_result, stop_execution.

The rules it keeps:

* an observation that touches one window needs an active scoped session, so an
  unscoped caller cannot read another window's controls or capture the screen;
  the SDK checks app, origin, window category, expiry, lease and remaining budget
  before reading, resolves the supplied identity against the adapter's current
  window inventory, and rechecks scope against a fresh observation. A session
  for Notepad cannot read a different application's document or screen. Reads
  may inspect a background window without moving focus or consuming input budget;
* SDK target actions explicitly carry the selected adapter into the typed broker;
  they do not fall back to the runtime's default simulator. App launch keeps its
  separate exact-approved native launch path;
* an action is a typed action. Inside a scoped session the owner grant may cover a
  routine action of a covered category, and anything else waits for an exact
  approval and the result says awaiting_approval;
* an action is never retried by the SDK, and a failing lifecycle hook cannot change
  an outcome.

## Grounding: a description becomes one element

`find_element` looks an element up by its exact name, its control type or its
automation id. That is a lookup, not an understanding: "the Save button", "the
field next to Cancel" and the Tamil equivalent all describe elements that have
no such name.

`ground_element` reads the accessibility tree the adapter already produced and
scores every element against the description. It never guesses:

* the name matching exactly, the name containing the phrase, a **term** the name
  answers to (*save*, *file name*, *சேமி*), the **kind** of the element (button,
  field, menu item, checkbox), the **container** it sits in ("the Save button in
  the toolbar"), the **neighbour** it sits beside ("the field next to Cancel",
  measured from the rectangles the adapter reports), and an **ordinal** ("the
  second button") are each evidence, and the reasons are reported with the
  result;
* when two elements match the description equally well, the grounding **refuses**
  and reports the candidates, so the owner chooses. A grounding that guesses is
  worse than a grounding that refuses, because a wrong element becomes a wrong
  click;
* a **disabled** element is never a candidate: it cannot be acted on;
* it is an observation. It reads the tree and it never sends input.

The vocabulary is small on purpose: it covers the controls this build has met and
the four languages this build speaks. Anything outside it is reported as not
found rather than stretched into a match. `src/jarvis/control/grounding.py`,
`tests/unit/test_control_grounding.py` and the SDK tests prove it against the
simulated desktop; a real Windows run is still the owner's to do.

## The browser workflow that is really proved

The browser path is proved end to end against **a local page**: a small form
with one field and one submit button, served by the test itself on the
loopback interface. The workflow drives the ordinary typed browser tools -
`control.browser_navigate`, `control.browser_type`, `control.browser_submit` and
`control.browser_read` - through the real broker, the policy gateway, the
approval service and the audit trail, and the result is read back from the page
and compared with what was typed.

What the run proves:

* the **allow-list accepts** the approved origin: the navigation is scoped to
  the session origin, and it is the session that grants it, never the tool;
* the **submission waits** for the owner own exact, single-use approval: the
  action is proposed, the page receives nothing, and the run is refused until
  the owner approves that exact action hash;
* the **read-back matches**: the page reports what it received, the read
  returns it, and the comparison is the test own assertion;
* the **origin allow-list refuses**: a navigation to an origin the owner did not
  approve is refused at the session scope with `origin_not_in_session_scope` -
  even after the owner approved that very action - and the unapproved page is
  never requested, which the test proves by counting the requests its own
  second server received.

What it does not prove: **no real site has been visited.** The page is the
test own loopback page; nothing outside this machine was contacted, the owner
own browser was never driven, and the run is recorded in the ledger as an
isolated-browser exercise, which never makes an application `supported`.

`tests/integration/test_control_browser_workflow.py` (3 tests) is that proof.
The adapter it uses opens the first page of a fresh context itself and waits
for the document a submission produced, so a read that follows a submission
reads the page the submission produced.

## What is deliberately not implemented

* **Windows.Graphics.Capture.** The documented way to capture an occluded window is
  not implemented: it needs a WinRT and Direct3D capture frame pool, this build has
  no such dependency, and a path that could not be run or verified here would be a
  false claim. The capture that exists uses PrintWindow, and it says in its own
  output that a fully covered window may come back black.
* **Screenshot-based visual grounding.** The screen adapter can capture a region and
  run OCR on it. There is no model that turns a picture into a target, so no claim is
  made that a click was grounded in what was seen.
* **Real application adapters.** The fourteen application adapters are declarations
  of reusable workflows, not scripts, and every one of them is not tested until it is
  really run against the application on the owner desktop. They are exercised
  against the simulator, and that proves the plumbing and never the application
  (see `docs/COMPATIBILITY_REGISTER.md`).
* **A second input path.** pywinauto already drives the Windows input queue. The
  native SendInput layer builds the documented structures and is proved on every
  platform, but it does not replace the path that is already exercised.

## The tests

* tests/integration/test_computer_use_sdk.py - the eighteen operations, the
  session rule, the approval rule, the hooks and the stop.
* tests/unit/test_control_grounding.py - the description is broken into the parts
  that can be matched, an exact name is grounded, two alike elements are refused,
  a neighbour is found by where it sits, a container narrows the search, a Tamil
  description grounds the same element, and a disabled element is never a candidate.
* tests/unit/test_control_applications.py - every workflow names a tool that exists,
  the consequential ones need an approval, and nothing claims support.
* tests/unit/test_sendinput.py - the native structures and the refusal for a point
  outside the virtual desktop.
* tests/security/test_windows_computer_use.py - the tree, the element search, the
  restore, the virtual desktop and the point mapping, against controlled facts.
* tests/integration/test_control_browser_workflow.py - the browser workflow, end
  to end, against a page the test serves itself: the navigation, the typing, the
  submission that waits for the owner exact approval, the read-back, and the
  refusal of an origin the owner never approved.
* tests/integration/test_control_exercise_ledger.py - the declared workflows run
  against the simulator, the ledger records them, and the register still refuses
  to call any application supported.

Every one of them runs against a simulator or against controlled Windows facts. None
of them is a live Windows test, and the live tests are the owner checklist in
docs/WINDOWS_ACCEPTANCE_STEPS.md and docs/NOTEPAD_SAVE_LIVE_TEST.md.
