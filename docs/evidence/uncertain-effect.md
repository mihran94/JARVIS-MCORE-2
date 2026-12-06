# Uncertain effect: a submission, a lost response and a restart

This is the measured evidence for MIS-01. Every number below was produced
by the run itself, against a controlled local sink on the loopback
interface. Nothing was sent anywhere else and nothing was downloaded.

## The scenario

A submission is sent to the local sink. The sink applies the effect and then
loses the response: the connection is closed with no answer, exactly as a
network would. The client cannot tell whether the effect landed, so the
honest answer is "uncertain" - and an uncertain effect must never be applied
a second time.

## 1. After the dispatch

| Fact | Value |
| --- | --- |
| Action result | uncertain (uncertain_effect) |
| Task status | NEEDS_RECONCILIATION |
| The task needs reconciliation | True |
| Effects in the sink ledger | 1 |
| Idempotency key | 075b897edc80b709a687863c146e8484dba07dfe09aebbb5521e37d098acf881 |

The effect was applied and the answer was lost, so the action is uncertain
and the task waits for a decision. The ledger shows the effect really was
applied, exactly once.

## 2. After the restart

The application was closed and opened again on the same data root.

| Fact | Value |
| --- | --- |
| Tasks reconciled by the recovery scan | none |
| Tasks the scan offered to resume | none |
| Task status | NEEDS_RECONCILIATION |
| Re-dispatching the action | uncertain (replayed: True) |
| Effects in the sink ledger | 1 |

The restart did not re-dispatch anything: the ledger still holds exactly one
entry, and a re-dispatch is refused rather than executed.

## 3. After the reconciliation

A receipt from the sink settles the uncertainty. The receipt is read, the
action is settled, and the effect is not repeated.

| Fact | Value |
| --- | --- |
| Outcome | already_applied |
| Effect count in the receipt | 1 |
| Safe to retry | False |
| Action result | succeeded |
| Action status | succeeded |
| Evidence kinds | reconciliation |
| Effects in the sink ledger | 1 |
| Audit chain intact | True |
| Reconciliation events in the audit log | 1 |

> The effect was applied exactly once (receipt receipt-075b897edc80). The action is settled and was not repeated.

## The ledger, read back from the file

~~~json
[
  {
    "idempotency_key": "075b897edc80b709a687863c146e8484dba07dfe09aebbb5521e37d098acf881",
    "payload": "weekly report",
    "receipt_id": "rcpt_025fed936df847af86a3c9920741d9d4"
  }
]
~~~

## What this does and does not prove

It proves that a lost response after a real effect is recorded as uncertain,
that a restart does not repeat the effect, and that a receipt settles the
uncertainty with the effect still applied exactly once.

It does not prove anything about a real vendor: the sink is a fixture on the
loopback interface. A live provider would need the same receipt lookup, and
no provider is authorised at the moment.
