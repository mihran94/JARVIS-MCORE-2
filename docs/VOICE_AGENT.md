# The voice agent: from the wake word to the spoken answer

**Branch:** dev/blueprint-completion-2026-12-06. **Module:** src/jarvis/voice/agent.py.

Everything below the agent already existed: the wake detector, the duplex guard,
the transcript, the plan, the transports, the reply-language policy. What was
missing was the **turn** - something that waits for the wake word, carries out
the task the owner asked for, and speaks the answer instead of only printing it.

## The turn

    wake word heard
      -> the transcript
      -> the language is detected
      -> the plan request (the voice layer never executes anything itself)
      -> the task runs through the ordinary broker and approval path
      -> the answer text is built from what the task actually did
      -> the answer is spoken

## The two rules it keeps

* **A turn that did not wake is not acted on.** No plan, no task, no speech. The
  wake word is the owner's signal, and the agent reports the turn as *ignored* and
  says why.
* **The agent speaks what happened, not what it hoped.** A task that succeeded is
  announced as done. A task that was blocked, failed or cancelled says so. A task
  whose effect is **uncertain** says that it may or may not have taken effect and
  asks the owner to check - it never says it is done.

The spoken text is bounded, so a long result cannot become a long speech.

## The reply language

The language of the reply is the policy's decision, not the agent's: Tamil for
Tamil, Tanglish and mixed speech, the owner's language otherwise, and a request to
repeat when the recognition was too uncertain for what was asked. The decision and
its reason are recorded on the turn.

## The speakers

| speaker | what it is | what it proves |
|---|---|---|
| **FixtureSpeaker** | replays a recorded answer | the path end to end, and never a voice. It reports `is_live = False`. |
| **SessionSpeaker** | the provider's own open session | the answer is what the provider already said in that turn. Nothing is put on the wire again. |

## The console: the door to the agent

The agent existed and nothing could reach it: no command, no route, no panel.
The console is that door, and it is deliberately narrow.

| surface | what it is | what it proves |
|---|---|---|
| `jarvis voice doctor` | the readiness of the voice stack | what is present and what is missing. It opens no socket and calls no vendor. |
| `jarvis voice turn --text "..."` | one typed turn | the wake gate, the language, the task and the answer. The transcript is typed. |
| `GET /api/voice/status` | the same readiness, for the HUD | the same report, behind the owner session. |
| `POST /api/voice/turn` | the same turn, for the HUD | the same turn, behind the owner session and the CSRF header. |
| the HUD **Voice** button | the panel that opens above the command line | the readiness, the turn and the answer, next to the command bar. |

Three rules the console keeps, and each one has a test that fails without it:

* **The transcript is typed.** A typed turn never opens a microphone and never
  claims one; the report carries `transcript_source: typed`, the readiness report
  says the microphone backend has no device, and the panel says "Microphone: not
  configured, so this turn is typed".
* **The speaker is a fixture.** A turn carries `speaker: fixture` and
  `audio_written: false`. No audio file is written anywhere. The name follows the
  speaker itself, so the day a live speaker is wired in the report stops calling
  it a fixture.
* **The task takes the ordinary path.** The goal goes to the orchestrator, so
  the policy gateway, the approval service, the broker and the audit log all
  apply. An action that needs an approval waits with its exact hash, and the
  console never approves for the owner. The test that proves it submits a goal
  with a consequential action and checks that nothing was dispatched.

## The turn status and the outcome are two different questions

`status` says what the **agent** did with the turn: `answered`, `ignored` or
`refused`. `outcome` says what happened to the **task**: `succeeded`,
`awaiting_approval`, `uncertain`, `blocked`, `in_progress`, `ignored` or
`refused`.

A turn that was blocked still has an answer - "I could not finish it. The task
is blocked" - so the agent did answer. But the task did not succeed, and a
script that read only `status` would be told a lie. The command's exit code
follows the task, never the turn:

| outcome | exit code |
|---|---|
| `succeeded` | 0 |
| `uncertain` | 2 |
| anything else | 1 |

The wake gate is the owner's. The phrase in the text wakes it - `Hey Jarvis`,
or `ஹே ஜார்விஸ்` - and `--wake always` and `--wake never` override it,
which is how the gate is proved rather than assumed. A Tamil word ends in a
combining vowel sign, so the phrase is matched as a whole string and never with
a word boundary.

