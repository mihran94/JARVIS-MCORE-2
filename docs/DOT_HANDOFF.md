# Owner-mediated Dot handoff (v1)

This local-first pilot offers a preview and a shareable status report. It does
not connect to ChatGPT, authenticate a sender, poll an inbox, contact a provider,
send a message, or grant any approval. The existing mission and action approval
paths remain the only execution paths.

1. Save a brief from the Dot as a UTF-8 JSON file, e.g.:

   ```json
   {"schema_version":1,"handoff_id":"first-mission","goal":"Prepare a local system report"}
   ```

2. From Windows CMD run `run_jarvis.cmd handoff-preview < brief.json`. Check
   the goal. The preview does not create, schedule, submit or execute a task.
   The brief is untrusted input and the output says so: it reports
   `trust: untrusted`, `outcome: review_required`, `dispatched: false` and
   `approval_granted: false`. It opens no database, so it leaves no state
   behind and a repeated preview has no effect to replay.
3. If you choose to proceed, create the mission in the existing HUD and review
   its checkpoints and exact actions. Review of the brief is not an approval
   for any effect. A repeated preview still has no effect to replay.
4. Run `run_jarvis.cmd handoff-report <mission-id>`, replacing the placeholder
   with the displayed mission ID (omit the angle brackets). Inspect the JSON
   before sharing it with the Dot. The report excludes goal text, checkpoint
   titles, paths, prompts, notes, output and credentials. It reports recorded
   status and evidence counts, not independent validation or Windows acceptance:
   the document declares `kind: recorded_mission_status` and
   `verification: recorded_only`, and a checkpoint carries
   `recorded_status` and `recorded_evidence_count`.
   Tracking-only status can be entered manually and is clearly labelled:
   `execution_mode` is `tracking_only` until a managed execution record
   exists for the mission, which happens the first time a checkpoint is
   advanced through the mission runner. That is the safer answer: the report
   never claims more execution than happened.

A later private transport must use authenticated sender and recipient identity,
one-time, expiring requests, a revocable pairing and existing owner approvals.
The brief's local SHA-256 is only a fingerprint, not a signature or proof of
authorship. No private chat access, sharing, or remote execution is enabled.
