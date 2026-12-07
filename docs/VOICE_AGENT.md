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