# The application compatibility register

**Date:** 2026-12-07. **Branch:** `dev/blueprint-completion-2026-12-06`.

The register answers one question per application: what is really known about
it on this machine? It is the honest matrix of the control engine, and every
row carries the evidence behind its status. A status is never a bare assertion.

## The row

| Column | What it is |
|---|---|
| `app_id` | the canonical application id the owner approves by |
| `name` | the display name |
| `installed` | whether the application was found on this machine |
| `app_version` | the version measured on this machine, when it was measured |
| `capability_status` | `supported`, `limited`, `blocked` or `not_tested` |
| `adapter_available` | whether a reviewed adapter exists for it |
| `adapter_version` | the version of the adapter that was really exercised |
| `tested_actions` | the distinct actions that were really exercised |
| `tested_workflows` | the distinct declared workflows that were really exercised |
| `last_exercised_at` | the date of the last exercise |
| `limits` | what this application may not be used for |
| `note` | the plain-language status |
| `source` | where the row came from |
| `evidence` | the fact that produced the status: its kind, source, adapter, date and detail |

The register publishes a row for every application this machine knows about and
for every declared application adapter, so an application that is not installed
here is still visible with the evidence the ledger holds for it.

## The status vocabulary

Only these four words are used, and they mean exactly this:

| Status | Meaning |
|---|---|
| `supported` | a reviewed adapter exists **and** it was really exercised against this application on this machine |
| `limited` | the adapter is deliberately restricted, whatever the exercise state |
| `blocked` | an operating-system or credential surface; it is never driven |
| `not_tested` | present but never exercised, therefore never claimed as working |

## The three kinds of evidence

The ledger distinguishes three kinds of exercise, because they prove very
different things:

| Kind | What it proves |
|---|---|
| `simulated` | the deterministic simulator answered. It proves the plumbing, never the application. |
| `isolated_browser` | an isolated browser context answered. It proves the DOM adapter, never the owner own browser. |
| `live_application` | the owner own installed application answered. **Only this kind may turn an application into `supported`.** |

`EXERCISED_APPS` in `src/jarvis/control/inventory.py` is the table of
applications that were really exercised on the owner machine. It is empty by
design and stays empty until an owner-observed run exists.

## Filling the ledger

The owner runs the declared workflows against the deterministic simulator and
every run is recorded:

```
jarvis control-exercise                 # every declared application
jarvis control-exercise --app chrome    # only one application
```

The run drives the declared workflows through the same guarded path as any
other control action - the session scope, the fresh observation and the action
budget all apply - and records each successful run with the application, the
adapter and its version, the action, the workflow, the date and the kind of
evidence.

What that fills is the plumbing, not the application. The register keeps every
one of those rows at `not_tested` (or `limited` where the adapter is
deliberately restricted) and names the kind of exercise it has, because a
simulated run proves the control path and never the application it imitates.

Two declared workflows are not exercised this way: `control.command_run` and
`control.notepad_save` are service tools with their own verified flows and
their own approval requirement, and the report says so instead of pretending.

## What is still missing

* **No application has been exercised on the owner machine.** Nothing here may
  claim `supported`, and the register does not.
* The browser path is proved against a **local page** only. See
  `docs/COMPUTER_USE_ENGINE.md`; no real site has been visited.

## The code

* `src/jarvis/control/compatibility.py` - the register itself.
* `src/jarvis/control/exercises.py` - the ledger and the three kinds of evidence.
* `src/jarvis/control/exercise_runner.py` - the run against the simulator.
* `src/jarvis/control/inventory.py` - the classification and the vocabulary.
* `src/jarvis/control/applications.py` - the declared application workflows.

## The tests

* `tests/integration/test_control_exercise_ledger.py` - the run, the rows, and
  the refusal to report any application as `supported`.
* `tests/unit/test_control_exercise_runner.py` - the mapping, the workflow the
  ledger remembers, and the rule that a simulated run proves nothing.
* `tests/unit/test_control_compatibility.py` - the vocabulary and the rule that
  only a live exercise may say `supported`.

