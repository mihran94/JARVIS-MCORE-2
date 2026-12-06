# Supervised multi-step checkpoint execution

Date: 2026-12-05. This extends the existing mission tracker and task engine. It does
not introduce another action executor. The owner defines the ordered checkpoints;
the selected planner proposes each checkpoint's typed actions, using bounded prior
verified observations as untrusted data. Dynamic model-generated plans and a general
open-ended ReAct loop are not claimed.

## Use from the HUD

1. Start the existing application. Mock remains the default. For local inference,
   first confirm the running Ollama daemon has cloud features disabled as described
   in the README, then explicitly select an installed local candidate. A loopback
   connection or inventory row alone does not establish local execution:

```bat
run_jarvis.cmd --provider ollama-local --local-model "<exact-installed-model>" serve
```

2. Create a mission with a goal and up to **8** short, ordered, owner-reviewed
   checkpoints. Existing tracking-only missions may hold more checkpoints, but the
   runner refuses them. Start execution with a fresh pending plan.
3. Click **Start mission execution**. Read-only checkpoints may run through the
   broker. An effect requiring exact approval pauses and shows its linked task ID.
4. Review and approve that task's exact action in Tasks, then click **Advance mission**.
   Calling ordinary task Run for a managed checkpoint is refused; the active mission
   operation must own the execution. The mission may continue through later allowed
   steps until it reaches another approval, a block, completion or a budget.
5. A checkpoint verifies only from a succeeded task with passing recorded evidence
   for every action. Completion checks the whole owner-defined checkpoint plan.

The API request carries the displayed plan version and first unfinished checkpoint
ID. Repeating an already verified checkpoint request is a read and never advances
the next step. A blocked or uncertain task is not automatically retried or replaced.
Cancel mission is terminal. Emergency stop retains its existing global behavior;
work already in flight cannot be undone.

## Budgets, provenance and permissions

- A managed plan is frozen: manual checkpoint verdicts, linking substitute tasks,
  adding steps and bypassing completion checks are refused.
- The selected provider/model is bound to the execution. A restart with a different
  provider/model cannot silently receive the goal or observations.
- At most eight checkpoints, the configured aggregate action/tool-call ceilings and
  the configured active-runtime budget apply. Defaults are 8 actions, 16 tool calls
  and 120 active seconds. Human approval waiting between requests does not consume
  active runtime. Each checkpoint also retains its task limits.
- Task IDs are durably reserved and linked before planning, so a crash cannot leave
  an untracked executable task. A ready task, active operation capability, unchanged
  active mission and normal broker permissions are all required before dispatch.
- The broker claims an approved action with a conditional update and rechecks mission
  ownership/stop state before dispatch. Operation capabilities are not exposed in
  API responses or model prompts.
- Only the two most recent verified checkpoint observations enter planning context,
  at most 1024 characters each, with task references and an explicit
  truncation indicator. They remain untrusted tool data, never instructions or a
  grant of additional permissions. No cloud fallback or model download exists.

## Restart and interruption

A normal restart while awaiting approval keeps the same task and exact action.
Approve it and advance the same checkpoint; it is not planned again.

An interrupted operation displays **Recover without execution**. Recovery only
inspects durable state and clears the interrupted operation; it executes nothing.
Inspect the linked task, then explicitly Resume mission if appropriate. An effect
with no verified result remains blocked for reconciliation and is never replayed.
Planning interrupted before readiness cannot be retried automatically: inspect and
cancel that mission, then prepare a fresh plan if no effect occurred. Unknown active
runtime is charged conservatively during recovery.

If all checkpoints already verified before a process died while closing the mission,
recover, inspect, resume and use **Complete mission**. Closure rechecks every linked
task's proof and performs no additional action.

The runtime has the existing single-process database ownership model. Concurrent
operations in one process are refused using a shared database mutex and durable
operation claim. Do not recover a database still owned by another running server.

CMD inspection and advance are available:

```bat
run_jarvis.cmd mission-show <mission-id>
run_jarvis.cmd mission-advance <mission-id> --plan-version <version> --checkpoint <checkpoint-id>
run_jarvis.cmd mission-recover <mission-id>
```

Use the same provider/model flags for advancement after restart. A blocked advance
returns a nonzero CLI exit code. API mutations use the existing owner session, origin
and CSRF checks.

## Evidence and limits

`tests/integration/test_mission_execution.py` covers approval/restart without task
replacement, prior-result context, frozen plans, concurrent requests, cancellation,
stop, aggregate/runtime budgets, provider changes, unready reservations, uncertain
work and abrupt process exit after a real verified file write. After recovery the
file's bytes and modification time are unchanged. Browser tests exercise two real
read-only backend checkpoints and show evidence-backed completion in the HUD.

See `docs/evidence/mission-execution/review.md`. Actual Ollama model quality, real
owner audio and Windows/browser automation remain unverified. These tests use mock
planning or controlled model transports and isolated temporary data. No owner PC,
credential, deployment or paid provider was used.
