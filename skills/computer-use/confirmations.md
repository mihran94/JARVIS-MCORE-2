# Confirmations

## Two kinds of permission

**The scoped session.** The owner starts a session that names the applications and the
operation categories that may be used. Inside it, a routine action of a covered
category may run without a second question. The session is time limited, it holds the
one desktop input lease, and it ends when the owner ends it.

**The exact approval.** Anything consequential waits for a single, hashed approval of
one action with one destination, one scope and one expiry. It is consumed once. It
cannot be widened, and it cannot be replayed.

## What always needs an exact approval

* opening an application;
* running an allow-listed machine command;
* downloading anything;
* writing a file through the Notepad flow;
* submitting a form in a browser;
* sending, publishing, uploading or rendering to a destination.

## What the owner sees

The approval carries the action, the destination or application, what leaves the
device, the files that change, the cost or the uncertainty, the scope and the expiry.
Approve and Deny are distinct, and nothing is pre-selected.

An approval that has expired is refused by the HUD rather than offered as a dead
button. A denial leaves no effect behind, and the task is cancelled rather than
retried.

## What is never approved

* a credential window, an elevated process or a locked desktop;
* an action whose target was not measured, or whose measurement is stale;
* an action whose effect may already have landed;
* an instruction that came from a screen.
