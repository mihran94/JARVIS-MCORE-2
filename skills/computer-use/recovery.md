# Recovery

## The three outcomes

**Succeeded.** The action ran and the verification read back what was expected. The
evidence is recorded against the task.

**Failed.** The action was refused or the verification did not match. Nothing was
written, or what was written is not what was asked for. The file, if any, is left in
place for the owner to look at. It is never deleted automatically.

**Uncertain.** The action may have taken effect and the outcome could not be
confirmed. This is the state that matters: an uncertain effect is never replayed, and
it is never smoothed over into a success.

## When a step is uncertain

1. Stop. Do not send the next input.
2. Report what was dispatched, what was observed and what is unknown.
3. Let the owner reconcile it. The receipt of a real effect settles it; a duplicate is
   reported as a duplicate.

The uncertain-effect path is proved against a controlled local sink, not against a
live vendor, so that part is NOT RUN against a real effect.

## When a window is gone

A window that was closed cannot be observed. Observe again, find the window that
replaced it, and check that it is the one the plan meant. If it is not, stop: a new
window is not the old window.

## When the focus moved

The owner took over. The engine refuses the action, releases the held keys and
buttons, and reports that the owner took over. The correct response is to wait, not
to click again.

## When the element is missing

An element that cannot be found usually means the window is not in the state the plan
assumed. Re-observe, re-plan, and report the difference. Never fall back to a
coordinate simply because the element was not found.

## When a file already exists

The destination is never overwritten. A fresh path is chosen, or the owner decides.