Three real runs on this machine, with the mock planner and no provider. The
output is the whole report, as the command printed it:

    $ jarvis voice turn --text "list the windows on this machine"; echo "exit $?"
    {
      "status": "ignored",
      "outcome": "ignored",
      "wake_triggered": false,
      "wake_mode": "auto",
      "transcript": "list the windows on this machine",
      "transcript_source": "typed",
      "goal": "",
      "answer": "",
      "reply_language": "en",
      "task_id": null,
      "task_status": null,
      "task_error_code": null,
      "task_error_detail": null,
      "actions": [],
      "spoken_chunks": 0,
      "speaker": "fixture",
      "audio_written": false,
      "reason": "the wake word was not heard, so the turn was not acted on"
    }
    exit 1

    $ jarvis voice turn --text "Hey Jarvis, list the windows on this machine"; echo "exit $?"
    {
      "status": "answered",
      "outcome": "succeeded",
      "wake_triggered": true,
      "wake_mode": "auto",
      "transcript": "Hey Jarvis, list the windows on this machine",
      "transcript_source": "typed",
      "goal": "list the windows on this machine",
      "answer": "Done. list the windows on this machine is finished.",
      "reply_language": "en",
      "task_id": "tsk_5ce2abc9e1b54adf9111b96c5e478f2b",
      "task_status": "SUCCEEDED",
      "task_error_code": null,
      "task_error_detail": null,
      "actions": [
        {
          "action_id": "act_0eec6512875c4d40bb971d2abab9d313",
          "tool_id": "system.stats",
          "risk": "R0",
          "status": "succeeded",
          "action_hash": "79a02a8e4e8e3c30041abd2ea33bff882373a5739427837e3092683f5dcf3e2f",
          "error_code": null
        }
      ],
      "spoken_chunks": 0,
      "speaker": "fixture",
      "audio_written": false,
      "reason": "the utterance is in English, so the reply is in English"
    }
    exit 0

    $ jarvis voice turn --text "Hey Jarvis, check my PC and create a system report in the approved workspace"
    {
      "status": "answered",
      "outcome": "awaiting_approval",
      "wake_triggered": true,
      "answer": "I need your approval before I do that, so I stopped there.",
      "task_status": "WAITING_APPROVAL",
      "actions": [
        {
          "tool_id": "system.stats",
          "risk": "R0",
          "status": "approved",
          "action_hash": "1710d8a2407234a2b46e78162219ced9f80bc3b54264498fd80c3e55fd870331",
          "error_code": null
        },
        {
          "tool_id": "system.report",
          "risk": "R1",
          "status": "proposed",
          "action_hash": "025af734d269c5a32c794a17234cef4adef94850fd62f4d00aebeda3d97b9d81",
          "error_code": null
        }
      ],
      ...
    }
    exit 1

The first turn planned nothing, ran nothing and spoke nothing, and the command
said so with its exit code. The second one planned, ran the read-only action
through the ordinary path and spoke an answer built from the task's own result.
The third one planned two actions, stopped at the one that needs the owner's
exact hash, and dispatched nothing at all - the read-only action was approved
but never ran, because the task as a whole waits.

The readiness report says the same thing about the live side, because it is the
same truth: the credential is missing, the owner switch is off, the spending cap
is zero, the microphone backend is absent, the acoustic wake detector has no
recorded template, and the live session count is zero.

## What it does not do

* It does not bypass the approval path. The task runs the way every other task
  runs: policy, exact single-use approval, broker, audit trail.
* It does not speak a plan. It speaks the result of the task that ran.
* It does not make a live voice claim. The offline speaker says so itself.

## The tests

`tests/unit/test_voice_agent.py` (8 tests) proves the wake gate, the task, the
spoken answer, the three result statuses, the bounded answer, the reply language,
the empty turn, and that the offline speaker never claims to be live. The service
in the test is the real one, so the path under test is the path the owner uses.

`tests/unit/test_voice_console.py` (15 tests) and
`tests/integration/test_voice_turn_api.py` (10 tests) cover the console: the wake
gate and its overrides, the Tamil phrase, the outcome mapping, the turn that
waits for an approval and dispatches nothing, the emergency stop, the empty turn,
the credential that never reaches a report, the API's session and CSRF guards, and
the command's exit codes.

The HUD panel has its own six component tests, and the real-backend interaction
review now drives it: it opens the panel, sends a typed turn, and checks that the
task status, the transcript source and the two honest statements are on the
screen. `docs/evidence/ui-review/voice-turn.png` is that run.

## What is still the owner's

No live voice session has ever run: the microphone backend is absent here, the
provider credential is the owner's to enter, and the spending cap stays at zero
until they authorise one.