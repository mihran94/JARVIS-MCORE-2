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

Three rules the console keeps:

* **The transcript is typed.** A typed turn never opens a microphone and never
  claims one; the report carries `transcript_source: typed`.
* **The speaker is a fixture.** A turn carries `speaker: fixture` and
  `audio_written: false`. No audio file is written anywhere.
* **The task takes the ordinary path.** The goal goes to the orchestrator, so
  the policy gateway, the approval service, the broker and the audit log all
  apply. An action that needs an approval waits with its exact hash, and the
  console never approves for the owner.

The wake gate is the owner's. The phrase in the text wakes it - `Hey Jarvis`,
or `ஹே ஜார்விஸ்` - and `--wake always` and `--wake never` override it,
which is how the gate is proved rather than assumed. A Tamil word ends in a
combining vowel sign, so the phrase is matched as a whole string and never with
a word boundary.

Two real runs on this machine, with the mock planner and no provider:

    $ jarvis voice turn --text "list the windows on this machine"
    {
      "status": "ignored",
      "wake_triggered": false,
      "task_id": null,
      "answer": "",
      "reason": "the wake word was not heard, so the turn was not acted on"
    }

    $ jarvis voice turn --text "Hey Jarvis, list the windows on this machine"
    {
      "status": "answered",
      "wake_triggered": true,
      "goal": "list the windows on this machine",
      "answer": "Done. list the windows on this machine is finished.",
      "task_status": "SUCCEEDED",
      "speaker": "fixture",
      "audio_written": false
    }

The first turn planned nothing, ran nothing and spoke nothing. The second one
planned, ran the read-only action through the ordinary path and spoke an answer
built from the task's own result.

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

## What is still the owner's

No live voice session has ever run: the microphone backend is absent here, the
provider credential is the owner's to enter, and the spending cap stays at zero
until they authorise one.